"""IEEE Xplore Metadata API client: engineering & CS search and DOI lookup (API key required)."""
from . import base, http, records

API = 'https://ieeexploreapi.ieee.org/api/v1/search/articles'
MAX_RESULTS = 100


def _record(article):
    if not isinstance(article, dict) or not article.get('title'):
        return None
    authors_block = (article.get('authors') or {}).get('authors') or []
    authors = [a.get('full_name') for a in authors_block if isinstance(a, dict) and a.get('full_name')]
    doi = records.normalize_doi(article.get('doi'))
    oa_url = article.get('pdf_url') if article.get('access_type') == 'OPEN_ACCESS' else None
    return records.make(
        'ieee_xplore', title=article.get('title'), authors=authors,
        year=article.get('publication_year'), venue=article.get('publication_title'),
        doi=doi, abstract=article.get('abstract'), citation_count=article.get('citing_paper_count'),
        url=article.get('html_url'), oa_url=oa_url,
    )


class Source(base.Source):
    name = 'ieee_xplore'
    title = 'IEEE Xplore'
    hosts = http.HOSTS['ieee_xplore']
    credential = 'ieee_xplore'
    credential_kind = 'api_key'
    required = True
    capabilities = ('search', 'paper')
    id_kinds = ('doi',)
    help_url = 'https://developer.ieee.org/'
    test_id = '10.1109/GLOBECOM48099.2022.10001658'

    def _search(self, query, year_from, year_to, limit):
        params = {'apikey': self.secret(), 'querytext': query, 'max_records': min(limit, MAX_RESULTS)}
        if year_from is not None:
            params['start_year'] = year_from
        if year_to is not None:
            params['end_year'] = year_to
        articles = self.get(API, params=params).json().get('articles') or []
        return [r for r in (_record(a) for a in articles) if r is not None][:limit]

    def _paper(self, kind, value):
        params = {'apikey': self.secret(), 'doi': value, 'max_records': 5}
        articles = self.get(API, params=params).json().get('articles') or []
        matches = [r for r in (_record(a) for a in articles) if r is not None and r['doi'] == value]
        return matches[0] if matches else None
