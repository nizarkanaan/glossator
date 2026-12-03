# Additional scholarly sources (DBLP, PubMed, Europe PMC, IEEE Xplore)

Glossator adds four scholarly sources through the existing `app/backend/research/` module contract, fixed-host HTTPS client (`research/http.py`), macOS Keychain bridge (`research/credentials.py` + `app/macos/main.swift`), and task scope controls:

| Source | Host | Keychain credential | Capabilities |
| --- | --- | --- | --- |
| **DBLP** (`dblp`) | `dblp.org` | None | `search`, `paper` (DOI) |
| **PubMed** (`pubmed`) | `eutils.ncbi.nlm.nih.gov` | Optional NCBI API key (`pubmed`) | `search`, `paper` (DOI), retraction flag |
| **Europe PMC** (`europe_pmc`) | `www.ebi.ac.uk` | None | `search`, `paper` (DOI), `fulltext` (open-access PDF/HTML), retraction flag |
| **IEEE Xplore** (`ieee_xplore`) | `ieeexploreapi.ieee.org` | Required IEEE API key (`ieee_xplore`) | `search`, `paper` (DOI) |

- Every source appears automatically in **Settings → Research sources** and **Edit scope** (`Allow`, `Ask`, `Off`).
- **Europe PMC** joins `FULLTEXT_ORDER['doi']` after Unpaywall and before OpenAlex so open-access biomedical and preprint full text is found even without an Unpaywall email.
- All API keys live exclusively in the macOS Keychain (`app.glossator.research`) and never appear in records, logs, events, state, or cache files.
