import pytest


@pytest.mark.parametrize('path', ['/account', '/application-progress', '/student/preparation'])
def test_legacy_signed_in_sections_redirect(client, path):
    assert client.get(path).location == '/auth/login'


def test_legacy_preparation_link_stays_public(client):
    response = client.get('/aid-preparation', follow_redirects=True)
    assert response.status_code == 200
    assert 'Financial Aid Resource Center' in response.text
