"""DBLP API client: computer science bibliography search and DOI lookup (no key required)."""
from . import base, http, records

API = 'https://dblp.org/search/publ/api'
MAX_RESULTS = 100


def _authors(info):
    block = (info.get('authors') or {}).get('author')
    if isinstance(block, dict):
        block = [block]
    if not isinstance(block, list):
        return []
    names = []
    for item in block:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict) and item.get('text'):
            names.append(item['text'])
    return names


def _record(hit):
    info = hit.get('info') if isinstance(hit, dict) else None
    if not isinstance(info, dict):
        return None
    title = info.get('title')
    if isinstance(title, str) and title.endswith('.'):
        title = title[:-1]
    doi = records.normalize_doi(info.get('doi'))
    ee = info.get('ee')
    if isinstance(ee, list):
        ee = ee[0] if ee else None
    url = info.get('url') or (ee if isinstance(ee, str) else None)
    venue = info.get('venue')
    if isinstance(venue, list):
        venue = venue[0] if venue else None
    return records.make(
        'dblp', title=title, authors=_authors(info), year=info.get('year'),
        venue=venue, doi=doi, url=url,
    )


def _hits(body):
    hits = ((body.get('result') or {}).get('hits') or {}).get('hit') or []
    if isinstance(hits, dict):
        hits = [hits]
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
