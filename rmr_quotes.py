"""RMR annual price-change quote wording and editable details."""

OPENING_NOTES = (
    'This quote & prices included herein are subject to modification at any time to take into account effects of any new tariffs, import taxes, surtaxes, duties and/or fees that may be imposed by US authorities against any of the products listed in this quote.',
    'The prices and totals reflected in this quote include all known tariffs as of the date shown in this quote.',
)

TAX_NOTE = 'Taxes not included in above totals and will be added to final billing.'

FIELDS = (
    ('original_pricing', 'Original annual pricing:'),
    ('updated_pricing', 'Updated annual pricing:'),
    ('alternate_levels', 'Alternate software levels available to you:'),
)


def validate(value):
    if not isinstance(value, dict):
        raise ValueError('RMR quote details must be an object.')
    if 'sections' in value:
        sections = value['sections']
        if not isinstance(sections, list) or len(sections) != 3:
            raise ValueError('RMR quotes must contain three sections.')
        from quote_transfer import validate_job
        for section in sections:
            if not isinstance(section, dict):
                raise ValueError('RMR sections must be objects.')
            for key in ('title', 'amount'):
                if not isinstance(section.get(key, ''), str) or len(section.get(key, '')) > 10000:
                    raise ValueError(f'RMR {key} must be text of at most 10,000 characters.')
        validate_job({'proposal': {'for': 'RMR validation'}, 'gates': sections})
        return {'sections': sections}
    result = {}
    for key, _ in FIELDS:
        item = value.get(key, '')
        if not isinstance(item, str) or len(item) > 10000:
            raise ValueError(f'RMR {key} must be text of at most 10,000 characters.')
        result[key] = item.strip()
    return result


def sections(value):
    details = validate(value)
    return details.get('sections', [
        {'title': label, 'amount': '', 'lines': [{'text': details.get(key, ''), 'leftnote': True}]}
        for key, label in FIELDS
    ])


def render(body, value):
    import proposal as p
    from docx.shared import Inches
    p._band(body, 'RMR PRICE CHANGE')
    for text in OPENING_NOTES:
        paragraph = p._para(body, before=2, after=2)
        paragraph.paragraph_format.left_indent = Inches(.3)
        paragraph.paragraph_format.first_line_indent = Inches(-.2)
        p._run(paragraph, '*  ', size=9)
        p._run(paragraph, text, italic=True, bold=True, size=9.5)
    for section in value["sections"]:
        p._gate_block(body, section)
        p._amount_cell(body.tables[-1].cell(0, 1), section.get('amount', ''), before=10, after=2)
    paragraph = p._para(body, before=14, after=2)
    paragraph.paragraph_format.left_indent = Inches(.3)
    paragraph.paragraph_format.first_line_indent = Inches(-.2)
    p._run(paragraph, '*  ', size=9)
    p._run(paragraph, TAX_NOTE, bold=True, size=9.5)
