"""Europe PMC REST API client: biomedical & preprint search, DOI lookup and open-access links."""
from . import base, http, records

API = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
MAX_RESULTS = 100


def _authors(item):
    block = (item.get('authorList') or {}).get('author') or []
    names = [a.get('fullName') for a in block if isinstance(a, dict) and a.get('fullName')]
    if names:
        return names
    raw = item.get('authorString')
    if isinstance(raw, str) and raw.strip():
        return [part.strip().rstrip('.') for part in raw.split(',') if part.strip()]
    return []


def _oa_url(item):
    urls = (item.get('fullTextUrlList') or {}).get('fullTextUrl') or []
    preferred = None
    fallback = None
    for entry in urls:
        if not isinstance(entry, dict):
            continue
        url = entry.get('url')
        if not isinstance(url, str) or not url.startswith('https://'):
            continue
        if entry.get('availabilityCode') == 'OA':
            if (entry.get('documentStyle') or '').lower() == 'pdf':
                return url
            if preferred is None:
                preferred = url
        elif item.get('isOpenAccess') == 'Y' and fallback is None:
            fallback = url
    return preferred or fallback


def _record(item):
    if not isinstance(item, dict) or not item.get('title'):
        return None
    doi = records.normalize_doi(item.get('doi'))
    journal = ((item.get('journalInfo') or {}).get('journal') or {}).get('title') or item.get('journalTitle')
    pmcid = item.get('pmcid')
    pmid = item.get('pmid')
    if pmcid:
        url = 'https://europepmc.org/article/PMC/' + str(pmcid)
    elif pmid:
        url = 'https://europepmc.org/article/MED/' + str(pmid)
    elif doi:
        url = 'https://doi.org/' + doi
    else:
        url = None
    pubtypes = [str(p).lower() for p in ((item.get('pubTypeList') or {}).get('pubType') or [])]
    retracted = True if any('retracted publication' in p for p in pubtypes) else None
    return records.make(
        'europe_pmc', title=item.get('title'), authors=_authors(item), year=item.get('pubYear'),
        venue=journal, doi=doi, abstract=item.get('abstractText'),
        citation_count=item.get('citedByCount'), url=url, oa_url=_oa_url(item), retracted=retracted,
    )


class Source(base.Source):
    name = 'europe_pmc'
    title = 'Europe PMC'
    hosts = http.HOSTS['europe_pmc']
    credential = None
    credential_kind = None
    required = False
    capabilities = ('search', 'paper', 'fulltext')
    id_kinds = ('doi',)
    help_url = 'https://europepmc.org/RestfulWebService'
    test_id = '10.1038/nature14539'

    def _search(self, query, year_from, year_to, limit):
        q = query
        if year_from is not None or year_to is not None:
            q = '(%s) AND (FIRST_PDATE:[%d-01-01 TO %d-12-31])' % (q, year_from or 1800, year_to or 2999)
        params = {'query': q, 'format': 'json', 'resultType': 'core', 'pageSize': min(limit, MAX_RESULTS)}
        results = ((self.get(API, params=params).json().get('resultList') or {}).get('result') or [])
        return [r for r in (_record(item) for item in results) if r is not None][:limit]

    def _paper(self, kind, value):
        params = {'query': 'DOI:"%s"' % value, 'format': 'json', 'resultType': 'core', 'pageSize': 5}
        results = ((self.get(API, params=params).json().get('resultList') or {}).get('result') or [])
        matches = [r for r in (_record(item) for item in results) if r is not None and r['doi'] == value]
        return matches[0] if matches else None

    def _fulltext(self, kind, value):
        paper = self.paper((kind, value))
        if paper is None or not paper.get('oa_url'):
            return None
        return {'oa_url': paper['oa_url'], 'license': None, 'version': 'publishedVersion', 'host_type': 'repository'}
