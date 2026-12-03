"""Trace paragraph wording to recorded passages and observations. No external lookup or model."""
import re
import unicodedata

from research.claims import ABBREVIATIONS


REF_GROUP = re.compile(r'\[([^\[\]\n]+)\]')
MD_CITE = re.compile(r'\(?\s*\[([^\[\]\n]+)\]\((https?://[^\s()]+)\)\s*\)?')
LATEX_CITE = re.compile(r'\\cite(?:p|t|alp|author|year)?\*?(?:\[[^\]\n]*\])*\{([^{}\n]+)\}')
DOI_URL = re.compile(r'https?://(?:dx\.)?doi\.org/(.+)', re.I)
ARXIV_URL = re.compile(r'https?://arxiv\.org/(?:abs|pdf)/([^\s?#]+?)(?:\.pdf)?$', re.I)
EXHIBIT_MENTION = re.compile(r'\b(figure|fig\.?|table|tbl\.?)\s+(\d+)\b', re.I)
EXHIBIT_LEAD = re.compile(r'^(?:figure|fig\.?|table|tbl\.?)\s+(\d+)\s+(?:shows|compares|reports|summarizes|presents|illustrates|depicts)\s+', re.I)
RATIO = re.compile(r'(?<![\w.])(\d+)\s*(?:/|(?:out\s+)?of)\s*(\d+)(?![\w.])')
TOKENS = re.compile(r'(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?|[^\W\d_]+|[%/<>=+−-]|[^\s\w.,!?"“”‘’():;]', re.I)
QUANTITY_UNIT = re.compile(r'(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?\s*(%|[^\W\d_]+(?:[/·][^\W\d_]+)*)')
SKIP = {'a', 'an', 'the'}
COMMON = {'of', 'on', 'in', 'was', 'were', 'and', 'with', 'from', 'by', 'to', 'at',
          'is', 'are', 'report', 'met', 'criterion', 'both', 'for', 'than', 'as'}
FORMS = {'achieved': 'report', 'achieves': 'report', 'reports': 'report', 'reported': 'report',
         'satisfied': 'met', 'composite': 'joint', 'criteria': 'criterion'}
UNOBSERVED = re.compile(r'\b(?:no|neither) ([\w -]+?) (?:was|were) (?:evaluated|tested|used|included|measured)\b', re.I)
NON_RESULT = re.compile(r'\b(?:reference|target|predict\w*|would|will|planned|hypothes\w*|expected|goal)\b', re.I)
EVALUATED_GROUP = re.compile(r'^\s*only ([\w ‐‑-]+?) (?:was|were) (?:evaluated|tested)(?=[.!? ]|$)', re.I)
COUNT_PREFIX = re.compile(r'^(?:\d+|two|three|four|five|six|seven|eight|nine|ten) ')
NEGATED = re.compile(r'\b(?:no|neither|not|never|without|except|excluding)\b', re.I)


def _form(text, singularize=True):
    """A small set of surface variations; retain word order, polarity and numerical operators."""
    text = unicodedata.normalize('NFKC', str(text)).casefold().replace('−', '-')
    text = RATIO.sub(r'\1/\2', text)
    text = re.sub(r'(?<=[^\W\d_])[-‐‑](?=[^\W\d_])', ' ', text)
    text = re.sub(r'\b(?:(?:as )?compared (?:to|with)|against|versus|vs\.?)\b', 'versus', text)
    tokens = []
    for word in TOKENS.findall(text):
        if word in SKIP:
            continue
        if word in FORMS:
            word = FORMS[word]
        elif singularize and word.endswith('ies') and len(word) > 4:
            word = word[:-3] + 'y'
        elif singularize and len(word) > 4 and word.endswith('s') and not word.endswith(('ss', 'us')):
            word = word[:-1]
        tokens.append(word)
    words = ' '.join(tokens)
    # A named baseline can be called a solution or comparator in the source wording.
    return re.sub(r'(\bversus (?:\w+ ){0,4})(?:solution|comparator)\b', r'\1baseline', words)


def _words(form):
    return {w for w in form.split() if w.isalpha() and w not in COMMON}


def _has_phrase(form, phrase):
    return bool(phrase) and (' ' + phrase + ' ') in (' ' + form + ' ')


def _units(text):
    # Fold ordinary prose for retrieval, but preserve the spelling of symbols attached to numbers.
    # Both scientific prefixes (mW / MW) and compound units (mW/s) can be case-sensitive.
    return QUANTITY_UNIT.findall(unicodedata.normalize('NFKC', text))


def _sentences(text):
    start = 0
    for separator in re.finditer(r'(?<=[.!?])\s+', text):
        segment = text[start:separator.start()]
        if segment.endswith(ABBREVIATIONS) or re.match(r'\[(?:(?:R\d+\.)?[EMFT]\d+|\d+)\]', text[separator.end():], re.I):
            continue
        yield segment
        start = separator.end()
    if text[start:].strip():
        yield text[start:]


def _run_context(run, review):
    summary = run.get('summary') or ''
    # A trailing "(reference: …)" is a comparison, never an observation. Keep a literal
    # slice of the original clause for display. Other qualifiers must survive matching.
    clauses = re.split(r'[;\n]|(?<=[.!?])\s+', summary)
    clauses = [re.sub(r'\s*\(reference:[^()]*\)[.!?]?\s*$', '', c, flags=re.I).strip() for c in clauses]
    observed = [c for c in clauses if c and not NON_RESULT.search(c)]
    scope = list(observed)
    uncertainty = (review or {}).get('uncertainty') or ''
    for clause in _sentences(uncertainty):
        if re.search(r'\bonly\b.*\b(?:evaluated|tested|used|observed)\b', clause, re.I) and not NON_RESULT.search(clause):
            scope.append(clause)
    exclusions = [(_form(m.group(1)), clause.strip()) for clause in scope for m in UNOBSERVED.finditer(clause)]
    # Summary words can describe inputs, controls, or other outcomes. Only an explicitly
    # exclusive evaluation statement identifies the group behind an unattributed run total.
    groups = {}
    for clause in scope:
        match = EVALUATED_GROUP.match(clause)
        if match and not NEGATED.search(clause):
            groups[_form(match.group(1), singularize=False)] = clause.strip()
    subjects = {}
    if len(groups) == 1:
        group, declaration = groups.popitem()
        subjects = {group: declaration, COUNT_PREFIX.sub('', group): declaration}
    # Only short, positive data descriptions can qualify the counted unit. File paths,
    # checksums, and free-form sentences are not evidence for a new input population.
    inputs = []
    for part in re.split(r'[;\n]', run.get('data') or ''):
        descriptor = part.strip().rstrip('.')
        if (re.fullmatch(r'[^\W\d_]+(?:[ -][^\W\d_]+){0,5}', descriptor)
                and not NEGATED.search(descriptor)
                and not re.search(r'\b(?:and|or|but|was|were|is|are|instead|versus)\b', descriptor, re.I)):
            inputs.append(_form(descriptor, singularize=False))
    return observed, inputs, subjects, exclusions


def _run_entries(ledger):
    if ledger.get('runs'):
        return [
            (entry['ref'], entry['run'], entry.get('exhibits') or [],
             _run_context(entry['run'], entry.get('review')))
            for entry in ledger['runs']
        ]
    return [(None, ledger['run'], ledger.get('exhibits') or [],
             _run_context(ledger['run'], ledger.get('review')))]


def _context(ledger):
    return _run_context(ledger['run'], ledger.get('review'))


def _ratio_match(text, metric, observed, inputs, subjects):
    """Return the literal observation and, for an attributed result, the evaluation statement."""
    ratio = RATIO.search(text)
    if not ratio or ratio.group(1) != str(metric['value']) or not metric['unit']:
        return ()
    count = _form(ratio.group())
    # A singular method is not the whole evaluated group of methods.
    form = _form(text, singularize=False)
    unit = _form(metric['unit'], singularize=False)
    # The denominator must count the unit on the row. Qualifiers before it must be in the recorded setting.
    phrase = re.search(r'(?<!\S)' + re.escape(count) + r' ((?:[^\W\d_]+ ){0,3})' + re.escape(unit) + r'(?!\S)', form)
    if not phrase:
        return ()
    qualifier = phrase.group(1).strip()
    if qualifier and not any(re.search(r'(?:^| )' + re.escape(qualifier) + r' (?:\w+ )?'
                                       + re.escape(unit) + '$', s) for s in inputs):
        return ()
    if phrase.start() == 0:
        remaining = form[phrase.end():].strip()
    elif phrase.end() == len(form) and re.search(r' (?:on|in|across|for) $', form[:phrase.start()]):
        remaining = form[:phrase.start()].strip().rsplit(' ', 1)[0]
    else:
        return ()
    # The measurement label or the row/column fragment must distinguish this criterion from sibling rows.
    fragment = metric['output'].partition('#')[2].split('=')[-1]
    named = _words(_form(metric['name'])) | _words(_form(fragment))
    for clause in observed:
        if not any(m.groups() == ratio.groups() for m in RATIO.finditer(clause)):
            continue
        # Require a positive, explicit denominator-to-outcome statement in the observed clause.
        exp = re.fullmatch(re.escape(count) + r' (met|passed|missed|failed) ([\w ]+)', _form(clause, singularize=False))
        if not exp:
            continue
        verb, criterion = exp.groups()
        criterion_terms = _words(_form(criterion))
        if not criterion_terms or not criterion_terms.issubset(named):
            continue
        relation = verb + ' ' + criterion
        if remaining in (relation, criterion + ' was ' + verb):
            return (clause,)
        before, found, after = remaining.partition(relation)
        if not found:
            continue
        # The full evaluated group can be named. A member, baseline, or input cannot stand for it.
        if before.strip() and not after.strip():
            subject = before.strip()
        elif not before.strip() and re.match(r'^ (?:with|using|by) ', after):
            subject = after.strip().split(' ', 1)[1]
        else:
            continue
        if subject in subjects:
            return clause, subjects[subject]
    return ()


def _literature(text, form, terms, cell):
    title = cell['title'] or ''
    locator = cell.get('paper_id') or cell.get('corpus_id') or ''
    values = cell.get('values') or []
    distinct = {str(v['value']).strip().casefold() for v in values if v.get('value') not in ('', None)}
    options = []
    for extraction in values or [{}]:
        quote = extraction.get('quote') or ''
        passage = _form(quote)
        exact = (bool(passage and _words(passage)) and _units(text) == _units(quote)
                 and form in (passage, _form(title) + ' report ' + passage))
        score = len(terms & _words(_form(title + ' ' + quote)))
        warning = ''
        if 'retracted' in (cell.get('retraction'), cell.get('current_retraction')):
            warning = 'The paper is flagged as retracted.'
        elif not quote or not locator:
            warning = 'The packet lacks a recorded passage or paper identifier.'
        elif cell.get('status') in ('waiting', 'disagree', 'not_reported'):
            warning = 'The evidence cell is awaiting extraction, disputed or marked as not reported.'
        elif len(distinct) > 1 or (cell.get('resolved') is not None and str(cell['resolved']).strip().casefold() not in distinct):
            warning = 'Review the differing extractions or researcher correction against the passage.'
        source = dict(ref=cell['ref'], label=title, detail=quote, locator=locator)
        options.append((exact, score, warning, source))
    return max(options, key=lambda x: x[:2])


def _measurement(text, form, terms, metric, run, context, run_ref=None):
    name = _form(metric['name'])
    amount = str(metric['value']) + (' ' + metric['unit'] if metric['unit'] else '')
    value = _form(amount)
    simple = (form in (name + ' ' + value, name + ' was ' + value, name + ' is ' + value, value + ' ' + name)
              and _units(text) in (_units(metric['name'] + ' ' + amount), _units(amount + ' ' + metric['name'])))
    observed, inputs, subjects, exclusions = context
    observation = _ratio_match(text, metric, observed, inputs, subjects)
    warning = ''
    if run['status'] != 'completed':
        warning = 'The attempt failed. Check whether its partial measurements address this sentence.'
    else:
        for term, recorded in exclusions:
            if _has_phrase(form, term):
                warning = 'The recorded method excludes the claimed subject. ' + recorded
                break
    fragment = metric['output'].partition('#')[2].split('=')[-1]
    score = len(terms & _words(name + ' ' + _form(fragment)))
    locator = ('%s · %s · %s' % (run_ref, run['id'][:8], metric['output'])) if run_ref else metric['output']
    source = dict(ref=metric['ref'], label=metric['name'], detail='\n'.join((amount,) + observation), locator=locator)
    return (simple or bool(observation)) and bool(_words(name)), score, warning, source


def _exhibit(text, form, terms, exhibit, run, context, run_ref=None):
    caption = exhibit.get('caption') or ''
    kind = exhibit.get('kind') or 'figure'
    ref = exhibit['ref']
    local_ref = ref.rsplit('.', 1)[-1]
    number = local_ref[1:]
    mentions = EXHIBIT_MENTION.findall(text)
    mentioned = any(
        num == number and ((kind == 'figure' and word.lower().startswith('fig'))
                           or (kind == 'table' and word.lower().startswith(('tab', 'tbl'))))
        for word, num in mentions
    )
    stripped = text
    lead = EXHIBIT_LEAD.match(text.strip())
    if lead and lead.group(1) == number:
        stripped = text.strip()[lead.end():]
    stripped_form = _form(stripped)
    cap_sentences = [s.strip() for s in _sentences(caption) if s.strip()]
    if caption.strip() and caption.strip() not in cap_sentences:
        cap_sentences.append(caption.strip())
    exact = False
    for sentence in cap_sentences:
        cform = _form(sentence)
        if not cform or not _words(cform):
            continue
        if ((form == cform and _units(text) == _units(sentence))
                or (stripped != text and stripped_form == cform and _units(stripped) == _units(sentence))):
            exact = True
            break
    _, _, _, exclusions = context
    warning = ''
    if run['status'] != 'completed':
        warning = 'The attempt failed. Check whether this figure or table addresses this sentence.'
    else:
        for term, recorded in exclusions:
            if _has_phrase(form, term):
                warning = 'The recorded method excludes the claimed subject. ' + recorded
                break
    score = len(terms & _words(_form(caption))) + (2 if mentioned else 0)
    outputs = exhibit.get('outputs') or []
    prefix = (run_ref + ' · ') if run_ref else ''
    locator = prefix + exhibit['path'] + (' · ' + ', '.join(outputs) if outputs else '')
    label = exhibit['filename'] + (' (' + ', '.join(exhibit.get('measurements') or []) + ')' if exhibit.get('measurements') else '')
    source = dict(ref=ref, label=label, detail=caption, locator=locator)
    return exact, score, warning, source


def _extract_citations(text, literature):
    """Strip Markdown DOI/arXiv links and LaTeX \\cite{...} keys, resolving them to literature refs."""
    by_paper = {}
    by_bib = {}
    for cell in literature:
        pid = (cell.get('paper_id') or '').strip().lower()
        if pid:
            by_paper.setdefault(pid, []).append(cell['ref'])
        bib = (cell.get('bibtex_key') or '').strip()
        if bib:
            by_bib.setdefault(bib, []).append(cell['ref'])

    cited_groups = []
    unknown = set()

    def replace_md(match):
        url = match.group(2).rstrip('.,;)')
        doi = DOI_URL.fullmatch(url)
        arxiv = ARXIV_URL.fullmatch(url)
        ident = ('doi:' + doi.group(1).lower()) if doi else (('arxiv:' + arxiv.group(1).lower()) if arxiv else '')
        if ident and ident in by_paper:
            cited_groups.append(set(by_paper[ident]))
        elif ident:
            unknown.add(ident)
        else:
            unknown.add(match.group(1).strip())
        return ' '

    def replace_latex(match):
        for raw_key in match.group(1).split(','):
            key = raw_key.strip()
            if not key:
                continue
            if key in by_bib:
                cited_groups.append(set(by_bib[key]))
            else:
                unknown.add(key)
        return ' '

    cleaned = MD_CITE.sub(replace_md, text)
    cleaned = LATEX_CITE.sub(replace_latex, cleaned)
    return cleaned, cited_groups, unknown


def _claim(text, ledger, entries):
    without_cites, cite_groups, cite_unknown = _extract_citations(text, ledger['literature'])
    groups = REF_GROUP.findall(without_cites)
    refs = [r.strip().upper() for group in groups for r in group.split(',')]
    plain = REF_GROUP.sub(' ', without_cites).strip()
    plain = re.sub(r'\s+([.,;!?])', r'\1', plain)
    form = _form(plain)
    terms = _words(form)
    allowed = set(refs)
    for group in cite_groups:
        allowed |= group
    has_filter = bool(refs or cite_groups)
    choices = [_literature(plain, form, terms, c) for c in ledger['literature'] if not has_filter or c['ref'] in allowed]
    if not cite_groups or refs:
        for run_ref, run, exhibits, context in entries:
            choices.extend(_measurement(plain, form, terms, m, run, context, run_ref=run_ref)
                           for m in run['measurements'] if not has_filter or m['ref'] in allowed)
            choices.extend(_exhibit(plain, form, terms, ex, run, context, run_ref=run_ref)
                           for ex in exhibits if not has_filter or ex['ref'] in allowed)
    choices.sort(key=lambda x: x[:2], reverse=True)
    unknown = (set(refs) - {candidate[3]['ref'] for candidate in choices}) | cite_unknown
    distinct_citations = len(set(refs)) + len(cite_groups)
    if unknown:
        reason = 'Reference outside the selected packet: ' + ', '.join(sorted(unknown)) + '.'
    elif distinct_citations > 1:
        reason = 'This sentence cites several entries. Check which passage or row supports each assertion.'
    elif not choices or (not has_filter and not choices[0][0] and not choices[0][1]):
        reason = 'No matching paper passage or measurement was found in this packet.'
    elif len(choices) > 1 and choices[0][0] and choices[1][0]:
        reason = 'More than one packet entry matches this wording. Identify the source for this claim.'
    else:
        exact, _, warning, source = choices[0]
        if exact and not warning:
            local_ref = source['ref'].rsplit('.', 1)[-1]
            if local_ref.startswith('E'):
                reason = 'The wording traces to the recorded paper passage.'
            elif local_ref.startswith(('F', 'T')):
                reason = 'The wording traces to this attached figure or table caption and its linked measurement.'
            else:
                reason = 'The measured value and its stated context trace to this output row.'
            return dict(text=text, status='traced', reason=reason, sources=[source])
        reason = warning or 'Check the full assertion against the suggested evidence, including its subject, comparison, value and units.'
    sources = [c[3] for c in choices if has_filter or c[0] or c[1]][:3]
    return dict(text=text, status='needs_review', reason=reason, sources=sources)


MAX_DRAFT_BYTES = 512 * 1024
MAX_DRAFT_SENTENCES = 500
_LATEX_SIGNALS = re.compile(r'\\(?:begin|section|subsection|cite|includegraphics|documentclass)\b')
_LATEX_COMMENT = re.compile(r'(?<!\\)%.*')
_LATEX_SECTION = re.compile(r'\\(?:sub)*section\*?(?:\[[^\]\n]*\])?\{([^{}\n]+)\}')
_LATEX_INCLUDEGRAPHICS = re.compile(r'\\includegraphics(?:\[[^\]\n]*\])?\{([^{}\n]+)\}')
_LATEX_CAPTION = re.compile(r'\\caption(?:\[[^\]\n]*\])?\{([^{}]+)\}')
_LATEX_INLINE = re.compile(r'\\(?:textbf|emph|textit|texttt|textrm|underline|text|mathrm)\{([^{}]+)\}')
_LATEX_DROP_CMD = re.compile(
    r'\\(?:documentclass|usepackage|bibliographystyle|bibliography|label|ref|eqref|pageref|centering|maketitle|title|author|date|hspace|vspace|begin|end)'
    r'\*?(?:\[[^\]\n]*\])*(?:\{[^{}\n]*\})*(?:\[[^\]\n]*\])*'
)
_MD_HEADING = re.compile(r'^#{1,6}\s+(.+?)\s*#*$')
_MD_INLINE = re.compile(r'\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|`([^`\n]+)`')


def _strip_latex(text):
    # Strip preamble if \begin{document} is present.
    body = text.split(r'\begin{document}', 1)[1] if r'\begin{document}' in text else text
    body = body.split(r'\end{document}', 1)[0]
    lines = [_LATEX_COMMENT.sub('', line) for line in body.splitlines()]
    return '\n'.join(lines)


def _clean_latex_prose(block):
    # Preserve \cite...{...} tokens while cleaning other LaTeX macros and braces.
    cites = []
    def hold_cite(match):
        cites.append(match.group(0))
        return ' GLOSSATORCITE%dEND ' % (len(cites) - 1)
    text = LATEX_CITE.sub(hold_cite, block)
    # Keep \caption{...} text so figure/table captions are audited alongside prose.
    text = _LATEX_INCLUDEGRAPHICS.sub(' ', text)
    text = _LATEX_CAPTION.sub(lambda m: '\n' + m.group(1) + '\n', text)
    for _ in range(3):
        text = _LATEX_INLINE.sub(r'\1', text)
    text = _LATEX_DROP_CMD.sub(' ', text)
    text = text.replace(r'\%', '%').replace(r'\&', '&').replace(r'\_', '_').replace('~', ' ')
    text = re.sub(r'\\(?:[a-zA-Z]+)\*?(?:\[[^\]\n]*\])?', ' ', text)
    text = re.sub(r'[{}]', ' ', text)
    for idx, token in enumerate(cites):
        text = text.replace('GLOSSATORCITE%dEND' % idx, token)
    return re.sub(r'[ \t]+', ' ', text)


def _clean_markdown_prose(block):
    text = _MD_INLINE.sub(lambda m: m.group(1) or m.group(2) or m.group(3), block)
    lines = [re.sub(r'^\s*(?:>|\*|-|\d+\.)\s+', '', line) for line in text.splitlines()]
    return '\n'.join(lines)


def _check_figures(latex_body, ledger):
    if ledger.get('runs'):
        exhibits = [ex for entry in ledger['runs'] for ex in (entry.get('exhibits') or [])]
    else:
        exhibits = ledger.get('exhibits') or []
    by_path = {e['path'].lower(): e for e in exhibits}
    name_counts = {}
    for e in exhibits:
        key = e['filename'].lower()
        name_counts[key] = name_counts.get(key, 0) + 1
    by_name = {e['filename'].lower(): e for e in exhibits if name_counts[e['filename'].lower()] == 1}
    checked = []
    seen = set()
    for match in _LATEX_INCLUDEGRAPHICS.finditer(latex_body):
        raw = match.group(1).strip()
        if not raw or raw.lower() in seen:
            continue
        seen.add(raw.lower())
        norm = raw.lstrip('./')
        stem = norm.rsplit('/', 1)[-1]
        ex = by_path.get(norm.lower()) or by_name.get(stem.lower())
        if ex is None and '.' not in stem:
            for ext in ('.pdf', '.png', '.jpg', '.jpeg', '.svg'):
                ex = by_path.get((norm + ext).lower()) or by_name.get((stem + ext).lower())
                if ex is not None:
                    break
        if ex is not None:
            outputs = ex.get('outputs') or []
            run_prefix = (ex['ref'].split('.', 1)[0] + ' · ') if '.' in ex['ref'] else ''
            locator = run_prefix + ex['path'] + (' · ' + ', '.join(outputs) if outputs else '')
            checked.append({
                'path': raw, 'status': 'matched', 'ref': ex['ref'],
                'label': ex['filename'], 'locator': locator,
                'reason': 'Matches attached %s %s in the writing packet.' % (ex['kind'], ex['ref']),
            })
        else:
            checked.append({
                'path': raw, 'status': 'missing', 'ref': None, 'label': raw, 'locator': '',
                'reason': 'This figure is not attached in the selected writing packet.',
            })
    return checked


def _split_sections(body, fmt):
    sections = []
    current_title = 'Manuscript'
    buf = []

    def flush():
        prose = _clean_latex_prose('\n'.join(buf)) if fmt == 'latex' else _clean_markdown_prose('\n'.join(buf))
        sents = [s.strip() for line in prose.splitlines() for s in _sentences(line) if s.strip() and _words(_form(s))]
        if sents:
            sections.append((current_title, sents))

    for line in body.splitlines():
        if fmt == 'latex':
            sec = _LATEX_SECTION.search(line)
            if sec:
                flush()
                buf = []
                current_title = _clean_latex_prose(sec.group(1)).strip() or 'Section'
                continue
        else:
            head = _MD_HEADING.match(line.strip())
            if head:
                flush()
                buf = []
                current_title = head.group(1).strip() or 'Section'
                continue
        buf.append(line)
    flush()
    return sections


def audit(ledger, paragraph):
    if not isinstance(paragraph, str) or not paragraph.strip() or len(paragraph) > 6000:
        raise ValueError('Enter a paragraph of 1 to 6,000 characters.')
    sentences = [s.strip() for line in paragraph.splitlines() for s in _sentences(line) if s.strip()]
    if len(sentences) > 80:
        raise ValueError('Audit up to 80 sentences at a time.')
    entries = _run_entries(ledger)
    return {'claims': [_claim(sentence, ledger, entries) for sentence in sentences]}


def audit_draft(ledger, text, *, kind='auto'):
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > MAX_DRAFT_BYTES:
        raise ValueError('Choose a nonempty UTF-8 draft up to 512 KiB.')
    if kind == 'auto':
        fmt = 'latex' if _LATEX_SIGNALS.search(text) else 'markdown'
    elif kind in ('latex', 'markdown'):
        fmt = kind
    else:
        raise ValueError('Unsupported draft format.')
    body = _strip_latex(text) if fmt == 'latex' else text
    figures = _check_figures(body, ledger) if fmt == 'latex' else []
    raw_sections = _split_sections(body, fmt)
    total = sum(len(sents) for _, sents in raw_sections)
    if total > MAX_DRAFT_SENTENCES:
        raise ValueError('Audit up to %d sentences per draft.' % MAX_DRAFT_SENTENCES)
    entries = _run_entries(ledger)
    sections = []
    traced = needs_review = 0
    for title, sents in raw_sections:
        claims = [_claim(sentence, ledger, entries) for sentence in sents]
        for c in claims:
            if c['status'] == 'traced':
                traced += 1
            else:
                needs_review += 1
        sections.append({'title': title, 'claims': claims})
    missing_figs = sum(1 for f in figures if f['status'] != 'matched')
    return {
        'format': fmt,
        'sections': sections,
        'figures': figures,
        'summary': {
            'total_claims': traced + needs_review,
            'traced': traced,
            'needs_review': needs_review,
            'figures_checked': len(figures),
            'missing_figures': missing_figs,
        },
    }
