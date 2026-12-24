import pytest

def test_public_preparation_has_connected_guides_and_no_upload(client):
    page = client.get('/financial-aid')
    assert page.status_code == 200
    assert 'What is financial aid?' in page.text and 'type="file"' not in page.text
    assert 'New to financial aid?' not in page.text
    assert 'aria-label="Financial Aid questions"' in page.text
    assert 'view=cost' in page.text and 'id="learn-understand"' not in page.text
    assert 'What is financial aid?' in client.get('/financial-aid?view=overview').text
    assert 'Example amount' not in page.text and 'Fictional original excerpt' not in page.text
    for view, text in [('glossary', 'id="term-income"'), ('translations', 'Fictional original excerpt'),
                       ('currency', 'Illustrative rates authored'), ('process', 'Financial Aid Questionnaire')]:
        assert text in client.get('/financial-aid?view=' + view).text
    tools = client.get('/financial-aid?view=tools').text
    assert 'aria-label="Resource categories"' in tools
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
    for key, content, _ in topics:
        page = client.get('/financial-aid?view=learn&topic=' + key)
        assert page.status_code == 200
        assert content in page.text and 'Save and next' not in page.text
        assert 'Financial Aid topics' in page.text and '>Next</a>' not in page.text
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
def test_winter_financial_aid_sources_and_context(client):
    costs = client.get('/financial-aid?view=cost').text
    assert all(value in costs for value in ('2027–2028', '$54,000', '$5,600', '$59,600', '$600', '$5,000'))
    assert 'evaluates aid applications separately' in client.get('/financial-aid?topic=understand').text
    roles = client.get('/financial-aid?view=process').text
    assert all(value in roles for value in ('OANDA', 'CBFinAid ID', 'home currency', 'Financial Aid Center'))
    assert 'general practice only' in client.get('/financial-aid?view=currency').text
    prep = client.get('/financial-aid?topic=role').text
    assert all(value in prep for value in ('two most recent years', '12 recent months',
                                            'itemized bank statements', 'Highlight employment income',
                                            'own English translation'))
    follow_up = client.get('/financial-aid?topic=forms').text
    assert all(value in follow_up for value in ('After you submit', 'which section can be reopened',
                                                 'https://www.minerva.edu/events/'))
    direct = client.get('/financial-aid?topic=forms&follow_up=1').text
    assert 'id="after-submission" class="aid-term" open' in direct
    offer = client.get('/financial-aid?topic=offer').text
    assert all(value in offer for value in ('$15,450', '$10,200', '$28,350', '$5,000 example work-study'))


def test_optional_tour_needs_no_google_access(client):
    home = client.get('/').text
    assert 'Minerva Family Hub' in home
    assert 'Fictional cabinet example' in client.get('/help').text
    assert 'popover="manual"' in home and 'context-help' not in client.get('/auth/login').text
    assert 'data-tour-start hidden' in home
    assert 'data-tour-start hidden' in client.get('/financial-aid').text
