import pytest

from conftest import token


@pytest.mark.parametrize('path', ['/auth/google', '/auth/drive', '/auth/logout', '/auth/disconnect',
                                  '/records/initialize', '/records/year/new', '/records/picker-token'])
def test_auth_and_cabinet_mutations_require_csrf(client, path):
    assert client.post(path).status_code == 400
    assert client.post(path, data={'csrf_token': 'invalid'}).status_code == 400


def test_local_password_posts_retired(client):
    for path in ('/auth/login', '/auth/register'):
        assert client.post(path, data={'email': 'fictional@example.com', 'password': 'fictional'}).status_code == 405


def test_protected_route_rejects_forged_cookie(client):
    client.set_cookie('session', 'forged')
    assert client.get('/records').location == '/auth/login'


def test_protected_auth_mutations_redirect_when_signed_out(client, app):
    app.config.update(GOOGLE_CLIENT_ID='test', GOOGLE_CLIENT_SECRET='test',
                      GOOGLE_REDIRECT_URI='http://127.0.0.1:5000/auth/google/callback')
    for path in ('/auth/logout', '/auth/disconnect', '/auth/drive', '/records/initialize'):
        response = client.post(path, data={'csrf_token': token(client, '/auth/login')})
        assert response.location == '/auth/login'


def test_production_configuration_forces_https(app, client):
    app.config.update(RENDER=True, GOOGLE_CLIENT_ID='test', GOOGLE_CLIENT_SECRET='test',
                      GOOGLE_REDIRECT_URI='http://127.0.0.1:5000/auth/google/callback')
    assert 'site administrator' in client.get('/auth/login').text


def test_https_oauth_start_preserves_same_origin_referrer_for_csrf(app, client):
    app.config.update(GOOGLE_CLIENT_ID='test', GOOGLE_CLIENT_SECRET='test', SESSION_COOKIE_SECURE=True,
                      GOOGLE_REDIRECT_URI='https://hub.example/auth/google/callback')
    base = 'https://hub.example'
    page = client.get('/auth/login', base_url=base)
    assert page.headers['Referrer-Policy'] == 'same-origin'
    assert 'Secure' in page.headers['Set-Cookie']
    import re

    key = re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]
    response = client.post('/auth/google', base_url=base, data={'csrf_token': key},
                           headers={'Referer': base + '/auth/login'})
    assert response.status_code == 200
    assert 'content="0;url=https://accounts.google.com/' in response.text
    assert response.headers['Referrer-Policy'] == 'no-referrer'
    callback = client.get('/auth/google/callback?code=synthetic', base_url=base)
    assert callback.headers['Referrer-Policy'] == 'no-referrer'
