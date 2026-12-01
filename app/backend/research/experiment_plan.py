"""The editable fields of a researcher's small experiment plan."""
FIELDS = ('baseline', 'comparison', 'prediction', 'measurement', 'stopping_rule', 'resources')
MAX_FIELD = 3000


def validate_fields(fields, *, complete):
    if not isinstance(fields, dict) or set(fields) != set(FIELDS):
        raise ValueError('Provide the six experiment plan fields.')
    for key in FIELDS:
        text = fields[key]
        if not isinstance(text, str) or len(text) > MAX_FIELD:
            raise ValueError('Keep each plan field within 3,000 characters.')
        try:
            text.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError('Each plan field must contain valid Unicode text.') from None
        if complete and not text.strip():
            raise ValueError('Complete each plan field before freezing a version.')
    return {key: fields[key] for key in FIELDS}
