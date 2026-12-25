"""Google identity and short-lived, process-local authorization."""

import base64
import hashlib
import re
import secrets
import time
from functools import wraps
from threading import RLock
from urllib.parse import urlencode, urlsplit

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from . import google_api as google

bp = Blueprint('auth', __name__, url_prefix='/auth')
SESSION_SECONDS = 8 * 3600
FLOW_SECONDS = 600


class Sessions:
    def __init__(self):
        self.entries = {}
        self.lock = RLock()

    def load(self, key):
        with self.lock:
            for expired in [key for key, entry in self.entries.items() if entry['until'] <= time.time()]:
                del self.entries[expired]
            return self.entries.get(key)

    def rotate(self, data, duration):
        with self.lock:
            self.drop()
            self.load(None)
            if len(self.entries) >= 2048:
                self.entries.pop(next(iter(self.entries)))
            key = secrets.token_urlsafe(32)
            self.entries[key] = {**data, 'until': time.time() + duration}
            session['cabinet_sid'] = key
            return self.entries[key]

    def drop(self):
        with self.lock:
            self.entries.pop(session.get('cabinet_sid'), None)
            session.clear()


def sessions():
    return current_app.extensions['cabinet_sessions']


@bp.before_app_request
def load_account():
    g.cabinet_session = sessions().load(session.get('cabinet_sid'))
    g.account = (g.cabinet_session or {}).get('account')


def private(view):
    @wraps(view)
    def guarded(*args, **kwargs):
        if not g.account:
            return redirect(url_for('auth.login'))
        return view(*args, **kwargs)
    return guarded


def configured():
    config = current_app.config
    if not all(config.get(key) for key in ('GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET', 'GOOGLE_REDIRECT_URI')):
        return False
    try:
        uri = urlsplit(config['GOOGLE_REDIRECT_URI'])
        return bool(uri.hostname and uri.path == '/auth/google/callback' and not (
            uri.query or uri.fragment or uri.username or uri.password
        ) and ((uri.scheme == 'https' and config['SESSION_COOKIE_SECURE'] and request.is_secure) or (
            uri.scheme == 'http' and not config['RENDER']
            and uri.hostname in {'localhost', '127.0.0.1', '::1'}
        )))
    except ValueError:
        return False


@bp.get('/login')
def login():
    if g.account:
        return redirect(url_for('cabinet.home'))
    ready = configured()
    if ready and not g.cabinet_session:
        sessions().rotate({}, FLOW_SECONDS)
    return render_template('google_login.html', title='Sign in with Google', configured=ready)


@bp.get('/register')
@bp.get('/invite')
@bp.get('/invite/<path:retired_code>')
def register(retired_code=None):
    return redirect(url_for('auth.login'))


@bp.post('/google')
def start():
    if g.account:
        return redirect(url_for('cabinet.home'))
    return begin('identity')


@bp.post('/drive')
@private
def connect():
    return begin('drive')


def begin(purpose):
    """Finish the protected POST locally so form-action doesn't govern Google's redirect chain."""
    if not configured():
        return render_template('google_login.html', title='Google connection unavailable', configured=False), 503
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    flow = {'purpose': purpose, 'state': state, 'nonce': nonce, 'verifier': verifier,
            'until': time.time() + FLOW_SECONDS}
    with sessions().lock:
        entry = sessions().load(session.get('cabinet_sid'))
        pending = (entry or {}).get('flow')
        if pending and pending['purpose'] == purpose and pending['until'] > time.time():
            flow = pending
        elif purpose == 'identity':
            if entry is None:
                sessions().rotate({'flow': flow}, FLOW_SECONDS)
            elif 'account' in entry:
                return redirect(url_for('cabinet.home'))
            else:
                entry.update(flow=flow, until=flow['until'])
        elif entry is g.cabinet_session and entry is not None:
            entry['flow'] = flow
        else:
            return redirect(url_for('auth.login'))
    state, nonce, verifier = (flow[key] for key in ('state', 'nonce', 'verifier'))
    config = current_app.config
    scope = google.IDENTITY_SCOPE if purpose == 'identity' else f'{google.IDENTITY_SCOPE} {google.DRIVE_SCOPE}'
    authorization_url = google.AUTH_URL + '?' + urlencode({
        'client_id': config['GOOGLE_CLIENT_ID'], 'redirect_uri': config['GOOGLE_REDIRECT_URI'],
        'response_type': 'code', 'scope': scope, 'state': state, 'nonce': nonce,
        'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('='),
        'code_challenge_method': 'S256', 'access_type': 'online', 'include_granted_scopes': 'false',
        'prompt': 'select_account' if purpose == 'identity' else 'consent select_account',
    })
    return render_template('google_continue.html', authorization_url=authorization_url)


@bp.get('/google/callback')
def callback():
    with sessions().lock:
        entry = sessions().load(session.get('cabinet_sid')) or {}
        flow = entry.get('flow')
        state = request.args.get('state', '')
        if not flow or flow['until'] <= time.time() or not secrets.compare_digest(
            flow['state'].encode(), state.encode()
        ):
            return failure('This sign-in request expired or could not be verified.', 400)
        del entry['flow']
    error = request.args.get('error')
    if error:
        message = {
            'access_denied': ('Google access was declined or restricted. Try again. If Google says the app '
                              'is in testing, ask the prototype administrator to add your Google account.'),
            'org_internal': 'Google restricts this app to its organization. Use an eligible account or contact the administrator.',
            'admin_policy_enforced': 'Your Google Workspace administrator restricts this app. Ask them about access.',
            'temporarily_unavailable': 'Google is temporarily unavailable. Try again in a moment.',
        }.get(error, 'Google could not authorize this request. Try again or contact the prototype administrator.')
        return failure(message, 400)
    code = request.args.get('code', '')
    if not code or len(code) > 2048 or not configured():
        return failure('Google did not complete authorization.', 400)
    try:
        tokens = google.exchange(current_app.config, code, flow['verifier'])
        claims = google.identity(tokens['id_token'], current_app.config['GOOGLE_CLIENT_ID'])
        subject = claims['sub']
        if (not isinstance(subject, str) or not 1 <= len(subject) <= 255
                or claims.get('nonce') != flow['nonce']
                or claims.get('azp', current_app.config['GOOGLE_CLIENT_ID']) != current_app.config['GOOGLE_CLIENT_ID']):
            raise ValueError
        if flow['purpose'] == 'identity':
            picture = claims.get('picture') or ''
            if not re.fullmatch(r'https://lh[0-9]+\.googleusercontent\.com/[^\s]{1,1000}', picture):
                picture = ''
            account = {'sub': subject, 'name': (claims.get('name') or 'Google account')[:160], 'picture': picture}
            with sessions().lock:
                if sessions().load(session.get('cabinet_sid')) is not entry or 'flow' in entry:
                    raise ValueError
                sessions().rotate({'account': account}, SESSION_SECONDS)
                session.permanent = True
        else:
            if not g.account or g.account['sub'] != subject:
                return failure('Connect Drive using the Google account you signed in with.', 403)
            token = tokens['access_token']
            expires = min(int(tokens['expires_in']), 3600)
            granted = set(tokens.get('scope', '').split())
            if (google.DRIVE_SCOPE not in granted or granted - {google.DRIVE_SCOPE, 'openid', 'profile',
                    'https://www.googleapis.com/auth/userinfo.profile'} or expires <= 30
                    or tokens.get('token_type', '').lower() != 'bearer'
                    or not isinstance(token, str) or not token or not token.isascii()
                    or any(char.isspace() for char in token)):
                return failure('Drive file permission is required to open the cabinet.', 403)
            with sessions().lock:
                if sessions().load(session.get('cabinet_sid')) is not entry:
                    raise ValueError
                if 'flow' in entry:
                    raise ValueError
                entry['drive'] = {'token': token, 'until': time.time() + expires - 30}
                entry.pop('drive_expired', None)
    except google.GoogleError as error:
        if error.status >= 500:
            return failure('Could not reach Google to finish authorization. Check your connection and try again.', 503)
        return failure('Google authorization could not be verified. Try again.', 400)
    except (KeyError, TypeError, ValueError, AttributeError):
        return failure('Google authorization could not be verified. Try again.', 400)
    return redirect(url_for('cabinet.home'))


def failure(message, status):
    return render_template('google_login.html', title='Google connection', configured=configured(),
                           error=message), status


@bp.post('/logout')
@private
def logout():
    sessions().drop()
    return redirect(url_for('main.home'))


@bp.post('/disconnect')
@private
def disconnect():
    with sessions().lock:
        grant = g.cabinet_session.pop('drive', None)
        if sessions().load(session.get('cabinet_sid')) is g.cabinet_session:
            remaining = max(1, g.cabinet_session['until'] - time.time())
            sessions().rotate({'account': g.account}, remaining)
            session.permanent = True
    if grant:
        try:
            google.revoke(grant['token'])
        except google.GoogleError:
            flash('Drive access ended here. Use Google Account connections to revoke the app’s consent.')
        else:
            flash('Google Drive disconnected. Your files remain in Drive.')
    return redirect(url_for('cabinet.home'))
