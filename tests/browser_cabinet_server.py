"""Loopback browser-test server. All Google interactions are fictional."""

import sys
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flask import redirect, request
from parenthub import create_app, google_api
from test_google_cabinet import FakeDrive


port = int(sys.argv[1])
app = create_app({'TESTING': True, 'RENDER': False, 'SESSION_COOKIE_SECURE': False,
                  'PREPARE_DATABASE_ON_STARTUP': True, 'GOOGLE_CLIENT_ID': None})
drive = FakeDrive({})
claims = {}
google_api.AUTH_URL = f'http://127.0.0.1:{port}/_mock/google'
google_api.exchange = lambda *_: {
    'id_token': 'synthetic', 'access_token': 'synthetic-token',
    'scope': google_api.DRIVE_SCOPE, 'token_type': 'Bearer', 'expires_in': 3600,
}
google_api.identity = lambda *_: claims.copy()
google_api.Drive = lambda _: drive
google_api.revoke = lambda _: None


@app.get('/_mock/configure')
def configure():
    app.config.update(GOOGLE_CLIENT_ID='browser-client', GOOGLE_CLIENT_SECRET='fictional',
                      GOOGLE_REDIRECT_URI=f'http://127.0.0.1:{port}/auth/google/callback')
    return redirect('/auth/login')


@app.get('/_mock/google')
def authorize():
    claims.update(sub='fictional-browser-family', name='Fictional Family', nonce=request.args['nonce'])
    return redirect('/auth/google/callback?' + urlencode({'code': 'synthetic', 'state': request.args['state']}))


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=port, use_reloader=False)
