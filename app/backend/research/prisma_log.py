"""Build PRISMA-S systematic-review search logs from a research task's recorded events and corpus. No I/O."""
import json

import scope as scope_module


SCHEMA = 'glossator.prisma-s-log.v1'
NON_ATTEMPT_REASONS = frozenset({'off', 'denied', 'unsupported', 'not_configured'})
REASON_LABELS = {
    'blocked': 'blocked by anti-bot check',
    'bad_response': 'unreadable reply',
    'unavailable': 'temporarily unavailable',
    'rate_limited': 'rate limited',
    'not_configured': 'not set up',
    'not_found': 'not found',
    'denied': 'not allowed by scope',
    'off': 'off in scope',
    'unsupported': 'not supported for this query',
}


def _reason_label(reason):
    key = str(reason or '').strip()
    return REASON_LABELS.get(key, key.replace('_', ' ') or 'unknown')


def _cell(value, limit=180):
    text = ' '.join(str(value or '').split())
    text = text.replace('|', '\\|').replace('<', '').replace('>', '').replace('`', "'").replace('[', '(').replace(']', ')')
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + '…'
    return text or '—'


def _source_title(name):
    return scope_module.RESEARCH_TITLES.get(name, str(name).replace('_', ' '))


def _parse_output(output):
    if not isinstance(output, dict):
        return None, False
    truncated = bool(output.get('truncated'))
    raw = output.get('text')
    if not isinstance(raw, str) or not raw.strip():
        return None, truncated
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None, True
    if not isinstance(parsed, dict):
        return None, truncated
    return parsed, truncated or bool(parsed.get('truncated'))


def build_log(task, task_scope, task_events, corpus_data, *, search_log=(), exported_at=''):
    """Assemble a structured PRISMA-S search record (items 1, 4, 8-9, 13, 15-16)."""
    by_call_meta = {}
    for item in search_log or ():
        if isinstance(item, dict) and isinstance(item.get('call_id'), str):
            by_call_meta[item['call_id']] = item

    timeline = []
    for order, (member, events) in enumerate(task_events or ()):
        for event in events or ():
            if isinstance(event, dict):
                timeline.append((str(event.get('at') or ''), order, event.get('seq') or 0, member, event))
    timeline.sort(key=lambda row: row[:3])

    calls = {}
    searches = []
    citation_chasing = []
    lookups = []
    databases_used = []
    db_stats = {}
    dates = []

    def _stat(name):
        if name not in db_stats:
            db_stats[name] = {'succeeded': 0, 'failed': 0, 'reasons': []}
        return db_stats[name]

    def note_db(name, *, succeeded=True, reason=None):
        if not isinstance(name, str) or not name or name == 'bibtex_import':
            return
        if name not in databases_used:
            databases_used.append(name)
        st = _stat(name)
        if succeeded:
            st['succeeded'] += 1
        else:
            st['failed'] += 1
            if reason and reason not in st['reasons']:
                st['reasons'].append(reason)

    def note_date(ts):
        if isinstance(ts, str) and ts.strip():
            dates.append(ts.strip())

    for _, _, _, member, event in timeline:
        kind, data = event.get('kind'), event.get('data')
        if not isinstance(data, dict):
            continue
        if kind == 'tool_call' and data.get('category') == 'research':
            cid = data.get('call_id')
            if isinstance(cid, str):
                calls[cid] = {
                    'tool': data.get('tool'),
                    'input': data.get('input') if isinstance(data.get('input'), dict) else {},
                    'at': event.get('at') or '',
                    'member': member,
                }
        elif kind == 'tool_result' and data.get('call_id') in calls:
            cid = data['call_id']
            call = calls[cid]
            tool = call['tool']
            meta = by_call_meta.get(cid) or {}
            status = str(data.get('status') or 'unknown')
            parsed, truncated = _parse_output(data.get('output'))
            at = call['at'] or event.get('at') or ''
            if tool == 'research_search':
                note_date(at)
                searched = [s for s in (parsed.get('searched') if parsed else meta.get('searched') or [])
                            if isinstance(s, str)]
                for db in searched:
                    note_db(db)
                skipped = [
                    {'source': str(s.get('source', '')), 'reason': str(s.get('reason', ''))}
                    for s in (parsed.get('skipped') if parsed else meta.get('skipped') or [])
                    if isinstance(s, dict) and s.get('source')
                ]
                for item in skipped:
                    if item['reason'] not in NON_ATTEMPT_REASONS:
                        note_db(item['source'], succeeded=False, reason=item['reason'])
                returned = (
                    meta['raw_returned'] if isinstance(meta.get('raw_returned'), int)
                    else (len(parsed.get('papers') or []) if parsed else 0)
                )
                merged_returned = (
                    meta['returned'] if isinstance(meta.get('returned'), int)
                    else (len(parsed.get('papers') or []) if parsed else 0)
                )
                req_sources = meta.get('requested_sources')
                if not isinstance(req_sources, list):
                    src_str = call['input'].get('source')
                    req_sources = [s.strip() for s in src_str.split(',') if s.strip()] if isinstance(src_str, str) else None
                searches.append({
                    'index': len(searches) + 1,
                    'at': at,
                    'member': call['member'],
                    'query': str(call['input'].get('query') or meta.get('query') or ''),
                    'requested_sources': req_sources,
                    'searched': searched,
                    'skipped': skipped,
                    'year_from': meta.get('year_from'),
                    'year_to': meta.get('year_to'),
                    'limit': meta.get('limit'),
                    'raw_returned': returned,
                    'returned': merged_returned,
                    'status': status,
                    'truncated': truncated,
                })
            elif tool == 'research_citations':
                note_date(at)
                src = parsed.get('source') if parsed else meta.get('source')
                if isinstance(src, str) and src:
                    note_db(src)
                returned = len(parsed.get('papers') or []) if parsed else (meta.get('returned') or 0)
                citation_chasing.append({
                    'index': len(citation_chasing) + 1,
                    'at': at,
                    'member': call['member'],
                    'id': str(call['input'].get('id') or meta.get('id') or ''),
                    'direction': meta.get('direction') or 'citations',
                    'source': src if isinstance(src, str) else None,
                    'limit': meta.get('limit'),
                    'returned': returned,
                    'status': status,
                    'truncated': truncated,
                })
            elif tool == 'research_paper':
                note_date(at)
                srcs = [s for s in (parsed.get('sources') if parsed else []) if isinstance(s, str)]
                for db in srcs:
                    note_db(db)
                lookup_skipped = [
                    {'source': str(s.get('source', '')), 'reason': str(s.get('reason', ''))}
                    for s in (parsed.get('skipped') if parsed else [])
                    if isinstance(s, dict) and s.get('source')
                ]
                for item in lookup_skipped:
                    if item['reason'] not in NON_ATTEMPT_REASONS:
                        note_db(item['source'], succeeded=False, reason=item['reason'])
                has_paper = bool(parsed and parsed.get('paper'))
                lookups.append({
                    'index': len(lookups) + 1,
                    'at': at,
                    'member': call['member'],
                    'id': str(call['input'].get('id') or ''),
                    'sources': srcs,
                    'returned': 1 if has_paper else 0,
                    'status': status,
                })

    papers = corpus_data.get('papers') if isinstance(corpus_data, dict) else []
    unverified = corpus_data.get('unverified') if isinstance(corpus_data, dict) else []
    import_groups = {}
    imported_unique = 0
    searched_unique = 0
    verified = 0
    retracted = 0
    included = 0
    excluded = 0
    unscreened = 0
    fulltext_attached = 0
    exclusion_reasons = {}
    for entry in papers:
        if not isinstance(entry, dict):
            continue
        check = entry.get('check') or {}
        if check.get('status') == 'verified':
            verified += 1
        elif check.get('status') == 'retracted' or (entry.get('paper') or {}).get('retracted') is True:
            retracted += 1
        if isinstance(entry.get('local_pdf'), dict):
            fulltext_attached += 1
        scr = entry.get('screening') if isinstance(entry.get('screening'), dict) else {}
        dec = scr.get('decision')
        if dec == 'include':
            included += 1
        elif dec == 'exclude':
            excluded += 1
            reason = str(scr.get('reason') or '').strip() or 'Unspecified reason'
            exclusion_reasons[reason] = exclusion_reasons.get(reason, 0) + 1
        else:
            unscreened += 1
        found_list = entry.get('found') or []
        has_import = False
        has_search = False
        for f in found_list:
            if not isinstance(f, dict):
                continue
            if f.get('tool') == 'bibtex_import':
                has_import = True
                key = (str(f.get('query') or 'reading-list.bib'), str(f.get('at') or ''))
                import_groups[key] = import_groups.get(key, 0) + 1
            else:
                has_search = True
        if has_import:
            imported_unique += 1
        if has_search:
            searched_unique += 1

    imports = [
        {'filename': name, 'at': at, 'records': count}
        for (name, at), count in sorted(import_groups.items(), key=lambda kv: (kv[0][1], kv[0][0]))
    ]

    scope_sources = {}
    if isinstance(task_scope, dict):
        raw_sources = ((task_scope.get('research') or {}).get('sources') or {})
        if isinstance(raw_sources, dict):
            scope_sources = {str(k): str(v) for k, v in raw_sources.items() if k != 'fulltext'}

    databases = []
    seen_db = set()
    for db in list(databases_used) + [k for k in scope_sources if k not in databases_used]:
        if db in seen_db:
            continue
        seen_db.add(db)
        st = db_stats.get(db) or {'succeeded': 0, 'failed': 0, 'reasons': []}
        attempted = (st['succeeded'] + st['failed']) > 0
        if st['succeeded'] > 0 and st['failed'] == 0:
            db_status = 'succeeded'
        elif st['succeeded'] > 0 and st['failed'] > 0:
            db_status = 'partial'
        elif st['failed'] > 0:
            db_status = 'failed'
        else:
            db_status = 'not_queried'
        databases.append({
            'source': db,
            'title': _source_title(db),
            'queried': attempted,
            'status': db_status,
            'succeeded_calls': st['succeeded'],
            'failed_calls': st['failed'],
            'failure_reasons': list(st['reasons']),
            'scope_policy': scope_sources.get(db, 'unknown'),
        })

    raw_search_records = sum(s['raw_returned'] for s in searches)
    citation_records = sum(c['returned'] for c in citation_chasing)
    lookup_records = sum(l['returned'] for l in lookups)
    records_from_databases = raw_search_records + citation_records + lookup_records
    any_truncated = any(s['truncated'] for s in searches) or any(c['truncated'] for c in citation_chasing)
    duplicates_removed = max(0, records_from_databases - searched_unique)

    dates_sorted = sorted(dates)
    return {
        'schema': SCHEMA,
        'exported_at': exported_at,
        'task': {
            'id': task.get('id') if isinstance(task, dict) else '',
            'title': task.get('title') if isinstance(task, dict) else '',
        },
        'date_range': {
            'earliest': dates_sorted[0] if dates_sorted else None,
            'latest': dates_sorted[-1] if dates_sorted else None,
        },
        'databases': databases,
        'searches': searches,
        'citation_chasing': citation_chasing,
        'lookups': lookups,
        'imports': imports,
        'deduplication': {
            'total_search_calls': len(searches),
            'total_citation_chasing_calls': len(citation_chasing),
            'total_lookup_calls': len(lookups),
            'records_returned_before_dedup': records_from_databases,
            'imported_records': imported_unique,
            'unique_papers_in_corpus': len(papers),
            'duplicates_removed_estimate': duplicates_removed,
            'verified_papers': verified,
            'retracted_papers': retracted,
            'unverified_references': len(unverified),
            'any_truncated': any_truncated,
            'corpus_full': bool(corpus_data.get('full')) if isinstance(corpus_data, dict) else False,
            'incomplete_results': int(corpus_data.get('incomplete') or 0) if isinstance(corpus_data, dict) else 0,
        },
        'screening': {
            'records_screened': included + excluded,
            'unscreened': unscreened,
            'included': included,
            'excluded': excluded,
            'fulltext_attached': fulltext_attached,
            'exclusion_reasons': [
                {'reason': r, 'count': c}
                for r, c in sorted(exclusion_reasons.items(), key=lambda kv: (-kv[1], kv[0].lower()))
            ],
        },
    }


def _limits_text(item):
    parts = []
    yf, yt = item.get('year_from'), item.get('year_to')
    if yf is not None or yt is not None:
        parts.append('years %s–%s' % (yf if yf is not None else 'any', yt if yt is not None else 'any'))
    if item.get('limit') is not None:
        parts.append('limit %d' % item['limit'])
    if item.get('requested_sources'):
        parts.append('sources: ' + ', '.join(_source_title(s) for s in item['requested_sources']))
    return '; '.join(parts) if parts else 'Default'


def to_markdown(log):
    """Render a PRISMA-S search log as a readable Markdown supplement."""
    task = log['task']
    dr = log['date_range']
    dedup = log['deduplication']
    lines = [
        '# PRISMA-S Search Log',
        '',
        '- **Task:** %s (`%s`)' % (_cell(task['title'] or 'Untitled research task', 200), _cell(task['id'], 64)),
        '- **Exported:** %s' % (log['exported_at'] or 'Not recorded'),
        '- **Search date range (PRISMA-S item 13):** %s' % (
            '%s to %s' % (dr['earliest'], dr['latest']) if dr['earliest'] else 'No database searches recorded'
        ),
        '',
        '## 1. Databases and scope policy (PRISMA-S items 1 & 9)',
        '',
        '| Database | Queried | Task scope policy |',
        '| --- | --- | --- |',
    ]
    if log['databases']:
        for db in log['databases']:
            st = db.get('status') or ('succeeded' if db.get('queried') else 'not_queried')
            reasons = ', '.join(_reason_label(r) for r in (db.get('failure_reasons') or []))
            if st == 'succeeded':
                queried_text = 'Yes'
            elif st == 'partial':
                queried_text = 'Yes (%d succeeded, %d failed: %s)' % (
                    db.get('succeeded_calls', 0), db.get('failed_calls', 0), reasons or 'error'
                )
            elif st == 'failed':
                queried_text = 'Attempted (%d failed: %s)' % (
                    db.get('failed_calls', 0), reasons or 'error'
                )
            elif db.get('scope_policy') == 'off':
                queried_text = 'No (off in scope)'
            else:
                queried_text = 'No'
            lines.append('| %s | %s | %s |' % (
                _cell(db['title'], 80),
                _cell(queried_text, 120),
                _cell(db['scope_policy'], 40),
            ))
    else:
        lines.append('| None recorded | — | — |')

    lines += [
        '',
        '## 2. Full search strategies (PRISMA-S items 8, 9 & 13)',
        '',
    ]
    if log['searches']:
        lines += [
            '| # | Date (UTC) | Agent | Query | Databases searched | Skipped | Limits | Records |',
            '| --- | --- | --- | --- | --- | --- | --- | --- |',
        ]
        for s in log['searches']:
            searched = ', '.join(_source_title(x) for x in s['searched']) or 'None'
            skipped = ', '.join('%s (%s)' % (_source_title(x['source']), x['reason']) for x in s['skipped']) or 'None'
            rec_label = '%d merged / %d raw' % (s['returned'], s['raw_returned']) if s['raw_returned'] != s['returned'] else str(s['returned'])
            if s['truncated']:
                rec_label += ' (truncated)'
            lines.append('| %d | %s | %s | %s | %s | %s | %s | %s |' % (
                s['index'],
                _cell(s['at'], 40),
                _cell(s['member'], 60),
                _cell(s['query'], 240),
                _cell(searched, 160),
                _cell(skipped, 160),
                _cell(_limits_text(s), 120),
                _cell(rec_label, 60),
            ))
    else:
        lines.append('No database search queries were recorded for this task.')

    lines += [
        '',
        '## 3. Citation chasing and other sources (PRISMA-S item 4)',
        '',
    ]
    if log['citation_chasing']:
        lines += [
            '### Citation chasing (`research_citations`)',
            '',
            '| # | Date (UTC) | Agent | Seed paper ID | Direction | Source | Records |',
            '| --- | --- | --- | --- | --- | --- | --- |',
        ]
        for c in log['citation_chasing']:
            lines.append('| %d | %s | %s | %s | %s | %s | %d |' % (
                c['index'],
                _cell(c['at'], 40),
                _cell(c['member'], 60),
                _cell(c['id'], 120),
                _cell(c['direction'], 40),
                _cell(_source_title(c['source']) if c['source'] else 'None', 80),
                c['returned'],
            ))
        lines.append('')
    if log['imports']:
        lines += [
            '### Imported reading lists (BibTeX / Zotero)',
            '',
            '| File | Imported (UTC) | Papers in Corpus |',
            '| --- | --- | --- |',
        ]
        for imp in log['imports']:
            lines.append('| %s | %s | %d |' % (
                _cell(imp['filename'], 120),
                _cell(imp['at'], 40),
                imp['records'],
            ))
        lines.append('')
    if not log['citation_chasing'] and not log['imports']:
        lines.append('No citation chasing or reading-list imports were recorded.')
        lines.append('')

    lines += [
        '## 4. Identification and deduplication summary (PRISMA-S items 15 & 16)',
        '',
        '| Metric | Count |',
        '| --- | --- |',
        '| Database search calls | %d |' % dedup['total_search_calls'],
        '| Citation-chasing calls | %d |' % dedup['total_citation_chasing_calls'],
        '| Direct paper lookup calls | %d |' % dedup['total_lookup_calls'],
        '| Records returned by database tools (pre-deduplication) | %d |' % dedup['records_returned_before_dedup'],
        '| Papers with BibTeX / Zotero import provenance | %d |' % dedup['imported_records'],
        '| Unique papers in Corpus (post-deduplication) | %d |' % dedup['unique_papers_in_corpus'],
        '| Estimated duplicates removed across database tools | %d |' % dedup['duplicates_removed_estimate'],
        '| Citation-checker verified papers | %d |' % dedup['verified_papers'],
        '| Flagged retracted papers | %d |' % dedup['retracted_papers'],
        '| Unverified cited references | %d |' % dedup['unverified_references'],
        '',
    ]
    if dedup['any_truncated'] or dedup['corpus_full'] or dedup['incomplete_results']:
        lines.append('> **Coverage note:** Some tool results were truncated or the Corpus reached its storage cap; review counts carefully before reporting exact totals.')
        lines.append('')
    scr = log.get('screening') or {}
    lines += [
        '## 5. PRISMA 2020 screening and inclusion flow',
        '',
        '| Stage | Count |',
        '| --- | --- |',
        '| Records identified (databases + imports) | %d |' % (dedup['records_returned_before_dedup'] + dedup['imported_records']),
        '| Unique records after deduplication | %d |' % dedup['unique_papers_in_corpus'],
        '| Records screened (Include / Exclude decision recorded) | %d |' % scr.get('records_screened', 0),
        '| Records awaiting screening | %d |' % scr.get('unscreened', dedup['unique_papers_in_corpus']),
        '| Records excluded | %d |' % scr.get('excluded', 0),
        '| Reports with full-text PDF attached | %d |' % scr.get('fulltext_attached', 0),
        '| Studies included in synthesis | %d |' % scr.get('included', 0),
        '',
    ]
    reasons = scr.get('exclusion_reasons') or []
    if reasons:
        lines += [
            '### Exclusion reasons',
            '',
            '| Reason | Count |',
            '| --- | --- |',
        ]
        for row in reasons:
            lines.append('| %s | %d |' % (_cell(row['reason'], 200), row['count']))
        lines.append('')
    lines.append('Deduplication merges records sharing a normalized DOI, arXiv ID, or high-similarity normalized title and matching publication year (`app/backend/research/records.py`).')
    return '\n'.join(lines) + '\n'
