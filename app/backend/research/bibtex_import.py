"""Parse a Zotero / BibTeX reading list into normalized Glossator paper records. No I/O."""
import re
import unicodedata

from research import records


MAX_BIBTEX_BYTES = 2 * 1024 * 1024
MAX_ENTRIES = 1000
_SKIP_TYPES = frozenset({'comment', 'preamble'})
_MONTHS = {
    'jan': 'January', 'feb': 'February', 'mar': 'March', 'apr': 'April',
    'may': 'May', 'jun': 'June', 'jul': 'July', 'aug': 'August',
    'sep': 'September', 'oct': 'October', 'nov': 'November', 'dec': 'December',
}
_ACCENT_MARKS = {
    "'": '\u0301', '`': '\u0300', '^': '\u0302', '"': '\u0308',
    '~': '\u0303', '=': '\u0304', '.': '\u0307', 'u': '\u0306',
    'v': '\u030c', 'H': '\u030b', 'c': '\u0327', 'k': '\u0328',
}
_ACCENT_RE = re.compile(r"\\([\"'`^~=.uvHck])(?:\{([A-Za-z])\}|([A-Za-z]))")
_SPECIAL_RE = re.compile(r'\\([&%$_#{}])')
_YEAR_RE = re.compile(r'(?<!\d)(1\d{3}|2\d{3})(?!\d)')
_VENUE_KEYS = ('journal', 'journaltitle', 'booktitle', 'series', 'publisher', 'institution', 'school')


def _unescape_latex(text):
    if not text:
        return ''
    def _accent(match):
        mark, braced, plain = match.groups()
        letter = braced or plain
        return unicodedata.normalize('NFC', letter + _ACCENT_MARKS[mark])
    out = _ACCENT_RE.sub(_accent, text)
    out = out.replace(r'\textendash', '–').replace(r'\textemdash', '—')
    out = out.replace('---', '—').replace('--', '–').replace('~', ' ')
    out = _SPECIAL_RE.sub(r'\1', out)
    # Remove grouping braces while keeping content intact.
    out = out.replace('{', '').replace('}', '')
    return re.sub(r'\s+', ' ', out).strip()


def _skip_ws(text, pos):
    n = len(text)
    while pos < n and text[pos].isspace():
        pos += 1
    return pos


def _read_braced(text, pos):
    """Read `{...}` starting at `{`, returning `(inner_text, next_pos)`."""
    depth = 0
    start = pos + 1
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '\\' and i + 1 < n:
            i += 2
            continue
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return text[start:], n


def _read_quoted(text, pos):
    """Read `"..."` starting at `"`, honoring nested `{...}` and `\"`."""
    depth = 0
    start = pos + 1
    i = pos + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '\\' and i + 1 < n:
            i += 2
            continue
        if ch == '{':
            depth += 1
        elif ch == '}' and depth > 0:
            depth -= 1
        elif ch == '"' and depth == 0:
            return text[start:i], i + 1
        i += 1
    return text[start:], n


def _read_value(text, pos, strings):
    parts = []
    n = len(text)
    while True:
        pos = _skip_ws(text, pos)
        if pos >= n:
            break
        ch = text[pos]
        if ch == '{':
            val, pos = _read_braced(text, pos)
            parts.append(val)
        elif ch == '"':
            val, pos = _read_quoted(text, pos)
            parts.append(val)
        else:
            start = pos
            while pos < n and text[pos] not in ',}#)\r\n':
                pos += 1
            token = text[start:pos].strip()
            low = token.lower()
            if low in strings:
                parts.append(strings[low])
            elif low in _MONTHS:
                parts.append(_MONTHS[low])
            else:
                parts.append(token)
        pos = _skip_ws(text, pos)
        if pos < n and text[pos] == '#':
            pos += 1
            continue
        break
    return ''.join(parts), pos


def _parse_fields(body, strings):
    fields = {}
    pos = 0
    n = len(body)
    while pos < n:
        pos = _skip_ws(body, pos)
        while pos < n and body[pos] == ',':
            pos += 1
            pos = _skip_ws(body, pos)
        if pos >= n:
            break
        start = pos
        while pos < n and (body[pos].isalnum() or body[pos] in '_-:'):
            pos += 1
        name = body[start:pos].strip().lower()
        pos = _skip_ws(body, pos)
        if not name or pos >= n or body[pos] != '=':
            # Skip malformed token up to next comma.
            comma = body.find(',', pos)
            if comma < 0:
                break
            pos = comma + 1
            continue
        pos += 1
        val, pos = _read_value(body, pos, strings)
        if name not in fields:
            fields[name] = val
    return fields


def _split_authors(raw):
    """Split a BibTeX author field on top-level `and` and normalize `Last, First` names."""
    if not raw or not raw.strip():
        return []
    parts = []
    depth = 0
    buf = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == '\\' and i + 1 < n:
            buf.append(raw[i:i + 2])
            i += 2
            continue
        if ch == '{':
            depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch == '}' and depth > 0:
            depth -= 1
            buf.append(ch)
            i += 1
            continue
        if depth == 0 and raw[i:i + 5].lower() == ' and ' and (i > 0):
            parts.append(''.join(buf))
            buf = []
            i += 5
            continue
        if depth == 0 and ch.isspace() and re.match(r'\s+and\s+', raw[i:], re.I):
            m = re.match(r'\s+and\s+', raw[i:], re.I)
            parts.append(''.join(buf))
            buf = []
            i += m.end()
            continue
        buf.append(ch)
        i += 1
    if buf:
        parts.append(''.join(buf))

    authors = []
    for raw_author in parts:
        chunk = raw_author.strip()
        if not chunk:
            continue
        # Corporate/braced single author like `{Google DeepMind}` stays as-is without comma flipping.
        if chunk.startswith('{') and chunk.endswith('}') and _read_braced(chunk, 0)[1] == len(chunk):
            name = _unescape_latex(chunk)
        else:
            # Split commas only at brace depth 0.
            commas = []
            d = 0
            cur = []
            for ch in chunk:
                if ch == '{':
                    d += 1
                elif ch == '}' and d > 0:
                    d -= 1
                if ch == ',' and d == 0:
                    commas.append(''.join(cur))
                    cur = []
                else:
                    cur.append(ch)
            commas.append(''.join(cur))
            if len(commas) == 2:
                last, first = _unescape_latex(commas[0]), _unescape_latex(commas[1])
                name = (first + ' ' + last).strip() if first else last
            elif len(commas) >= 3:
                last = _unescape_latex(commas[0])
                suffix = _unescape_latex(commas[1])
                first = _unescape_latex(' '.join(commas[2:]))
                name = ' '.join(p for p in (first, last, suffix) if p)
            else:
                name = _unescape_latex(chunk)
        if name and name.lower() != 'others':
            authors.append(name)
        if len(authors) >= records.MAX_AUTHORS:
            break
    return authors


def _extract_year(fields):
    for key in ('year', 'date'):
        val = _unescape_latex(fields.get(key, ''))
        match = _YEAR_RE.search(val)
        if match:
            return int(match.group(1))
    return None


def _extract_arxiv(fields, doi, url):
    eprint = _unescape_latex(fields.get('eprint', ''))
    prefix = _unescape_latex(fields.get('archiveprefix') or fields.get('eprinttype') or '').lower()
    if eprint:
        if prefix == 'arxiv' or not prefix:
            norm = records.normalize_arxiv(eprint, bare_old_style=(prefix == 'arxiv'))
            if norm:
                return norm
    if doi:
        from_doi = records.arxiv_from_doi(doi)
        if from_doi:
            return from_doi
    if url:
        from_url = records.normalize_arxiv(url, bare_old_style=False)
        if from_url:
            return from_url
    return None


def _entry_to_record(fields):
    title = _unescape_latex(fields.get('title', '')) or None
    authors = _split_authors(fields.get('author') or fields.get('editor') or '')
    year = _extract_year(fields)
    venue = None
    for key in _VENUE_KEYS:
        candidate = _unescape_latex(fields.get(key, ''))
        if candidate:
            venue = candidate
            break
    raw_doi = _unescape_latex(fields.get('doi', ''))
    doi = records.normalize_doi(raw_doi) if raw_doi else None
    raw_url = _unescape_latex(fields.get('url', ''))
    url = records.clean_url(raw_url) if raw_url else None
    arxiv_id = _extract_arxiv(fields, doi, raw_url)
    if not url and doi:
        url = 'https://doi.org/' + doi
    elif not url and arxiv_id:
        url = 'https://arxiv.org/abs/' + arxiv_id
    abstract = _unescape_latex(fields.get('abstract', '')) or None
    record = records.make(
        'bibtex_import',
        title=title,
        authors=authors,
        year=year,
        venue=venue,
        doi=doi,
        arxiv_id=arxiv_id,
        abstract=abstract,
        url=url,
    )
    if not (record['title'] or record['doi'] or record['arxiv_id']):
        return None
    return record


def parse(text):
    """Parse BibTeX text into normalized Glossator paper records."""
    if not isinstance(text, str):
        raise ValueError('Choose a valid UTF-8 BibTeX (.bib) file.')
    encoded = text.encode('utf-8', 'strict')
    if not text.strip() or len(encoded) > MAX_BIBTEX_BYTES:
        raise ValueError('Choose a nonempty UTF-8 BibTeX (.bib) file up to 2 MiB.')
    if text.startswith('\ufeff'):
        text = text[1:]

    strings = {}
    papers = []
    skipped = 0
    pos = 0
    n = len(text)
    while pos < n:
        at = text.find('@', pos)
        if at < 0:
            break
        pos = at + 1
        start = pos
        while pos < n and (text[pos].isalnum() or text[pos] in '_-'):
            pos += 1
        entry_type = text[start:pos].strip().lower()
        pos = _skip_ws(text, pos)
        if not entry_type or pos >= n or text[pos] not in '{(':
            continue
        opener = text[pos]
        closer = '}' if opener == '{' else ')'
        if opener == '{':
            content, pos = _read_braced(text, pos)
        else:
            depth = 0
            c_start = pos + 1
            i = pos
            while i < n:
                ch = text[i]
                if ch == '\\' and i + 1 < n:
                    i += 2
                    continue
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            content = text[c_start:i]
            pos = i + 1 if i < n else n
        if entry_type in _SKIP_TYPES:
            continue
        if entry_type == 'string':
            for k, v in _parse_fields(content, strings).items():
                strings[k] = v
            continue
        comma = content.find(',')
        if comma < 0:
            skipped += 1
            continue
        if len(papers) >= MAX_ENTRIES:
            skipped += 1
            continue
        fields = _parse_fields(content[comma + 1:], strings)
        record = _entry_to_record(fields)
        if record is None:
            skipped += 1
            continue
        papers.append(record)
    return {'papers': papers, 'parsed': len(papers), 'skipped': skipped}
