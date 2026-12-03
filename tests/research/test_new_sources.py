"""DBLP, PubMed, Europe PMC, and IEEE Xplore source clients and dispatch integration."""
from pathlib import Path
import tempfile
import types
import unittest
import urllib.parse

import research
from research import cache, dblp, europe_pmc, http, ieee_xplore, pubmed

from . import fakes


DBLP_SEARCH = {
    'result': {
        'hits': {
            'hit': [
                {'info': {
                    'title': 'OnSlicing: Online End-to-End Network Slicing with Reinforcement Learning.',
                    'authors': {'author': [{'text': 'Qiang Liu'}, {'text': 'Nakjung Choi'}]},
                    'year': '2021',
                    'venue': 'CoNEXT',
                    'doi': '10.1145/3485983.3494850',
                    'ee': 'https://doi.org/10.1145/3485983.3494850',
                    'url': 'https://dblp.org/rec/conf/conext/LiuCH21',
                }},
                {'info': {
                    'title': 'Older Slicing Paper.',
                    'authors': {'author': {'text': 'Single Author'}},
                    'year': '2018',
                    'venue': 'INFOCOM',
                    'doi': '10.1109/INFOCOM.2018.00001',
                }},
            ]
        }
    }
}

PUBMED_SEARCH = {'esearchresult': {'idlist': ['26017442', '9500320']}}
PUBMED_SUMMARY = {
    'result': {
        'uids': ['26017442', '9500320'],
        '26017442': {
            'uid': '26017442',
            'title': 'Deep learning.',
            'authors': [{'name': 'LeCun Y'}, {'name': 'Bengio Y'}, {'name': 'Hinton G'}],
            'pubdate': '2015 May 28',
            'fulljournalname': 'Nature',
            'pubtype': ['Journal Article', 'Review'],
            'articleids': [
                {'idtype': 'doi', 'value': '10.1038/nature14539'},
                {'idtype': 'pmc', 'value': 'PMC1234567'},
            ],
        },
        '9500320': {
            'uid': '9500320',
            'title': 'Retracted study.',
            'authors': [{'name': 'Author A'}],
            'pubdate': '1998 Feb 28',
            'source': 'Lancet',
            'pubtype': ['Journal Article', 'Retracted Publication'],
            'articleids': [{'idtype': 'doi', 'value': '10.1016/S0140-6736(97)11096-0'}],
        },
    }
}

EPMC_SEARCH = {
    'resultList': {
        'result': [
            {
                'title': 'Deep learning',
                'authorList': {'author': [{'fullName': 'Yann LeCun'}, {'fullName': 'Yoshua Bengio'}]},
                'pubYear': '2015',
                'journalInfo': {'journal': {'title': 'Nature'}},
                'doi': '10.1038/nature14539',
                'abstractText': 'Deep learning allows computational models to learn representations.',
                'citedByCount': 50000,
                'isOpenAccess': 'Y',
                'pmcid': 'PMC1234567',
                'pubTypeList': {'pubType': ['Review', 'Journal Article']},
                'fullTextUrlList': {'fullTextUrl': [
                    {'availabilityCode': 'OA', 'documentStyle': 'html', 'url': 'https://europepmc.org/articles/PMC1234567'},
                    {'availabilityCode': 'OA', 'documentStyle': 'pdf', 'url': 'https://europepmc.org/articles/PMC1234567?pdf=render'},
                ]},
            }
        ]
    }
}

IEEE_SEARCH = {
    'articles': [
        {
            'title': 'Federated Deep Reinforcement Learning for Resource Allocation in O-RAN Slicing',
            'authors': {'authors': [{'full_name': 'Han Zhang'}, {'full_name': 'Hao Zhou'}]},
            'publication_year': 2022,
            'publication_title': 'IEEE GLOBECOM',
            'doi': '10.1109/GLOBECOM48099.2022.10001658',
            'abstract': 'Federated DRL reduces URLLC delay by 33%.',
            'citing_paper_count': 42,
            'html_url': 'https://ieeexplore.ieee.org/document/10001658/',
            'pdf_url': 'https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=10001658',
            'access_type': 'OPEN_ACCESS',
        }
    ]
}


class NewSourcesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.transport = fakes.FakeTransport()
        self.clock = fakes.FakeClock()
        self.web = http.Http(transport=self.transport, clock=self.clock, sleep=self.clock.sleep)
        self.store = cache.Cache(Path(self.tmp.name) / 'cache')

    def _source(self, module, secrets=None):
        creds = fakes.FakeCredentials(secrets or {})
        return module.Source(http=self.web, credentials=creds, cache=self.store, clock=self.clock)

    def test_dblp_search_year_filter_and_doi_lookup(self):
        self.transport.add('dblp.org', '/search/publ/api', fakes.reply(body=DBLP_SEARCH))
        src = self._source(dblp)
        papers = src.search('OnSlicing', year_from=2020, year_to=2022, limit=5)
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]['title'], 'OnSlicing: Online End-to-End Network Slicing with Reinforcement Learning')
        self.assertEqual(papers[0]['authors'], ['Qiang Liu', 'Nakjung Choi'])
        self.assertEqual(papers[0]['doi'], '10.1145/3485983.3494850')
        self.assertEqual(papers[0]['year'], 2021)

        found = src.paper('10.1145/3485983.3494850')
        self.assertIsNotNone(found)
        self.assertEqual(found['venue'], 'CoNEXT')
        self.assertIsNone(src.paper('10.9999/missing'))

    def test_pubmed_search_optional_key_retraction_and_doi_lookup(self):
        self.transport.add('eutils.ncbi.nlm.nih.gov', '/entrez/eutils/esearch.fcgi', fakes.reply(body=PUBMED_SEARCH))
        self.transport.add('eutils.ncbi.nlm.nih.gov', '/entrez/eutils/esummary.fcgi', fakes.reply(body=PUBMED_SUMMARY))
        # Works without an API key
        no_key = self._source(pubmed)
        papers = no_key.search('deep learning', year_from=2015, limit=5)
        self.assertEqual(len(papers), 2)
        self.assertEqual(papers[0]['doi'], '10.1038/nature14539')
        self.assertEqual(papers[0]['oa_url'], 'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/')
        self.assertTrue(papers[1]['retracted'])

        # Passes api_key when configured, without leaking it into records
        key = 'ncbi-test-secret-key-99'
        with_key = self._source(pubmed, {'pubmed': key})
        found = with_key.paper('10.1038/nature14539')
        self.assertEqual(found['title'], 'Deep learning.')
        self.assertNotIn(key, str(found))
        sent_query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.transport.urls()[-1]).query))
        self.assertEqual(sent_query.get('api_key'), key)

    def test_europe_pmc_search_paper_and_fulltext_pdf_preference(self):
        self.transport.add('www.ebi.ac.uk', '/europepmc/webservices/rest/search', fakes.reply(body=EPMC_SEARCH))
        src = self._source(europe_pmc)
        papers = src.search('deep learning', year_from=2014, year_to=2016, limit=5)
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]['doi'], '10.1038/nature14539')
        self.assertEqual(papers[0]['oa_url'], 'https://europepmc.org/articles/PMC1234567?pdf=render')
        self.assertEqual(papers[0]['citation_count'], 50000)

        ft = src.fulltext('10.1038/nature14539')
        self.assertEqual(ft['oa_url'], 'https://europepmc.org/articles/PMC1234567?pdf=render')
        self.assertEqual(ft['version'], 'publishedVersion')

    def test_ieee_xplore_requires_key_and_parses_articles(self):
        self.transport.add('ieeexploreapi.ieee.org', '/api/v1/search/articles', fakes.reply(body=IEEE_SEARCH))
        unconfigured = self._source(ieee_xplore)
        with self.assertRaises(http.NotConfigured):
            unconfigured.search('O-RAN slicing')

        key = 'ieee-secret-api-key-42'
        src = self._source(ieee_xplore, {'ieee_xplore': key})
        papers = src.search('O-RAN slicing', year_from=2021, year_to=2023, limit=5)
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]['doi'], '10.1109/globecom48099.2022.10001658')
        self.assertEqual(papers[0]['venue'], 'IEEE GLOBECOM')
        self.assertEqual(papers[0]['oa_url'], 'https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=10001658')
        self.assertNotIn(key, str(papers))
        found = src.paper('10.1109/GLOBECOM48099.2022.10001658')
        self.assertIsNotNone(found)
        self.assertEqual(found['citation_count'], 42)

    def test_dispatch_integrates_all_four_new_sources_and_europe_pmc_fulltext(self):
        self.transport.add('dblp.org', '/search/publ/api', fakes.reply(body=DBLP_SEARCH))
        self.transport.add('eutils.ncbi.nlm.nih.gov', '/entrez/eutils/esearch.fcgi', fakes.reply(body=PUBMED_SEARCH))
        self.transport.add('eutils.ncbi.nlm.nih.gov', '/entrez/eutils/esummary.fcgi', fakes.reply(body=PUBMED_SUMMARY))
        self.transport.add('www.ebi.ac.uk', '/europepmc/webservices/rest/search', fakes.reply(body=EPMC_SEARCH))
        self.transport.add('ieeexploreapi.ieee.org', '/api/v1/search/articles', fakes.reply(body=IEEE_SEARCH))

        app = types.SimpleNamespace(
            storage=Path(self.tmp.name),
            http=self.web,
            research_credentials=fakes.FakeCredentials({'ieee_xplore': 'ieee-secret-key-99'}),
        )
        scope = {'research': {'sources': {s: 'allow' for s in ('dblp', 'pubmed', 'europe_pmc', 'ieee_xplore')}}}
        ctx = types.SimpleNamespace(scope=scope, authorize=lambda req: {'decision': 'allow'})

        res = research.dispatch(app, ctx, 'research_search', {
            'query': 'slicing', 'sources': ['dblp', 'pubmed', 'europe_pmc', 'ieee_xplore'], 'limit': 10,
        })
        self.assertEqual(res['searched'], ['dblp', 'pubmed', 'europe_pmc', 'ieee_xplore'])
        self.assertEqual(res['skipped'], [])
        dois = {p['doi'] for p in res['papers']}
        self.assertIn('10.1145/3485983.3494850', dois)
        self.assertIn('10.1038/nature14539', dois)
        self.assertIn('10.1109/globecom48099.2022.10001658', dois)

        # Europe PMC answers research_fulltext for a DOI when Unpaywall is off.
        ft = research.dispatch(app, ctx, 'research_fulltext', {'id': '10.1038/nature14539'})
        self.assertEqual(ft['source'], 'europe_pmc')
        self.assertEqual(ft['oa_url'], 'https://europepmc.org/articles/PMC1234567?pdf=render')
