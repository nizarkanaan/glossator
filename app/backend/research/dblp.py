"""DBLP API client: computer science bibliography search and DOI lookup (no key required)."""
from . import base, http, records

API = 'https://dblp.org/search/publ/api'
MAX_RESULTS = 100


def _text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get('text'), str):
        return value['text']
    return None


def _authors(info):
    authors = info.get('authors')
    if isinstance(authors, dict):
        block = authors.get('author')
    elif isinstance(authors, (list, str)):
        block = authors
    else:
        return []
    if isinstance(block, (dict, str)):
        block = [block]
    if not isinstance(block, list):
        return []
    names = []
    for item in block:
        text = _text(item)
        if text:
            names.append(text)
    return names


def _record(hit):
    info = hit.get('info') if isinstance(hit, dict) else None
    if not isinstance(info, dict):
        return None
    title = _text(info.get('title'))
    if isinstance(title, str) and title.endswith('.'):
        title = title[:-1]
    doi = records.normalize_doi(_text(info.get('doi')))
    ee = info.get('ee')
    if isinstance(ee, list):
        ee = ee[0] if ee else None
    ee_url = _text(ee)
    url = _text(info.get('url')) or ee_url
    venue = info.get('venue')
    if isinstance(venue, list):
        venue = venue[0] if venue else None
    venue = _text(venue)
    return records.make(
        'dblp', title=title, authors=_authors(info), year=info.get('year'),
        venue=venue, doi=doi, url=url,
    )


def _hits(body):
    if not isinstance(body, dict):
        return []
    result = body.get('result')
    hits_box = result.get('hits') if isinstance(result, dict) else None
    hits = hits_box.get('hit') if isinstance(hits_box, dict) else None
    if isinstance(hits, dict):
        hits = [hits]
    if not isinstance(hits, list):
        return []
    return [r for r in (_record(h) for h in hits) if r is not None]


class Source(base.Source):
    name = 'dblp'
    title = 'DBLP'
    hosts = http.HOSTS['dblp']
    credential = None
    credential_kind = None
    required = False
    capabilities = ('search', 'paper')
    id_kinds = ('doi',)
    help_url = 'https://dblp.org/faq/How+to+use+the+dblp+search+API.html'
    test_id = '10.1145/3485983.3494850'

    def _search(self, query, year_from, year_to, limit):
        fetch = min(max(limit * 3, limit), MAX_RESULTS) if (year_from is not None or year_to is not None) else min(limit, MAX_RESULTS)
        params = {'q': query, 'format': 'json', 'h': fetch}
        found = _hits(self.get(API, params=params).json())
        if year_from is not None:
            found = [r for r in found if r['year'] is not None and r['year'] >= year_from]
        if year_to is not None:
            found = [r for r in found if r['year'] is not None and r['year'] <= year_to]
        return found[:limit]

    def _paper(self, kind, value):
        params = {'q': 'doi:' + value, 'format': 'json', 'h': 5}
        matches = [r for r in _hits(self.get(API, params=params).json()) if r['doi'] == value]
        return matches[0] if matches else None
