"""PubMed E-utilities client: biomedical search and DOI lookup (optional NCBI API key)."""
import re

from . import base, http, records

ESEARCH = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi'
ESUMMARY = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi'
MAX_RESULTS = 100
_YEAR = re.compile(r'\b(1[89]\d{2}|20\d{2})\b')


def _year(pubdate):
    if not isinstance(pubdate, str):
        return None
    match = _YEAR.search(pubdate)
    return int(match.group(1)) if match else None


def _record(pmid, item):
    if not isinstance(item, dict) or not item.get('title'):
        return None
    doi = None
    pmcid = None
    for aid in item.get('articleids') or []:
        if not isinstance(aid, dict):
            continue
        kind, val = aid.get('idtype'), aid.get('value')
        if kind == 'doi' and not doi:
            doi = records.normalize_doi(val)
        elif kind == 'pmc' and isinstance(val, str) and val.upper().startswith('PMC'):
            pmcid = val.upper()
    authors = [a.get('name') for a in (item.get('authors') or []) if isinstance(a, dict) and a.get('name')]
    pubtypes = [str(p).lower() for p in (item.get('pubtype') or [])]
    retracted = True if any('retracted publication' in p for p in pubtypes) else None
    oa_url = ('https://pmc.ncbi.nlm.nih.gov/articles/%s/' % pmcid) if pmcid else None
    return records.make(
        'pubmed', title=item.get('title'), authors=authors, year=_year(item.get('pubdate')),
        venue=item.get('fulljournalname') or item.get('source'), doi=doi,
        url='https://pubmed.ncbi.nlm.nih.gov/%s/' % pmid, oa_url=oa_url, retracted=retracted,
    )


class Source(base.Source):
    name = 'pubmed'
    title = 'PubMed'
    hosts = http.HOSTS['pubmed']
    credential = 'pubmed'
    credential_kind = 'api_key'
    required = False
    capabilities = ('search', 'paper')
    id_kinds = ('doi',)
    help_url = 'https://www.ncbi.nlm.nih.gov/books/NBK25497/'
    test_id = '10.1038/nature14539'

    def _params(self, extra):
        params = dict(extra)
        key = self.secret()
        if key:
            params['api_key'] = key
        return params

    def _summaries(self, pmids):
        if not pmids:
            return []
        body = self.get(ESUMMARY, params=self._params({'db': 'pubmed', 'retmode': 'json',
                                                       'id': ','.join(pmids)})).json()
        result = body.get('result') or {}
        found = []
        for pmid in pmids:
            rec = _record(pmid, result.get(pmid))
            if rec is not None:
                found.append(rec)
        return found

    def _search(self, query, year_from, year_to, limit):
        params = {'db': 'pubmed', 'retmode': 'json', 'term': query, 'retmax': min(limit, MAX_RESULTS)}
        if year_from is not None or year_to is not None:
            params['datetype'] = 'pdat'
            params['mindate'] = str(year_from or 1800)
            params['maxdate'] = str(year_to or 2999)
        body = self.get(ESEARCH, params=self._params(params)).json()
        pmids = [str(p) for p in ((body.get('esearchresult') or {}).get('idlist') or [])][:limit]
        return self._summaries(pmids)

    def _paper(self, kind, value):
        params = {'db': 'pubmed', 'retmode': 'json', 'term': value + '[AID]', 'retmax': 5}
        body = self.get(ESEARCH, params=self._params(params)).json()
        pmids = [str(p) for p in ((body.get('esearchresult') or {}).get('idlist') or [])][:5]
        matches = [r for r in self._summaries(pmids) if r['doi'] == value]
        return matches[0] if matches else None
