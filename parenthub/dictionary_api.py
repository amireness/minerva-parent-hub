"""Look up an English word and validate its definition and attribution."""

import json
import re
from urllib.parse import quote, urlsplit

import requests


ENDPOINT = 'https://api.dictionaryapi.dev/api/v2/entries/en/'
LICENSES = {
    f'https://creativecommons.org/licenses/by-sa/{version}': f'CC BY-SA {version}'
    for version in ('3.0', '4.0')
}


def lookup_word(query):
    """Return a normalized single English word, or None for other input."""
    return query.lower() if re.fullmatch(r"[a-zA-Z]{1,40}(?:[-'][a-zA-Z]{1,15})?", query) else None


def definition_from(payload):
    """Extract one short, attributable sense from a v2 response."""
    if not isinstance(payload, list):
        return None
    for entry in payload:
        if not isinstance(entry, dict) or not isinstance(entry.get('word'), str) or not lookup_word(entry['word']):
            continue
        license_info = entry.get('license')
        links = entry.get('sourceUrls')
        meanings = entry.get('meanings')
        if not isinstance(license_info, dict) or not isinstance(links, list) or not isinstance(meanings, list):
            continue
        license_url = license_info.get('url')
        if not isinstance(license_url, str) or license_url.rstrip('/') not in LICENSES:
            continue
        source = next((link for link in links if wiktionary_entry(link)), None)
        if not source:
            continue
        for meaning in meanings:
            if not isinstance(meaning, dict) or not isinstance(meaning.get('definitions'), list):
                continue
            for sense in meaning['definitions']:
                definition = sense.get('definition') if isinstance(sense, dict) else None
                if not isinstance(definition, str) or not definition.strip() or len(definition) > 600:
                    continue
                example = sense.get('example')
                part = meaning.get('partOfSpeech')
                return {
                    'word': entry['word'], 'definition': definition,
                    'example': example if isinstance(example, str) and len(example) <= 600 else '',
                    'part': part if isinstance(part, str) and len(part) <= 40 else '',
                    'source': source, 'license_url': license_url,
                    'license_name': LICENSES[license_url.rstrip('/')],
                }
    return None


def wiktionary_entry(link):
    """Accept only HTTPS Wiktionary article URLs for provider attribution."""
    if not isinstance(link, str) or any(ord(char) <= 32 or char == '\\' for char in link):
        return False
    try:
        parts = urlsplit(link)
    except ValueError:
        return False
    return parts.scheme == 'https' and parts.netloc == 'en.wiktionary.org' and parts.path.startswith('/wiki/')


def _anonymous_request(request):
    """Return the prepared request unchanged, preventing Requests' implicit netrc authentication."""
    return request


def lookup(query):
    """Return (definition, status) for a single word using bounded, nonretrying I/O."""
    word = lookup_word(query)
    if not word:
        return None, 'missing'
    try:
        # Disallow redirects and cap the response before parsing untrusted JSON.
        with requests.get(ENDPOINT + quote(word, safe=''), timeout=(2, 3), stream=True,
                          allow_redirects=False, auth=_anonymous_request) as response:
            if response.status_code == 404:
                return None, 'missing'
            if response.status_code != 200:
                return None, 'unavailable'
            body = bytearray()
            for chunk in response.iter_content(8192):
                body.extend(chunk)
                if len(body) > 128 * 1024:
                    return None, 'unavailable'
            payload = json.loads(body)
    except (requests.RequestException, ValueError, RecursionError):
        return None, 'unavailable'
    entry = definition_from(payload)
    return entry, 'found' if entry else 'missing' if isinstance(payload, list) else 'unavailable'
