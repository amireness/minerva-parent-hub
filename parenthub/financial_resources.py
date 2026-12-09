"""Public, source-linked financial aid references bundled with the app."""

import json
import re
from pathlib import Path
from unicodedata import normalize
from urllib.parse import urlsplit


CATALOG = json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))
CATEGORIES = {
    'documents': 'Financial Document Reference Library',
    'terms': 'Financial Terminology Guide',
    'external': 'Recommended External Resources',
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
    countries = catalog['countries']
    country = country if country in countries else ''
    category = category if category in CATEGORIES else ''
    words = search_text(query).split()
    sources = {key: value for key, value in catalog['sources'].items() if safe_source(value)}
    groups = {}
    entries_by_id = {}
    for key in CATEGORIES:
        if category and key != category:
            continue
        entries = []
        for entry in catalog[key]:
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
    return {
        'query': query, 'country': country, 'category': category, 'countries': countries,
        'categories': CATEGORIES, 'groups': groups, 'sources': sources,
        'minerva_context': context if context['source'] in sources else None,
        'featured': {key: entries_by_id[key] for key in catalog['featured'] if key in entries_by_id},
        'selected': entries_by_id.get(entry_id),
    }
