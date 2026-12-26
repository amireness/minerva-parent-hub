from copy import deepcopy
from datetime import date
from html.parser import HTMLParser

import pytest
from sqlalchemy import event, inspect

from parenthub.extensions import db
from parenthub.financial_resources import CATALOG, resource_center, safe_source


URL = '/financial-aid?view=tools'


def test_center_is_public_and_connected_to_financial_aid(client):
    response = client.get(URL)
    assert response.status_code == 200 and response.headers['Cache-Control'] == 'no-store'
    assert '<h1 class="view-heading">Financial Aid Resource Center</h1>' in response.text
    assert '<a class="reference-card" id="resource-deepl"' not in response.text
    assert 'class="resource-group"' not in response.text
    assert '<details class="reference-card"' not in response.text
    assert response.text.count('<dialog class="resource-quick-view"') == 1
    assert 'data-resource="allowance"' in response.text and 'Read a Kazakhstan payslip' in response.text
    for label in ('Scholarships', 'Documents', 'Terminology', 'Tools &amp; Examples',
                  'Common lookups', 'Published Minerva requirements',
                  'Confirm with Minerva Financial Aid', 'Back to Financial Aid guide'):
        assert label in response.text
    assert 'name="q"' in response.text and 'name="country"' in response.text
    assert 'type="file"' not in response.text and 'method="post"' not in response.text
    assert 'href="/financial-aid?view=tools"' in client.get('/financial-aid').text
    for legacy in ('glossary', 'translations', 'documents', 'currency'):
        assert f'href="/financial-aid?view={legacy}"' in response.text
        assert client.get('/financial-aid?view=' + legacy).status_code == 200


@pytest.mark.parametrize(('params', 'result'), [
    ({'q': 'income certificate', 'country': 'kz'}, 'kz-employment-certificate'),
    ({'q': 'Справка о доходах'}, 'kz-employment-certificate'),
    ({'q': 'жалақы мөлшері'}, 'kz-employment-certificate'),
    ({'q': 'RENDIMENTOS'}, 'br-income-withholding'),
    ({'q': 'FORM 13'}, 'in-form-130'),
    ({'q': 'pension allowance'}, 'allowance'),
    ({'q': 'pension allowance'}, 'pension'),
    ({'q': 'tranSLat'}, 'deepl'),
    ({'q': 'WITHHOLD', 'country': 'br'}, 'br-income-withholding'),
])
def test_search_matches_titles_aliases_and_partial_words(client, params, result):
    response = client.get('/financial-aid', query_string={'view': 'tools', **params})
    assert response.status_code == 200
    assert f'id="resource-{result}"' in response.text


def test_country_filter_applies_to_documents_and_preserves_general_references(client):
    page = client.get(URL + '&country=in').text
    assert '<option value="in" selected>' in page
    assert 'id="resource-in-form-130"' in page
    assert 'id="resource-kz-employment-certificate"' not in page
    assert 'id="resource-br-income-withholding"' not in page
    assert 'id="resource-allowance"' in page and 'id="resource-deepl"' in page


def test_combined_filters_empty_state_and_clear(client):
    page = client.get(URL + '&country=kz&category=documents&q=comprovante').text
    assert 'No matching resources found. Try another term or browse the categories.' in page
    assert 'href="/financial-aid?view=tools">Clear search and filters' in page
    assert 'id="resource-br-income-withholding"' not in page
    assert client.get(URL + '&category=documents').text.count('Verified general document information') == 3


def test_allowance_retains_different_payment_types_and_context(client):
    page = client.get(URL + '&q=allowance').text
    for value in ('Government assistance', 'Child benefits', 'pension supplement',
                  'employment allowance', 'issuing organization', 'original-language name', 'source document'):
        assert value in page


def test_document_schema_and_sources():
    assert {entry['country'] for entry in CATALOG['documents']} == set(CATALOG['countries'])
    all_ids = [entry['id'] for group in ('documents', 'terms', 'external') for entry in CATALOG[group]]
    assert len(all_ids) == len(set(all_ids))
    assert set(CATALOG['featured']) <= set(all_ids)
    assert all(safe_source(source) for source in CATALOG['sources'].values())
    for key in ('documents', 'terms', 'external'):
        for entry in CATALOG[key]:
            assert entry['sources'] and set(entry['sources']) <= CATALOG['sources'].keys()
            assert entry['summary']
    for entry in CATALOG['documents']:
        for field in ('original_name', 'language', 'language_name', 'title', 'category', 'description',
                      'issuer', 'contents', 'terminology', 'ambiguity', 'verification_status', 'confirm'):
            assert entry[field]
        assert date.fromisoformat(entry['verified_on'])


@pytest.mark.parametrize('url', ['', 'javascript:alert(1)', '//example.org', 'http://example.org',
                                'https://user@example.org', 'https://', 'https://example.org:999',
                                'https://example.org\\path', ' https://example.org'])
def test_invalid_urls_cannot_be_published(url):
    assert not safe_source({'label': 'Unsafe', 'url': url})


def test_incomplete_evidence_omits_entry_and_featured_link():
    catalog = deepcopy(CATALOG)
    del catalog['sources']['kz-labor']
    catalog['documents'][1]['sources'] = []
    catalog['sources']['deepl-files']['url'] = 'javascript:alert(1)'
    center = resource_center('', '', '', catalog)
    assert [entry['id'] for entry in center['groups']['documents']] == ['br-income-withholding']
    assert 'kz-employment-certificate' not in center['featured']
    assert 'deepl' not in center['featured']


def test_external_links_are_safe_and_search_cannot_inject_html(client):
    class ExternalLinks(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []

        def handle_starttag(self, tag, attributes):
            attributes = dict(attributes)
            if tag == 'a' and attributes.get('target') == '_blank':
                self.links.append(attributes)

    parser = ExternalLinks()
    parser.feed(client.get(URL + '&category=external').text)
    assert len(parser.links) >= len(CATALOG['external'])
    for link in parser.links:
        assert safe_source({'label': 'link', 'url': link['href']})
        assert {'noopener', 'noreferrer'} <= set(link['rel'].split())
    page = client.get('/financial-aid', query_string={'view': 'tools', 'q': '"><script>alert(1)</script>'}).text
    assert '<script>alert(1)</script>' not in page
    assert 'No matching resources found.' in page


def test_legacy_converter_distinguishes_practice_from_reference_rates(client):
    page = client.get('/financial-aid?view=currency').text
    for element in ('id="demo-from"', 'id="demo-to"', 'id="demo-result"', 'id="demo-convert"'):
        assert element in page
    assert 'fixed practice rates' in page and 'current or historical reference rates' in page
    assert CATALOG['sources']['ecb-rates']['url'] in page


def test_translation_example_pairs_russian_and_english_payslip_fields(client):
    page = client.get('/financial-aid?view=translations').text
    assert 'Kazakhstan · Russian · Fictional example' in page
    assert page.count('scope="row"') == 6 and page.count('lang="ru"') == 6
    assert 'ИПН' in page and 'ОПВ' in page
    assert 'KZT 252,000' in page and 'whether it requires a certified translation' in page


def test_card_url_provides_details_without_javascript_and_returns_to_filtered_results(client):
    response = client.get(URL + '&q=income+certificate&country=kz&category=documents&entry=kz-employment-certificate')
    assert response.status_code == 200
    assert 'id="resource-detail"' in response.text and '<dialog' not in response.text
    assert 'Purpose and issuing authority' in response.text
    assert 'Confirm with Minerva Financial Aid' in response.text
    assert 'country=kz&amp;category=documents#resource-kz-employment-certificate">Back to results' in response.text
    assert client.get(URL + '&country=br&entry=kz-employment-certificate').status_code == 404


def test_quick_view_omits_missing_optional_sections(client):
    term = client.get(URL + '&entry=retirement-benefits').text
    assert 'Definition' in term and 'Possible meanings' not in term
    service = client.get(URL + '&entry=wise').text
    assert 'Open Wise converter' in service and 'Provider documentation' in service
    assert 'Keep real financial records out of online translators' not in service
    assert 'Sources and further reading' not in service


def test_public_search_requires_no_database_storage(client, app):
    with app.app_context():
        engine = db.engine
        before = inspect(engine).get_table_names()
        statements = []

        def record(_connection, _cursor, statement, *_):
            statements.append(statement)

        event.listen(engine, 'before_cursor_execute', record)
        try:
            response = client.get(URL + '&q=income&country=kz')
            assert response.status_code == 200
            assert 'Set-Cookie' not in response.headers
        finally:
            event.remove(engine, 'before_cursor_execute', record)
        assert not statements
        assert before == inspect(engine).get_table_names()


def test_explorer_preserves_atlas_and_featured_links(client):
    from parenthub.financial_resources import SCHOLARSHIP_SOURCES, safe_source

    assert sum(len(links) for links in SCHOLARSHIP_SOURCES.values()) == 32
    assert all(safe_source(link) for links in SCHOLARSHIP_SOURCES.values() for link in links)
    response = client.get('/financial-aid?view=tools&category=funding&section=websites')
    assert response.status_code == 200
    assert 'External Scholarship Explorer (32)' in response.text and 'December 10, 2026' in response.text
    assert response.text.count('<summary>Fastweb</summary>') == 1
    assert all(link['url'] in response.text for group in SCHOLARSHIP_SOURCES.values() for link in group)
    search = client.get(URL + '&category=funding&q=Fastweb').text
    assert 'External Scholarship Explorer (1)' in search and 'https://www.fastweb.com/' in search
    detail = client.get('/financial-aid?view=tools&category=funding&entry=funding-us-study')
    assert detail.status_code == 200 and 'href="https://fundingusstudy.org/"' in detail.text


def test_explorer_filters_and_award_evidence(client):
    url = URL + '&category=funding'
    sites = client.get(url + '&section=websites&kind=Search+platform&group=United+States&sort=-label').text
    assert sites.index('<summary>Unigo') < sites.index('<summary>Fastweb')
    assert '$20,000' not in sites and '<summary>IEFA' not in sites
    award = client.get(url + '&section=awards&q=coca+cola').text
    assert '<strong>Closed</strong>' in award and '$20,000' in award
    assert 'https://www.coca-colascholarsfoundation.org/apply/' in award
    assert 'December 25, 2026' in award and '<summary>Fastweb' not in award
    assert 'No matching scholarships' in client.get(url + '&section=websites&kind=Guide&q=Fastweb').text
    assert '<summary>Fastweb' in client.get(URL + '&q=fastweb').text
    assert '<summary>Fastweb' in client.get(url + '&section=websites&kind=bad&sort=bad&group=bad').text


def test_award_filters_sort_and_separation(client):
    url = URL + '&category=funding&section=awards'
    page = client.get(url + '&sort=amount').text
    assert page.index('<summary>HSF') < page.index('<summary>Coca') < page.index('<summary>GE-Reagan')
    assert 'Fastweb' not in page and '2027 application' in page
    filtered = client.get(url + '&group=Non-US+citizen&kind=Closed').text
    assert '<summary>HSF' in filtered and '<summary>GE-Reagan' not in filtered
    assert 'Remove Non-US citizen' in filtered and 'Remove Closed' in filtered
    assert 'No matching scholarships' in client.get(url + '&q=Fastweb').text


def test_application_cutoffs_and_missing_evidence(monkeypatch):
    from datetime import datetime
    from parenthub import financial_resources as resources

    def statuses(instant):
        return {row['label']: row['kind'] for row in resources.award_rows(datetime.fromisoformat(instant))}

    label = 'GE-Reagan Foundation Scholarship Program'
    assert statuses('2027-01-07T19:59:59+00:00')[label] == 'Open'
    assert statuses('2027-01-07T20:00:00+00:00')[label] == 'Closed'
    monkeypatch.setattr(resources, 'AWARDS', [dict(resources.AWARDS[0], cutoff=None)])
    assert list(statuses('2027-01-01T00:00:00+00:00').values()) == ['Unconfirmed']
