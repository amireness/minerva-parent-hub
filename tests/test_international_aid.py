import pytest

def test_public_preparation_has_connected_guides_and_no_upload(client):
    page = client.get('/financial-aid')
    assert page.status_code == 200
    assert 'What is financial aid?' in page.text and 'type="file"' not in page.text
    assert 'New to financial aid?' not in page.text
    assert page.text.count('href="/financial-aid?view=learn&amp;topic=understand" aria-current="step"') == 2
    assert 'What is financial aid?' in client.get('/financial-aid?view=overview').text
    assert 'Example amount' not in page.text and 'Fictional original excerpt' not in page.text
    for view, text in [('glossary', 'id="term-income"'), ('translations', 'Fictional original excerpt'),
                       ('currency', 'Illustrative rates authored'), ('process', 'Financial Aid Questionnaire')]:
        assert text in client.get('/financial-aid?view=' + view).text
    tools = client.get('/financial-aid?view=tools').text
    assert tools.count('href="/financial-aid?view=tools" aria-current="step"') == 2
    for view in ('glossary', 'translations', 'currency', 'documents'):
        assert f'view={view}"' in tools
    assert 'Preparation checklist' not in page.text and 'Log in to save progress' not in page.text
    tool = client.get('/financial-aid?view=glossary&return_step=records&term=income').text
    assert 'Back to Useful Tools' in tool
    assert 'id="term-income"' in tool and ' open>' in tool


def test_learning_journey_explains_aid_before_preparation(client):
    page = client.get('/financial-aid')
    assert page.status_code == 200 and 'What is financial aid?' in page.text
    topics = [
        ('understand', 'Financial aid helps students', 'process'),
        ('process', 'Tax returns are one part', 'role'),
        ('role', 'The student keeps control', 'forms'),
        ('forms', 'https://www.minerva.edu/financial-aid-center/', 'offer'),
        ('offer', 'Expected family contribution', None),
    ]
    for key, content, following in topics:
        page = client.get('/financial-aid?view=learn&topic=' + key)
        assert page.status_code == 200
        assert content in page.text and 'Save and next' not in page.text
        expected = f'topic={following}">Next' if following else 'view=tools">Useful Tools'
        assert expected in page.text
        assert 'Review checklist' not in page.text and 'Keep real financial details' not in page.text
        assert ('Official Minerva Financial Aid' in page.text) == (key == 'forms')
    assert client.get('/financial-aid?view=learn&topic=invalid').status_code == 404


@pytest.mark.parametrize(('query', 'destination'), [
    ('view=step', '/financial-aid?view=learn&topic=understand'),
    ('view=step&step=forms', '/financial-aid?view=learn&topic=forms'),
    ('view=step&step=dates', '/deadlines'),
    ('view=step&step=records', '/financial-aid?view=documents'),
    ('view=step&step=translations', '/financial-aid?view=translations'),
    ('view=step&step=review', '/financial-aid?view=currency'),
    ('view=step&step=submission', '/financial-aid?view=learn&topic=forms'),
    ('view=review', '/financial-aid?view=tools'),
])
def test_retired_preparation_urls_redirect(client, query, destination):
    response = client.get('/financial-aid?' + query)
    assert response.status_code == 302
    assert response.location == destination
    assert client.get(response.location).status_code == 200
