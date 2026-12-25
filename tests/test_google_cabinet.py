import copy
import hashlib
import html
import io
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from conftest import token
from parenthub import create_app, google_api
from parenthub.cabinet_store import Store

PDF = b'%PDF-1.7\nFictional record\n%%EOF\n'


def authorization_url(response):
    assert response.status_code == 200
    assert response.headers['Cache-Control'] == 'no-store'
    target = re.search(r'content="0;url=([^"]+)"', response.text)[1]
    assert f'href="{target}"' in response.text
    return html.unescape(target)


class FakeDrive:
    def __init__(self, files):
        self.files = files
        self.counter = 0
        self.fail_name = None
        self.revoked = False
        self.fail_trash = False

    def check(self):
        if self.revoked:
            raise google_api.GoogleError(401)

    def list(self, query, fields, **kwargs):
        self.check()
        rows = [row for row, _ in self.files.values()]
        if 'phOwner' in query:
            owner = re.search(r"value='([^']+)'", query)[1]
            rows = [row for row in rows if row.get('appProperties', {}).get('phOwner') == owner]
        elif 'phSnapshot' in query:
            parent = query.split("'")[1]
            rows = [row for row in rows if row.get('parents') == [parent]
                    and row.get('appProperties', {}).get('phSnapshot') == '1']
        else:
            rows = [row for row in rows if f"'{row['mimeType']}'" in query]
        return copy.deepcopy(rows)

    def reserve(self):
        self.counter += 1
        return f'drive_{self.counter:08}'

    def create(self, metadata, media=None, content_type=None):
        self.check()
        if metadata['name'] == self.fail_name:
            self.fail_name = None
            raise google_api.GoogleError(503)
        key = metadata['id']
        if key in self.files:
            raise google_api.GoogleError(409)
        self.files[key] = ({'ownedByMe': True, 'shared': False, 'trashed': False,
                            'capabilities': {'canDownload': True, 'canTrash': True}, **metadata}, media)
        return {'id': key}

    def get(self, key, fields):
        self.check()
        if key not in self.files:
            raise google_api.GoogleError(404)
        return copy.deepcopy(self.files[key][0])

    def read(self, key):
        return json.loads(self.files[key][1])

    def trash(self, key):
        self.check()
        if self.fail_trash:
            raise google_api.GoogleError(503)
        self.files[key][0]['trashed'] = True


@pytest.fixture
def google(app, monkeypatch):
    app.config.update(GOOGLE_CLIENT_ID='test-client', GOOGLE_CLIENT_SECRET='fictional-client-secret',
                      GOOGLE_REDIRECT_URI='http://127.0.0.1:5000/auth/google/callback')
    claims = {}
    tokens = {'token_type': 'Bearer', 'expires_in': 3600, 'scope': google_api.DRIVE_SCOPE,
              'id_token': 'mock-verified-jwt', 'access_token': 'fictional-access-token'}
    drives = {}
    revoked = []

    def exchange(config, code, verifier):
        assert code == 'fictional-code'
        assert hashlib.sha256(verifier.encode()).hexdigest()
        return tokens.copy()

    def verify(jwt, audience):
        assert jwt == 'mock-verified-jwt'
        assert audience == 'test-client'
        if claims.get('invalid'):
            raise google_api.GoogleError(401)
        return claims.copy()

    monkeypatch.setattr(google_api, 'exchange', exchange)
    monkeypatch.setattr(google_api, 'identity', verify)
    monkeypatch.setattr(google_api, 'Drive', lambda access: drives[access])
    monkeypatch.setattr(google_api, 'revoke', revoked.append)

    def step(client, purpose='identity', subject='family-a', **options):
        path = '/auth/google' if purpose == 'identity' else '/auth/drive'
        source = '/auth/login' if purpose == 'identity' else '/records'
        response = client.post(path, data={'csrf_token': token(client, source)})
        target = authorization_url(response)
        params = parse_qs(urlsplit(target).query)
        assert urlsplit(target).hostname == 'accounts.google.com'
        assert params['code_challenge_method'] == ['S256']
        assert 'fictional-client-secret' not in target
        assert (google_api.DRIVE_SCOPE in params['scope'][0]) == (purpose == 'drive')
        claims.update(sub=subject, nonce=params['nonce'][0], name='Fictional Family')
        claims.update(options.get('claims', {}))
        drive = drives.setdefault(subject, FakeDrive({}))
        tokens['access_token'] = subject
        tokens['scope'] = options.get('scope', google_api.DRIVE_SCOPE)
        state = options.get('state', params['state'][0])
        response = client.get('/auth/google/callback?' + urlencode({'state': state, 'code': 'fictional-code'}))
        return response, drive

    return step, revoked


def form(client, path, **fields):
    response = client.get(path)
    assert response.status_code == 200
    data = dict(re.findall(r'type="hidden" name="([^"]+)" value="([^"]*)"', response.text))
    assert data['csrf_token']
    return {**data, **fields}


def save(client, path, **fields):
    return client.post(path, data=form(client, path, **fields))


def upload(body=PDF):
    return io.BytesIO(body), '../../fictional.pdf', 'text/plain'


def state(drive, subject='family-a'):
    store = Store(drive, subject)
    return store.head(store.root())[1]


def year_from(redirect):
    return parse_qs(urlsplit(redirect.location).query)['year'][0]


@pytest.fixture
def cabinet(client, google):
    step, _ = google
    assert step(client)[0].location == '/records'
    consent = client.get('/records')
    assert 'Connect Google Drive' in consent.text and 'fictional-access-token' not in consent.text
    response, drive = step(client, 'drive')
    assert response.location == '/records'
    response = client.post('/records/initialize', data={'csrf_token': token(client, '/records')})
    assert response.status_code == 303
    assert Store(drive, 'family-a').root()['name'] == 'Parent Hub'
    year = year_from(save(client, '/records/year/new', start='2026'))
    return drive, year


@pytest.mark.parametrize('path', ['/', '/guide', '/financial-aid', '/financial-aid?view=tools', '/deadlines'])
def test_public_and_retired_urls(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert 'Sign in with Google' in response.text
    assert 'invitation code' not in response.text.lower()


@pytest.mark.parametrize('path', ['/records', '/records/year/new', '/dashboard', '/planning', '/auth/register',
                                  '/auth/invite/retired', '/account', '/student/preparation'])
def test_private_and_retired_redirect(client, path):
    assert client.get(path).location == '/auth/login'


def test_login_and_logout_rotate_session(app, client, google):
    step, _ = google
    with client.session_transaction() as session:
        session['before_login'] = True
    response, _ = step(client)
    assert response.location == '/records'
    cookie = response.headers['Set-Cookie']
    assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie
    assert 'family-a' not in cookie
    with client.session_transaction() as session:
        assert 'before_login' not in session
        sid = session['cabinet_sid']
    assert client.post('/auth/logout').status_code == 400
    assert client.post('/auth/logout', data={'csrf_token': token(client, '/records')}).location == '/'
    assert app.extensions['cabinet_sessions'].load(sid) is None
    assert client.get('/records').location == '/auth/login'


@pytest.mark.parametrize('params', [{'state': 'forged'}, {'claims': {'nonce': 'different'}},
                                    {'claims': {'invalid': True}}, {'claims': {'azp': 'other'}}])
def test_invalid_oauth_callback(client, google, params):
    step, _ = google
    assert step(client, **params)[0].status_code == 400
    assert client.get('/records').location == '/auth/login'


@pytest.mark.parametrize(('error', 'message'), [
    ('access_denied', 'ask the prototype administrator'),
    ('admin_policy_enforced', 'Google Workspace administrator'),
    ('temporarily_unavailable', 'temporarily unavailable'),
    ('fictional_unknown_error', 'could not authorize'),
])
def test_oauth_provider_error_is_actionable_and_consumes_state(client, google, error, message):
    login = client.get('/auth/login')
    assert "form-action 'self';" in login.headers['Content-Security-Policy']
    assert 'data-google-authorization' in login.text

    def begin():
        return client.post('/auth/google', data={'csrf_token': token(client, '/auth/login')})
    start = authorization_url(begin())
    assert authorization_url(begin()) == start
    oauth_state = parse_qs(urlsplit(start).query)['state'][0]
    callback = '/auth/google/callback?' + urlencode({
        'state': oauth_state, 'error': error, 'error_description': 'private-provider-detail',
    })
    response = client.get(callback)
    assert response.status_code == 400 and message in response.text
    assert 'private-provider-detail' not in response.text
    assert 'Try signing in again' in response.text
    assert 'could not be verified' in client.get(callback).text


def test_expired_sign_in_can_restart_without_drive_consent(app, client, google):
    start = client.post('/auth/google', data={'csrf_token': token(client, '/auth/login')})
    params = parse_qs(urlsplit(authorization_url(start)).query)
    with client.session_transaction() as browser:
        app.extensions['cabinet_sessions'].load(browser['cabinet_sid'])['until'] = 0
    response = client.get('/auth/google/callback', query_string={'state': params['state'][0]})
    assert response.status_code == 400 and 'Try signing in again' in response.text
    assert client.get('/records').location == '/auth/login'
    assert google[0](client)[0].location == '/records'
    assert 'Connect Google Drive' in client.get('/records').text


def test_returning_account_needs_fresh_drive_consent(client, google):
    step, _ = google
    assert step(client)[0].location == '/records'
    assert step(client, 'drive')[0].location == '/records'
    assert client.get('/auth/login').location == '/records'
    assert client.post('/auth/logout', data={'csrf_token': token(client, '/records')}).location == '/'
    assert step(client)[0].location == '/records'
    assert 'Connect Google Drive' in client.get('/records').text


def test_callback_transport_failure_recovers(client, google, monkeypatch):
    def unavailable(*args):
        raise google_api.GoogleError(503)
    with monkeypatch.context() as transport:
        transport.setattr(google_api, 'exchange', unavailable)
        response, _ = google[0](client)
    assert response.status_code == 503
    assert 'Check your connection and try again' in response.text
    assert client.get('/records').location == '/auth/login'
    assert 'Try signing in again' in response.text
    assert google[0](client)[0].location == '/records'


def test_drive_requires_same_identity_and_scope(client, google):
    step, _ = google
    step(client)
    assert step(client, 'drive', subject='family-b')[0].status_code == 403
    assert step(client, 'drive', scope='openid')[0].status_code == 403
    assert 'Google Drive not connected' in client.get('/records').text


def test_disconnection_and_expiry(app, client, google, cabinet):
    drive, _ = cabinet
    _, revoked = google
    drive.revoked = True
    assert client.get('/records').status_code == 401
    drive.revoked = False
    google[0](client, 'drive')
    assert client.post('/auth/disconnect', data={'csrf_token': token(client, '/records')}).status_code == 302
    assert revoked == ['family-a']
    assert Store(drive, 'family-a').root()
    assert 'Google Drive not connected' in client.get('/records').text


def test_expired_grant_reconnects_to_existing_records(app, client, google, cabinet):
    drive, year = cabinet
    with client.session_transaction() as browser:
        entry = app.extensions['cabinet_sessions'].load(browser['cabinet_sid'])
        entry['drive']['until'] = 0
    assert 'Reconnect Google Drive' in client.get('/records').text
    assert google[0](client, 'drive')[0].location == '/records'
    assert 'AY 2026' in client.get(f'/records?year={year}').text
    assert Store(drive, 'family-a').root()['name'] == 'Parent Hub'


def test_missing_config_and_local_redirect_only(app, client):
    app.config['GOOGLE_CLIENT_ID'] = None
    assert 'administrator' in client.get('/auth/login').text
    app.config.update(GOOGLE_CLIENT_ID='test', GOOGLE_CLIENT_SECRET='test',
                      GOOGLE_REDIRECT_URI='http://example.com/auth/google/callback')
    assert 'administrator' in client.get('/auth/login').text


def test_document_lifecycle(client, cabinet):
    drive, year = cabinet
    base = f'/records/year/{year}/documents'
    assert save(client, base + '/new', title='Income statement', original=upload()).status_code == 303
    key, entry = next(iter(state(drive)['documents'].items()))
    assert list(entry['files']) == ['original']
    original = entry['files']['original']
    assert save(client, f'{base}/{key}', title='Renamed record', translation=upload()).status_code == 303
    translated = state(drive)['documents'][key]['files']['translation']
    assert translated != original
    assert save(client, f'{base}/{key}', title='Renamed record', country='Kazakhstan',
                translation=upload(PDF + b'\n')).status_code == 303
    replacement = state(drive)['documents'][key]
    assert replacement['files']['original'] == original
    assert replacement['files']['translation'] != translated
    assert replacement['country'] == 'Kazakhstan'
    path = f'/records/year/{year}/document/{key}'
    assert 'Renamed record' in client.get(path).text
    assert client.get(path + '/file/original').location == f'https://drive.google.com/file/d/{original}/view'
    assert client.get(path + '/file/original?download=1').status_code == 302
    remove = f'{base}/{key}/remove/original'
    assert 'source file stays' in client.get(remove).text
    assert save(client, remove).status_code == 303
    assert 'original' not in state(drive)['documents'][key]['files']
    assert original in drive.files and translated in drive.files


def test_both_files_and_duplicate_names(client, cabinet):
    drive, year = cabinet
    path = f'/records/year/{year}/documents/new'
    assert save(client, path, title='Benefits', original=upload(), translation=upload()).status_code == 303
    assert save(client, path, title='Medical', original=upload()).status_code == 303
    docs = state(drive)['documents'].values()
    assert len({item['files']['original'] for item in docs}) == 2
    assert len({item['folder'] for item in docs}) == 2
    assert sum(row['name'] == 'Original.pdf' for row, _ in drive.files.values()) == 2


def test_trash_retry_preserves_translation_and_does_not_leave_active_broken_link(client, cabinet):
    drive, year = cabinet
    base = f'/records/year/{year}'
    assert save(client, base + '/documents/new', title='Income',
                original=upload(), translation=upload()).status_code == 303
    item, entry = next(iter(state(drive)['documents'].items()))
    original = entry['files']['original']
    remove = f'{base}/documents/{item}/remove/original'
    assert 'Remove and move to Drive trash' in client.get(remove).text
    drive.fail_trash = True
    assert save(client, remove, operation='trash').status_code == 409
    assert not drive.files[original][0]['trashed']
    assert client.get(f'{base}/document/{item}/file/original').status_code == 404
    latest = state(drive)
    assert latest['documents'][item]['files'] == {'translation': entry['files']['translation']}
    assert latest['pending_trash'] == {original: item}
    drive.fail_trash = False
    assert client.post('/records/trash/' + original, data={
        'csrf_token': token(client, '/records'), 'head': Store(drive, 'family-a').head(Store(drive, 'family-a').root())[0],
    }).status_code == 303
    assert drive.files[original][0]['trashed']
    assert not state(drive)['pending_trash']


def test_trash_rejects_shared_references_and_picker_sources(client, cabinet):
    drive, year = cabinet
    base = f'/records/year/{year}/documents'
    assert save(client, base + '/new', title='Original', original=upload()).status_code == 303
    item, entry = next(iter(state(drive)['documents'].items()))
    original = entry['files']['original']
    assert save(client, base + '/new', title='Another', original_existing=original).status_code == 303
    for bundle in state(drive)['documents']:
        route = f'{base}/{bundle}/remove/original'
        assert 'Remove and move to Drive trash' not in client.get(route).text
        assert save(client, route, operation='trash').status_code == 409
    other = next(key for key in state(drive)['documents'] if key != item)
    assert save(client, f'{base}/{item}/remove/original').status_code == 303
    assert save(client, f'{base}/{other}/remove/original', operation='trash').status_code == 409
    assert not drive.files[original][0]['trashed']


def test_existing_drive_file_is_access_checked_and_remains_in_place(app, client, cabinet):
    drive, year = cabinet
    drive.create({'id': 'external_file', 'name': 'Fictional reference.pdf', 'mimeType': 'application/pdf',
                  'parents': ['another_folder']}, PDF)
    app.config.update(GOOGLE_PICKER_API_KEY='test-key', GOOGLE_CLOUD_PROJECT_NUMBER='1234')
    path = f'/records/year/{year}/documents/new'
    response = client.get(path)
    assert 'Browse Google Drive' in response.text and 'family-a' not in response.text
    assert client.post('/records/picker-token').status_code == 400
    assert client.post('/records/picker-token', data={'csrf_token': token(client, path)}).json == {
        'access_token': 'family-a'}
    assert save(client, path, title='Invalid', original_existing='../another').status_code == 422
    assert save(client, path, title='Missing', original_existing='unknown_id').status_code == 404
    assert save(client, path, title='Attached', original_existing='external_file').status_code == 303
    assert drive.files['external_file'][0]['parents'] == ['another_folder']
    assert next(iter(state(drive)['documents'].values()))['files']['original'] == 'external_file'


def test_foreign_account_has_no_access(app, client, google, cabinet):
    drive, year = cabinet
    assert save(client, f'/records/year/{year}/documents/new', title='Private A', original=upload()).status_code == 303
    key, entry = next(iter(state(drive)['documents'].items()))
    other = app.test_client()
    step, _ = google
    step(other, subject='family-b')
    _, other_drive = step(other, 'drive', subject='family-b')
    other.post('/records/initialize', data={'csrf_token': token(other, '/records')})
    own_year = year_from(save(other, '/records/year/new', start='2026'))
    assert other.get(f'/records/year/{year}/document/{key}/file/original').status_code == 404
    assert 'Private A' not in other.get('/records').text
    assert save(other, f'/records/year/{own_year}/documents/new', title='Foreign',
                original_existing=entry['files']['original']).status_code == 404
    assert not state(other_drive, 'family-b')['documents']


def test_upload_failure_retries_without_duplicate(client, cabinet):
    drive, year = cabinet
    path = f'/records/year/{year}/documents/new'
    form_data = form(client, path, title='Proof')
    drive.fail_name = 'English translation.pdf'
    assert client.post(path, data={**form_data, 'original': upload(), 'translation': upload()}).status_code == 503
    assert not state(drive)['documents']
    assert client.post(path, data={**form_data, 'original': upload(), 'translation': upload()}).status_code == 303
    assert sum(row['name'] == 'Original.pdf' for row, _ in drive.files.values()) == 1
    assert client.post(path, data=form_data).status_code == 409


def test_invalid_upload_content_and_size(client, cabinet):
    _, year = cabinet
    path = f'/records/year/{year}/documents/new'
    assert save(client, path, title='Unsafe', original=upload(b'<html>')).status_code == 422
    assert save(client, path, title='Too big', original=upload(b'x' * (4 * 1024 * 1024 + 1))).status_code == 413


def test_reporting_outcome_comparison_and_deletion(client, cabinet):
    drive, newer = cabinet
    older = year_from(save(client, '/records/year/new', start='2025'))
    assert save(client, f'/records/year/{older}/documents/new', title='Benefit letter', period='Calendar 2024').status_code == 303
    key = next(iter(state(drive)['documents']))
    base = f'/records/year/{older}/reports'
    assert save(client, base + '/new', title='Fictional allowance', category='Other income', notes='Synthetic note',
                country='Kazakhstan', documents=key, date='2025-04-01').status_code == 303
    report = next(iter(state(drive)['reports']))
    assert 'Fictional allowance' in client.get(f'/records/year/{older}/document/{key}').text
    outcome = f'/records/year/{older}/outcome/details'
    assert save(client, outcome, status='Decision received', documents=key, notes='Fictional decision').status_code == 303
    assert save(client, f'/records/year/{newer}/year/details', name='Second year').status_code == 303
    compare = client.get(f'/records/year/{newer}/compare').text
    for value in ('Second year', 'Other income', 'Calendar 2024', 'Fictional decision', 'Missing from newer year'):
        assert value in compare
    assert save(client, f'{base}/{report}', title='New term', notes='Edited note').status_code == 303
    assert save(client, f'{base}/{report}/remove/entry').status_code == 303
    assert not state(drive)['reports']
    assert save(client, outcome + '/remove/entry').status_code == 303
    assert not state(drive)['outcomes']


def test_missing_and_corrupted_metadata(client, cabinet):
    drive, _ = cabinet
    store = Store(drive, 'family-a')
    root = store.root()
    head, original = store.head(root)
    row, media = drive.files[head]
    drive.files[head] = (row, json.dumps({**original, 'version': 0}).encode())
    assert client.get('/records').status_code == 422
    drive.files[head] = (row, media)
    first = root['appProperties']['phManifest']
    del drive.files[first]
    assert 'manifest is missing' in client.get('/records').text


def test_compare_and_swap_uses_reserved_successor(cabinet):
    drive, _ = cabinet
    store = Store(drive, 'family-a')
    root = store.root()
    head, first = store.head(root)
    second = copy.deepcopy(first)
    store.save(root, head, first)
    with pytest.raises(google_api.GoogleError) as conflict:
        store.save(root, head, second)
    assert conflict.value.status == 409


def test_persistence_after_app_restart(app, client, google, cabinet):
    drive, year = cabinet
    assert save(client, f'/records/year/{year}/documents/new', title='Still here').status_code == 303
    old_cookie = client.get_cookie('session').value
    restarted = create_app(dict(app.config))
    other = restarted.test_client()
    other.set_cookie('session', old_cookie)
    assert other.get('/records').location == '/auth/login'
    google[0](other)
    google[0](other, 'drive')
    assert 'Still here' in other.get('/records').text
    assert state(drive)['years'][year]['name'] == 'AY 2026–2027'



def test_interrupted_manifest_creation_can_resume(client, google):
    step, _ = google
    step(client)
    _, drive = step(client, 'drive')
    drive.fail_name = 'manifest.json'
    path = '/records/initialize'
    data = {'csrf_token': token(client, '/records')}
    assert client.post(path, data=data).status_code == 503
    assert 'Cabinet setup was interrupted' in client.get('/records').text
    assert client.post(path, data=data).status_code == 303
    assert sum(row['name'] == 'Parent Hub' for row, _ in drive.files.values()) == 1
    assert state(drive)['years'] == {}


def test_id_token_verification_rejects_expiry_wrong_audience_issuer_and_signature(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from google.auth import crypt, jwt

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
    public = private_key.public_key().public_bytes(serialization.Encoding.PEM,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo)
    signer = crypt.RSASigner.from_string(pem, key_id='fictional-key')
    response = SimpleNamespace(status=200, data=json.dumps({'fictional-key': public.decode()}).encode())
    monkeypatch.setattr(google_api, 'Request', lambda: (lambda *args, **kwargs: response))
    now = int(datetime.now(timezone.utc).timestamp())
    claims = {'sub': 'fictional', 'aud': 'test-client', 'iss': 'https://accounts.google.com',
              'iat': now - 120, 'exp': now + 60, 'nonce': 'example'}
    valid = jwt.encode(signer, claims)
    assert google_api.identity(valid, 'test-client')['sub'] == 'fictional'
    invalid = [jwt.encode(signer, {**claims, **override}) for override in (
        {'exp': now - 5}, {'aud': 'wrong-client'}, {'iss': 'https://example.invalid'},
    )]
    head, payload, signature = valid.split(b'.')
    invalid.append(b'.'.join((head, payload, (b'A' if signature[:1] != b'A' else b'B') + signature[1:])))
    for token_value in invalid:
        with pytest.raises(google_api.GoogleError):
            google_api.identity(token_value, 'test-client')
