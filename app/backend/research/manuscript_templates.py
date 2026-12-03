"""Venue manuscript templates and pure LaTeX / Markdown source assembly. No I/O."""
import re


MAX_TITLE_CHARS = 500
MAX_AUTHOR_CHARS = 200
MAX_AUTHORS = 30
MAX_SECTIONS = 20
MAX_HEADING_CHARS = 120
MAX_SECTION_CHARS = 40_000
SECTION_ID_RE = re.compile(r'^[a-z0-9_]{1,48}$')

TEMPLATES = {
    'neurips_latex': {
        'id': 'neurips_latex',
        'label': 'NeurIPS / ICML (LaTeX)',
        'format': 'latex',
        'entry_file': 'main.tex',
        'documentclass': '\\documentclass[11pt]{article}\n\\usepackage[margin=1in]{geometry}\n\\usepackage{graphicx,booktabs,amsmath,hyperref,natbib}',
        'bibliographystyle': 'plainnat',
        'sections': [
            ('abstract', 'Abstract'),
            ('introduction', 'Introduction'),
            ('related_work', 'Related Work'),
            ('method', 'Method'),
            ('experiments', 'Experiments'),
            ('limitations', 'Limitations'),
            ('conclusion', 'Conclusion'),
        ],
    },
    'acl_latex': {
        'id': 'acl_latex',
        'label': 'ACL / EMNLP Two-Column (LaTeX)',
        'format': 'latex',
        'entry_file': 'main.tex',
        'documentclass': '\\documentclass[11pt,twocolumn]{article}\n\\usepackage[margin=0.85in]{geometry}\n\\usepackage{graphicx,booktabs,amsmath,hyperref,natbib}',
        'bibliographystyle': 'plainnat',
        'sections': [
            ('abstract', 'Abstract'),
            ('introduction', 'Introduction'),
            ('related_work', 'Related Work'),
            ('methodology', 'Methodology'),
            ('experimental_setup', 'Experimental Setup'),
            ('results', 'Results'),
            ('limitations', 'Limitations'),
            ('conclusion', 'Conclusion'),
        ],
    },
    'ieee_latex': {
        'id': 'ieee_latex',
        'label': 'IEEEtran Conference (LaTeX)',
        'format': 'latex',
        'entry_file': 'main.tex',
        'documentclass': '\\documentclass[conference]{IEEEtran}\n\\usepackage{graphicx,booktabs,amsmath,cite,url}',
        'bibliographystyle': 'IEEEtran',
        'sections': [
            ('abstract', 'Abstract'),
            ('introduction', 'Introduction'),
            ('related_work', 'Related Work'),
            ('method', 'System Model and Method'),
            ('evaluation', 'Evaluation'),
            ('conclusion', 'Conclusion'),
        ],
    },
    'acm_latex': {
        'id': 'acm_latex',
        'label': 'ACM sigconf (LaTeX)',
        'format': 'latex',
        'entry_file': 'main.tex',
        'documentclass': '\\documentclass[sigconf,nonacm]{acmart}\n\\usepackage{graphicx,booktabs}',
        'bibliographystyle': 'ACM-Reference-Format',
        'sections': [
            ('abstract', 'Abstract'),
            ('introduction', 'Introduction'),
            ('related_work', 'Related Work'),
            ('approach', 'Approach'),
            ('evaluation', 'Evaluation'),
            ('discussion', 'Discussion'),
            ('conclusion', 'Conclusion'),
        ],
    },
    'imrad_latex': {
        'id': 'imrad_latex',
        'label': 'Scientific / Biomedical IMRaD (LaTeX)',
        'format': 'latex',
        'entry_file': 'main.tex',
        'documentclass': '\\documentclass[11pt]{article}\n\\usepackage[margin=1in]{geometry}\n\\usepackage{graphicx,booktabs,amsmath,hyperref}',
        'bibliographystyle': 'unsrt',
        'sections': [
            ('abstract', 'Abstract'),
            ('introduction', 'Introduction'),
            ('methods', 'Methods'),
            ('results', 'Results'),
            ('discussion', 'Discussion'),
        ],
    },
    'markdown_preprint': {
        'id': 'markdown_preprint',
        'label': 'Markdown Preprint (.md)',
        'format': 'markdown',
        'entry_file': 'manuscript.md',
        'documentclass': '',
        'bibliographystyle': '',
        'sections': [
            ('abstract', 'Abstract'),
            ('introduction', 'Introduction'),
            ('related_work', 'Related Work'),
            ('methods', 'Methods'),
            ('results', 'Results'),
            ('limitations', 'Limitations'),
            ('conclusion', 'Conclusion'),
        ],
    },
}

TEMPLATE_ORDER = ('neurips_latex', 'acl_latex', 'ieee_latex', 'acm_latex', 'imrad_latex', 'markdown_preprint')


def list_templates():
    return [
        {
            'id': tid,
            'label': TEMPLATES[tid]['label'],
            'format': TEMPLATES[tid]['format'],
            'entry_file': TEMPLATES[tid]['entry_file'],
            'sections': [{'id': sid, 'heading': heading} for sid, heading in TEMPLATES[tid]['sections']],
        }
        for tid in TEMPLATE_ORDER
    ]


def get_template(template_id):
    if not isinstance(template_id, str) or template_id not in TEMPLATES:
        raise ValueError('Choose a supported manuscript venue template.')
    return TEMPLATES[template_id]


def default_sections(template_id, existing=None):
    """Build ordered template sections, carrying over matching prose when switching templates."""
    tpl = get_template(template_id)
    by_id = {}
    by_heading = {}
    for item in existing or ():
        if isinstance(item, dict) and isinstance(item.get('body'), str) and item['body'].strip():
            if isinstance(item.get('id'), str):
                by_id[item['id']] = item['body']
            if isinstance(item.get('heading'), str):
                by_heading[item['heading'].strip().lower()] = item['body']
    alias = {
        'method': ('methodology', 'approach', 'methods'),
        'methodology': ('method', 'approach', 'methods'),
        'approach': ('method', 'methodology', 'methods'),
        'methods': ('method', 'methodology', 'approach'),
        'experiments': ('evaluation', 'results', 'experimental_setup'),
        'evaluation': ('experiments', 'results'),
        'results': ('experiments', 'evaluation'),
        'discussion': ('limitations', 'conclusion'),
    }
    sections = []
    used_bodies = set()
    for sid, heading in tpl['sections']:
        body = by_id.get(sid) or by_heading.get(heading.lower()) or ''
        if not body:
            for alt in alias.get(sid, ()):
                if alt in by_id and alt not in used_bodies:
                    body = by_id[alt]
                    used_bodies.add(alt)
                    break
        else:
            used_bodies.add(sid)
        sections.append({'id': sid, 'heading': heading, 'body': body})
    return sections


def _escape_latex_meta(text):
    replacements = (
        ('\\', '\\textbackslash{}'),
        ('&', '\\&'),
        ('%', '\\%'),
        ('$', '\\$'),
        ('#', '\\#'),
        ('_', '\\_'),
        ('{', '\\{'),
        ('}', '\\}'),
        ('~', '\\textasciitilde{}'),
        ('^', '\\textasciicircum{}'),
    )
    out = str(text or '')
    for old, new in replacements:
        out = out.replace(old, new)
    return ' '.join(out.split())


def validate_manuscript_fields(title, authors, sections):
    if not isinstance(title, str) or not title.strip() or len(title) > MAX_TITLE_CHARS:
        raise ValueError('Enter a manuscript title of 1 to %d characters.' % MAX_TITLE_CHARS)
    title.encode('utf-8')
    if not isinstance(authors, list) or len(authors) > MAX_AUTHORS:
        raise ValueError('Provide up to %d authors.' % MAX_AUTHORS)
    clean_authors = []
    for author in authors:
        if not isinstance(author, str) or len(author) > MAX_AUTHOR_CHARS:
            raise ValueError('Keep each author name within %d characters.' % MAX_AUTHOR_CHARS)
        author.encode('utf-8')
        if author.strip():
            clean_authors.append(author.strip())
    if not isinstance(sections, list) or not 1 <= len(sections) <= MAX_SECTIONS:
        raise ValueError('Include 1 to %d manuscript sections.' % MAX_SECTIONS)
    seen_ids = set()
    clean_sections = []
    for sec in sections:
        if not isinstance(sec, dict):
            raise ValueError('Each manuscript section must have an id, heading, and body.')
        sid, heading, body = sec.get('id'), sec.get('heading'), sec.get('body', '')
        if not isinstance(sid, str) or not SECTION_ID_RE.fullmatch(sid) or sid in seen_ids:
            raise ValueError('Each manuscript section needs a unique valid identifier.')
        seen_ids.add(sid)
        if not isinstance(heading, str) or not heading.strip() or len(heading) > MAX_HEADING_CHARS:
            raise ValueError('Keep each section heading within 1 to %d characters.' % MAX_HEADING_CHARS)
        if not isinstance(body, str) or len(body) > MAX_SECTION_CHARS:
            raise ValueError('Keep each section body within %d characters.' % MAX_SECTION_CHARS)
        heading.encode('utf-8')
        body.encode('utf-8')
        clean_sections.append({'id': sid, 'heading': heading.strip(), 'body': body})
    return title.strip(), clean_authors, clean_sections


def render_manuscript(manuscript, *, has_bibliography=False):
    """Assemble full `main.tex` or `manuscript.md` text from a validated manuscript record."""
    tpl = get_template(manuscript['template'])
    title = manuscript['title']
    authors = manuscript.get('authors') or []
    sections = manuscript.get('sections') or []

    if tpl['format'] == 'markdown':
        lines = ['# ' + title]
        if authors:
            lines.extend(['', '*' + ', '.join(authors) + '*'])
        for sec in sections:
            lines.extend(['', '## ' + sec['heading'], '', sec['body'].strip() if sec['body'].strip() else ''])
        return '\n'.join(lines).rstrip() + '\n'

    author_line = ' \\and '.join(_escape_latex_meta(a) for a in authors) if authors else 'Anonymous Author(s)'
    is_acmart = manuscript['template'] == 'acm_latex'
    lines = [
        tpl['documentclass'],
        '',
        '\\title{%s}' % _escape_latex_meta(title),
    ]
    if not is_acmart:
        lines.append('\\author{%s}' % author_line)
        lines.append('\\date{}')
    else:
        for a in (authors or ['Anonymous Author(s)']):
            lines.append('\\author{%s}' % _escape_latex_meta(a))
    lines.extend(['', '\\begin{document}'])
    if not is_acmart:
        lines.append('\\maketitle')
    for sec in sections:
        body = sec['body'].strip()
        if sec['id'] == 'abstract':
            lines.extend(['', '\\begin{abstract}', body, '\\end{abstract}'])
        else:
            lines.extend(['', '\\section{%s}' % _escape_latex_meta(sec['heading']), body])
    if is_acmart:
        lines.append('\\maketitle')
    if has_bibliography:
        lines.extend([
            '',
            '\\bibliographystyle{%s}' % tpl['bibliographystyle'],
            '\\bibliography{references}',
        ])
    lines.extend(['', '\\end{document}', ''])
    return '\n'.join(lines)


def compile_readme(manuscript, *, has_bibliography=False):
    tpl = get_template(manuscript['template'])
    entry = tpl['entry_file']
    if tpl['format'] == 'markdown':
        return (
            '# Submission Bundle\n\n'
            '- Manuscript: `%s`\n'
            '- Audit report: `audit-summary.json`\n'
            '%s'
            '\nConvert to PDF or LaTeX with Pandoc if needed:\n\n'
            '```sh\npandoc %s -o manuscript.pdf\n```\n'
            % (entry, '- Bibliography: `references.bib` + `citation_map.json`\n' if has_bibliography else '', entry)
        )
    return (
        '# LaTeX Submission Bundle (%s)\n\n'
        '- Entry file: `%s`\n'
        '%s'
        '- Deterministic audit snapshot: `audit-summary.json`\n\n'
        '## Compile locally or in Overleaf\n\n'
        'Upload this ZIP directly as a new Overleaf project, or build locally:\n\n'
        '```sh\nlatexmk -pdf %s\n# or\ntectonic %s\n```\n'
        % (
            tpl['label'],
            entry,
            '- Verified bibliography: `references.bib` (`citation_map.json` included)\n' if has_bibliography else '',
            entry,
            entry,
        )
    )
