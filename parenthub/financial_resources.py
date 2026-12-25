"""Public, source-linked financial aid references bundled with the app."""

import json
import re
from pathlib import Path
from unicodedata import normalize
from urllib.parse import urlsplit


CATALOG = json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))
SCHOLARSHIP_SOURCES = json.loads(Path(__file__).with_name('scholarship_sources.json').read_text(encoding='utf-8'))
FEATURED_FUNDING = {
    'funding-us-study': ('Funding for US Study (Institute of International Education)',
                         'Filter scholarships and grants by country, field of study, or award type.'),
    'education-usa': ('EducationUSA (US Department of State)',
                      'Find guidance on financing study in the United States.'),
    'nafsa-funding': ('NAFSA: Financial Aid for Undergraduate International Students',
                      'Review funding options and what to include in a student budget.'),
}
CATEGORIES = {
    'documents': 'Financial Document Reference Library',
    'terms': 'Financial Terminology Guide',
    'external': 'Recommended External Resources',
    'funding': 'Scholarships and other funding',
}


def safe_source(source):
    if not source or not isinstance(source.get('url'), str) or not source.get('label'):
        return False
    url = source['url']
    if any(char.isspace() or ord(char) < 32 or char == '\\' for char in url):
        return False
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'https' and bool(parts.hostname)
                and parts.username is None and parts.port in (None, 443))
    except ValueError:
        return False


def search_text(value):
    return re.sub(r'[^\w]+', ' ', normalize('NFKC', value).casefold().replace('_', ' '))


def resource_center(query, country, category, catalog=CATALOG, *, entry_id=''):
    """Return searchable resource groups and a matching direct-entry view, if requested."""
    countries = catalog['countries']
    country = country if country in countries else ''
    category = category if category in CATEGORIES else ''
    words = search_text(query).split()
    sources = {key: value for key, value in catalog['sources'].items() if safe_source(value)}
    scholarships = {group: [link for link in links if safe_source(link)]
                    for group, links in SCHOLARSHIP_SOURCES.items()}
    funding = {link['label']: link for links in scholarships.values() for link in links}
    funding_entries = []
    for key, (title, summary) in FEATURED_FUNDING.items():
        if title not in funding:
            continue
        sources[key] = funding[title]
        funding_entries.append({
            'id': key, 'title': title, 'summary': summary, 'description': summary,
            'category': 'Scholarships and funding', 'sources': [key], 'destination': key,
            'action': 'Visit resource', 'source_type': 'Unofficial ATLAS list checked December 10, 2026.',
            'limitations': 'Check citizenship, country, university, and program eligibility with each provider.',
        })
    groups = {}
    entries_by_id = {}
    for key in CATEGORIES:
        if category and key != category:
            continue
        entries = []
        for entry in funding_entries if key == 'funding' else catalog[key]:
            references = entry.get('sources', [])
            if not references or any(source not in sources for source in references):
                continue
            if key == 'external' and entry.get('destination') not in references:
                continue
            place = countries.get(entry.get('country'), '')
            if key == 'documents' and country and entry['country'] != country:
                continue
            searchable = search_text(' '.join([
                entry['title'], entry.get('original_name', ''), entry['summary'], entry['description'],
                entry.get('category', ''), place, *entry.get('aliases', []),
            ]))
            if not all(word in searchable for word in words):
                continue
            entries.append(entry)
            entries_by_id[entry['id']] = (key, entry)
        if entries:
            groups[key] = entries
    context = catalog['minerva_context']
    matching_scholarships = {
        group: matches for group, links in scholarships.items()
        if (matches := [link for link in links if all(
            word in search_text(f"{group} {link['label']} {link['url']}") for word in words
        )])
    }
    return {
        'query': query, 'country': country, 'category': category, 'countries': countries,
        'categories': CATEGORIES, 'groups': groups, 'sources': sources,
        'minerva_context': context if context['source'] in sources else None,
        'featured': {key: entries_by_id[key] for key in catalog['featured'] if key in entries_by_id},
        'selected': entries_by_id.get(entry_id),
        'scholarships': matching_scholarships,
    }
