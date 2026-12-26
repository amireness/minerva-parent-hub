"""Public, source-linked financial aid references bundled with the app."""

import json
import re
from datetime import datetime, timezone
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


ATLAS_REVIEW = 'December 10, 2026'
AWARDS = json.loads(Path(__file__).with_name('scholarships.json').read_text(encoding='utf-8'))
REGIONS = {
    'For international students': 'International',
    'Guides to paying for US study': 'United States',
    'US search sites': 'United States',
    'In the US without citizenship': 'United States',
    'Opportunities for Africans': 'Africa',
    'After School Africa': 'Africa',
    'Buddy4Study (India)': 'India',
    'Becas y Convocatorias (Latin America)': 'Latin America',
    'ICETEX (Colombia)': 'Colombia',
    'Estudar Fora (Brazil)': 'Brazil',
}


def website_rows(directory):
    """Project ATLAS headings into regions without inferring citizenship rules."""
    previews = {title: (key, summary) for key, (title, summary) in FEATURED_FUNDING.items()}
    for category, links in directory.items():
        heading = category.split(' (')[0]
        for link in links:
            entry_id, summary = previews.get(link['label'], ('', ''))
            yield dict(link, entry_id=entry_id, summary=summary, category=heading,
                       group=REGIONS.get(link['label'], REGIONS.get(heading, 'Unconfirmed')),
                       source='ATLAS', reviewed=ATLAS_REVIEW)


def award_rows(now):
    """A dated application cannot remain open after its provider cutoff."""
    for award in AWARDS:
        if not safe_source(award) or not safe_source(award.get('application', award)):
            continue
        deadline = award.get('cutoff')
        status = 'Unconfirmed'
        if deadline and len(deadline) == 10:
            if now.date().isoformat() > deadline:
                status = 'Closed'
        elif deadline and now >= datetime.fromisoformat(deadline):
            status = 'Closed'
        elif deadline and award.get('confirmed_open'):
            status = 'Open'
        yield dict(award, kind=status)


def scholarship_explorer(directory, words, section, group, kind, sort):
    """Search within one collection. Global searches prefer matching awards."""
    def matches(row):
        text = search_text(' '.join(str(value) for value in row.values()))
        return all(word in text for word in words)

    awards = list(award_rows(datetime.now(timezone.utc)))
    websites = list(website_rows(directory))
    if section not in ('awards', 'websites'):
        section = 'websites' if words and not any(map(matches, awards)) else 'awards'
    sites = section == 'websites'
    rows = websites if sites else awards
    columns = ({'label': 'Website', 'kind': 'Focus', 'group': 'Region', 'reviewed': 'Last Reviewed'}
               if sites else {'label': 'Scholarship Name', 'tags': 'Tags', 'amount': 'Award', 'cutoff': 'Deadline'})
    groups = sorted({row['group'] for row in rows}) if sites else ['US citizen', 'Non-US citizen']
    kinds = sorted({row['kind'] for row in rows}) if sites else ['Open', 'Closed', 'Unconfirmed']
    group = group if group in groups else ''
    kind = kind if kind in kinds else ''
    selected = [row for row in rows if matches(row) and (not kind or row['kind'] == kind)
                and (not group or group in ([row['group']] if sites else row['nationality']))]
    if sort.lstrip('-') not in columns or sort.startswith('--'):
        sort = 'label'
    field = sort.removeprefix('-')
    selected.sort(key=lambda row: row['label'].casefold())
    selected.sort(key=lambda row: row['maximum'] if field == 'amount' else str(row.get(field, '')).casefold(),
                  reverse=sort.startswith('-'))
    return dict(rows=selected, groups=groups, kinds=kinds, columns=columns, section=section,
                group=group, kind=kind, sort=sort)


def resource_center(query, country, category, catalog=CATALOG, *, entry_id='',
                    section='', group='', kind='', sort='label'):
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
            'action': 'Visit resource', 'source_type': f'Unofficial ATLAS list checked {ATLAS_REVIEW}.',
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
    if category != 'funding':
        section = group = kind = sort = ''
    explorer = scholarship_explorer(scholarships, words, section, group, kind, sort)
    return {
        'query': query, 'country': country, 'category': category, 'countries': countries,
        'categories': CATEGORIES, 'groups': groups, 'sources': sources,
        'minerva_context': context if context['source'] in sources else None,
        'featured': {key: entries_by_id[key] for key in catalog['featured'] if key in entries_by_id},
        'selected': entries_by_id.get(entry_id),
        'explorer': explorer,
    }
