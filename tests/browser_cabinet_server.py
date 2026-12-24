"""Loopback browser-test server with fictional Google and dictionary responses."""

import sys
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flask import redirect, request
from parenthub import create_app, dictionary_api, google_api
from test_google_cabinet import FakeDrive


port = int(sys.argv[1])
app = create_app({'TESTING': True, 'RENDER': False, 'SESSION_COOKIE_SECURE': False,
                  'PREPARE_DATABASE_ON_STARTUP': True, 'GOOGLE_CLIENT_ID': None})
drive = FakeDrive({})
claims = {}
if '--intercept-google-origin' not in sys.argv:
    google_api.AUTH_URL = f'http://127.0.0.1:{port}/_mock/google'
google_api.exchange = lambda *_: {
    'id_token': 'synthetic', 'access_token': 'synthetic-token',
    'scope': google_api.DRIVE_SCOPE, 'token_type': 'Bearer', 'expires_in': 3600,
}
google_api.identity = lambda *_: claims.copy()
google_api.Drive = lambda _: drive
google_api.revoke = lambda _: None


def mock_dictionary(word):
    """Return a predictable licensed-shape fixture without contacting the provider."""
    if word == 'hello':
        payload = [{
            'word': word,
            'meanings': [{'partOfSpeech': 'interjection', 'definitions': [
                {'definition': 'A greeting used when meeting someone.', 'example': 'Hello, everyone.'},
            ]}],
            'license': {'url': 'https://creativecommons.org/licenses/by-sa/3.0'},
            'sourceUrls': ['https://en.wiktionary.org/wiki/hello'],
        }]
        return dictionary_api.definition_from(payload), 'found'
    return None, 'missing'


dictionary_api.lookup = mock_dictionary


@app.get('/_mock/configure')
def configure():
    app.config.update(GOOGLE_CLIENT_ID='browser-client', GOOGLE_CLIENT_SECRET='fictional',
                      GOOGLE_REDIRECT_URI=f'http://127.0.0.1:{port}/auth/google/callback')
    return redirect('/auth/login')


@app.get('/_mock/google')
def authorize():
    claims.update(sub='fictional-browser-family', name='Fictional Family', nonce=request.args['nonce'])
    result = {'error': 'access_denied'} if request.args.get('cancel') == '1' else {'code': 'synthetic'}
    return redirect('/auth/google/callback?' + urlencode({**result, 'state': request.args['state']}))


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=port, use_reloader=False)
