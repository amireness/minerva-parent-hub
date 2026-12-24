"""Google OAuth and Drive transport. Provider responses never reach user-facing errors."""

import json
import secrets

import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.file'
IDENTITY_SCOPE = 'openid profile'
API = 'https://www.googleapis.com/drive/v3/files'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'
FOLDER = 'application/vnd.google-apps.folder'


class GoogleError(Exception):
    def __init__(self, status=503):
        self.status = status


def fetch(method, url, *, limit=2 * 1024 * 1024, **kwargs):
    try:
        with requests.request(method, url, timeout=(5, 25), stream=True,
                              allow_redirects=False, **kwargs) as response:
            if not response.ok or response.is_redirect:
                status = response.status_code
                if status == 403 and url.startswith(('https://www.googleapis.com/drive/',
                                                      'https://www.googleapis.com/upload/drive/')):
                    reason_body = next(response.iter_content(8192), b'')
                    if any(reason in reason_body for reason in (
                        b'rateLimitExceeded', b'userRateLimitExceeded', b'quotaExceeded', b'dailyLimitExceeded'
                    )):
                        status = 429
                    elif b'storageQuotaExceeded' in reason_body:
                        status = 507
                raise GoogleError(status)
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                if len(body) > limit:
                    raise GoogleError(413)
            return bytes(body)
    except requests.RequestException:
        raise GoogleError() from None


def decode(body):
    try:
        def unique(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError
            return result

        return json.loads(body, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise GoogleError(422) from None


def exchange(config, code, verifier):
    return decode(fetch('POST', TOKEN_URL, data={
        'code': code, 'code_verifier': verifier, 'grant_type': 'authorization_code',
        'client_id': config['GOOGLE_CLIENT_ID'], 'client_secret': config['GOOGLE_CLIENT_SECRET'],
        'redirect_uri': config['GOOGLE_REDIRECT_URI'],
    }))


def identity(token, audience):
    try:
        transport = Request()

        def request_certificate(url, **kwargs):
            return transport(url, **kwargs, timeout=10)

        return id_token.verify_oauth2_token(token, request_certificate, audience)
    except (ValueError, GoogleAuthError, requests.RequestException):
        raise GoogleError(401) from None


def revoke(token):
    fetch('POST', 'https://oauth2.googleapis.com/revoke', data={'token': token})


class Drive:
    def __init__(self, token):
        self.headers = {'Authorization': 'Bearer ' + token}

    def list(self, query, fields, *, include_trash=False):
        page = None
        for _ in range(25):
            result = decode(fetch('GET', API, headers=self.headers, params={
                'q': query if include_trash else 'trashed = false and ' + query, 'spaces': 'drive', 'pageSize': 100,
                'fields': 'nextPageToken,incompleteSearch,files(' + fields + ')',
                'pageToken': page,
            }))
            if result.get('incompleteSearch'):
                raise GoogleError()
            yield from result['files']
            page = result.get('nextPageToken')
            if not page:
                return
        raise GoogleError(413)

    def reserve(self):
        return decode(fetch('GET', API + '/generateIds', headers=self.headers,
                            params={'count': 1, 'space': 'drive'}))['ids'][0]

    def get(self, file_id, fields):
        return decode(fetch('GET', API + '/' + file_id, headers=self.headers,
                            params={'fields': fields}))

    def read(self, file_id):
        return decode(fetch('GET', API + '/' + file_id, headers=self.headers,
                            params={'alt': 'media'}, limit=1024 * 1024))

    def trash(self, file_id):
        result = decode(fetch('PATCH', API + '/' + file_id, headers=self.headers, json={'trashed': True},
                              params={'fields': 'id,trashed'}))
        if not isinstance(result, dict) or result.get('id') != file_id or result.get('trashed') is not True:
            raise GoogleError()

    def create(self, metadata, media=None, content_type=None):
        if media is None:
            return decode(fetch('POST', API, headers=self.headers, json=metadata,
                                params={'fields': 'id'}))
        boundary = secrets.token_hex(24)
        body = (f'--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'.encode()
                + json.dumps(metadata).encode()
                + f'\r\n--{boundary}\r\nContent-Type: {content_type}\r\n\r\n'.encode()
                + media + f'\r\n--{boundary}--\r\n'.encode())
        return decode(fetch('POST', UPLOAD, data=body, params={'uploadType': 'multipart', 'fields': 'id'},
                            headers={**self.headers, 'Content-Type': f'multipart/related; boundary={boundary}'}))
