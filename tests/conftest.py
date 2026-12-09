import re

import pytest

from parenthub import create_app
from parenthub.commands import seed_content
from parenthub.extensions import db


@pytest.fixture
def app(tmp_path):
    application = create_app({
        'TESTING': True,
        'SECRET_KEY': 'test-only-secret',
        'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + (tmp_path / 'test.sqlite').as_posix(),
    })
    with application.app_context():
        db.create_all()
        seed_content()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def token(client, path):
    response = client.get(path, follow_redirects=True)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.text)
    assert match, response.text
    return match.group(1)
