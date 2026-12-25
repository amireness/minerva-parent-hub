"""Exercise the terminology category and mocked external dictionary transport."""

from unittest.mock import MagicMock

import pytest
import requests

from parenthub import dictionary_api
from parenthub.financial_resources import CATALOG


URL = '/financial-aid?view=tools&category=terms'
ENTRY = {
    'word': 'hello',
    'meanings': [{'partOfSpeech': 'interjection', 'definitions': [
        {'definition': '<img src=x onerror=alert(1)> A fictional definition.', 'example': 'Hello, there.'},
    ]}],
    'license': {'url': 'https://creativecommons.org/licenses/by-sa/3.0'},
    'sourceUrls': ['javascript:alert(1)', 'https://en.wiktionary.org/wiki/hello'],
}


def mock_response(monkeypatch, body, status=200):
    """Replace HTTP with a streamed response and return the request mock."""
    response = MagicMock(status_code=status)
    response.__enter__.return_value = response
    response.iter_content.return_value = iter([body])
    request = MagicMock(return_value=response)
    monkeypatch.setattr(dictionary_api.requests, 'get', request)
    return request


def test_dictionary_rows_preserve_existing_terms_and_source_context(client):
    """Every catalog term appears as a disclosure with scoped Minerva guidance."""
    page = client.get(URL).text
    assert 'Search a financial term...' in page
    assert 'Document country' not in page
    assert all(f'id="resource-{term["id"]}"' in page for term in CATALOG['terms'])
    assert page.count('class="dictionary-row"') == len(CATALOG['terms'])
    efc = page.split('id="resource-efc"', 1)[1].split('</details>', 1)[0]
    assert 'How Minerva uses this term' in efc and 'July 2026, p. 5' in efc
    gross = page.split('id="resource-gross-income"', 1)[1].split('</details>', 1)[0]
    assert 'How Minerva uses this term' not in gross
    assert client.get(URL + '&entry=allowance').status_code == 200


@pytest.mark.parametrize(('query', 'entry'), [('eFc', 'efc'), ('GrOsS', 'gross-income'), ('take-home pay', 'net-income')])
def test_search_prefers_local_matches(client, monkeypatch, query, entry):
    """Aliases and partial matches prevent requests even if lookup is requested."""
    request = mock_response(monkeypatch, b'[]')
    page = client.get('/financial-aid', query_string={
        'view': 'tools', 'category': 'terms', 'q': query, 'dictionary': 1,
    }).text
    assert f'id="resource-{entry}"' in page
    request.assert_not_called()


def test_lookup_is_explicit_and_safely_attributed(client, monkeypatch):
    """Require deliberate lookup and escape all provider-supplied text."""
    import json

    request = mock_response(monkeypatch, json.dumps([ENTRY]).encode())
    page = client.get(URL + '&q=hello').text
    assert '0 local matches' in page and 'Oxford Learner' in page
    request.assert_not_called()
    result = client.get(URL + '&q=hello&dictionary=1')
    assert 'Set-Cookie' not in result.headers
    assert 'interjection' in result.text and 'Hello, there.' in result.text
    assert 'Wiktionary contributors' in result.text and 'CC BY-SA 3.0' in result.text
    assert '&lt;img src=x onerror=alert(1)&gt;' in result.text and '<img src=x' not in result.text
    assert 'javascript:alert' not in result.text
    assert request.call_args.args == (dictionary_api.ENDPOINT + 'hello',)
    assert request.call_args.kwargs['timeout'] == (2, 3)
    assert not request.call_args.kwargs['allow_redirects']


@pytest.mark.parametrize(('body', 'status'), [(b'', 404), (b'{', 200), (b'{}', 200), (b'[]', 200), (b'', 429)])
def test_lookup_failures_offer_dictionary_links(client, monkeypatch, body, status):
    """Give readers external links when the service returns no usable entry."""
    mock_response(monkeypatch, body, status)
    page = client.get(URL + '&q=hello&dictionary=1').text
    assert 'No dictionary definition was found.' in page
    assert 'oxfordlearnersdictionaries.com/search/english/?q=hello' in page
    assert 'dictionary.cambridge.org/search/english/direct/?q=hello' in page


@pytest.mark.parametrize('error', [requests.ConnectionError, requests.Timeout])
def test_transport_failure_is_recoverable(client, monkeypatch, error):
    """Surface connection and timeout failures without exposing exceptions."""
    monkeypatch.setattr(dictionary_api.requests, 'get', MagicMock(side_effect=error))
    page = client.get(URL + '&q=hello&dictionary=1').text
    assert 'temporarily unavailable' in page and 'No dictionary definition was found.' in page


def test_unlicensed_results_are_omitted():
    """Require a supported content license and a safe attribution source."""
    assert dictionary_api.definition_from([{**ENTRY, 'license': {'url': 'https://example.com/license'}}]) is None
    assert dictionary_api.definition_from([{**ENTRY, 'sourceUrls': ['https://example.com/wiki/hello']}]) is None
