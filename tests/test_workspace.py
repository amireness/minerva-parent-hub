from parenthub.extensions import db
from parenthub.models import Resource


def test_public_home_explains_app_and_has_working_actions(client):
    response = client.get('/')
    assert response.status_code == 200
    for text in ['Sign in with Google', 'Admissions',
                 'Financial Aid', 'Deadlines', 'Help', 'Independent prototype']:
        assert text in response.text
    assert '/auth/register' not in response.text
    for path in ('/auth/login', '/guide', '/financial-aid', '/deadlines', '/help'):
        assert f'href="{path}"' in response.text
    assert '<iframe' not in response.text



def test_guidance_sections_and_source_links(client):
    topics = {
        'understand': 'https://www.minerva.edu/apply/',
        'student': 'timed online exercises',
        'school': 'a link the student shares',
        'parent': 'Enrollment Agreement',
        'documents': 'Separate Financial Aid guidance',
        'next': 'confirmation email',
    }
    assert 'id="admissions-understand"' in client.get('/guide').text
    for index, (topic, expected) in enumerate(topics.items()):
        response = client.get(f'/guide?topic={topic}')
        assert response.status_code == 200
        assert expected in response.text
        assert f'href="/guide?topic={topic}" aria-current="step"' in response.text
        assert 'target="_blank" rel="noopener noreferrer"' in response.text
        remaining = list(topics)[index + 1:]
        if remaining:
            assert f'href="/guide?topic={remaining[0]}">Next' in response.text
        assert 'name="completed"' not in response.text
    assert client.get('/guide?topic=unknown').status_code == 404


def test_new_resources_keep_provenance_and_search(client, app):
    text = client.get('/resources?topic=Planning+ahead').text
    assert 'https://www.minerva.edu/academic-calendar/' in text
    assert 'not an admissions deadline schedule' in text
    assert 'Last verified 2026-11-11' in text
    assert 'Understanding Minerva' in client.get('/resources?q=discussion').text
    with app.app_context():
        resources = db.session.scalars(db.select(Resource)).all()
        assert all(resource.url.startswith('https://www.minerva.edu/') for resource in resources)
