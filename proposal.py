"""
proposal.py — render a normalized proposal dict into a branded Metro .docx.

This is pure layout. build.py does the code lookups and hands us a `doc` dict
with everything already resolved to display text:

    doc = {
      "header": {for, address, phone, email, date, terms,
                 job_address (multiline), attention, bid_number, submitted_by,
                 ccb, cc, job_footer},
      "tariff_notes": [str, ...],          # italic * bullets under the band
      "intro": str,                        # "Metro Access will provide ..."
      "gate_summary": [str, ...],          # centered user-entered summary
      "gates": [ {title, lines:[{qty:int|None, text}]} ],
      "options": [ ... see render_options ... ],
      "notes": [str], "warranties": [str], "exclusions": [str],
      "total": str|None,
    }

The top info box and the footer (signature / address / fine print) live in the
Word page header & footer so they repeat on every page automatically. The
"WE PROPOSE ... | AMOUNT" band appears only at the start of page one. Body content flows
between, with page breaks at section boundaries.
"""
import os
import re
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.section import WD_SECTION

import docx_utils as U
import quote_format

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(HERE, "assets", "metro-logo.png")

SERIF = "Times New Roman"
CONTENT_W = Inches(6.6)      # left content column
AMOUNT_W = Inches(1.0)       # right AMOUNT gutter
PAGE_BODY_W = CONTENT_W + AMOUNT_W
TEXT_GAP = Inches(0.28)      # keep body text clear of the AMOUNT divider line
RIGHT_INDENT = AMOUNT_W + TEXT_GAP   # right indent for full-width body paragraphs


def _quote_suffix(bid_number):
    """Read trailing revision/change-order tags without altering the quote ID."""
    match = re.search(r"(?:[\s-]+(?:CO|R)\d+)+\s*$",
                      str(bid_number or ""), re.IGNORECASE)
    if not match:
        return ""
    return " ".join(re.findall(r"(?:CO|R)\d+", match.group(), re.IGNORECASE)).upper()


# ----------------------------------------------------------------------------
# small paragraph/run helpers
# ----------------------------------------------------------------------------
def _run(p, text, *, bold=False, italic=False, size=10, font=SERIF,
         color=None, underline=False, allcaps=False, smallcaps=False):
    r = p.add_run(text)
    r.bold = bold
    r.italic = italic
    r.underline = underline
    r.font.name = font
    r.font.size = Pt(size)
    if color is not None:
        r.font.color.rgb = color
    if allcaps:
        r.font.all_caps = True
    if smallcaps:
        r.font.small_caps = True
    return r


def _para(container, *, align=None, before=0, after=2, line=1.0, reserve_amount=True):
    p = container.add_paragraph()
    if align is not None:
        p.alignment = align
    if reserve_amount:                 # keep body text left of the AMOUNT column
        p.paragraph_format.right_indent = RIGHT_INDENT
    U.no_space(p, before=before, after=after, line=line)
    return p


# ----------------------------------------------------------------------------
# page header — the info box (repeats on every page)
# ----------------------------------------------------------------------------
def _build_header(section, h, *, first_page=False):
    header = section.first_page_header if first_page else section.header
    header.is_linked_to_previous = False
    # clear the default empty paragraph
    for p in list(header.paragraphs):
        p._element.getparent().remove(p._element)

    # full-height AMOUNT-column divider: a page-anchored line from the band
    # (top of the body content area) to the body bottom, drawn here so it
    # repeats on every page. top_margin is sized to always exceed the header
    # height, so the band sits at top_margin and the line starts right at it.
    x = section.left_margin.pt + CONTENT_W.pt
    y_top = section.top_margin.pt + 1
    # Share the same page coordinate for the divider end and footer rule.
    # A paragraph border moves with footer content and can leave a gap here.
    y_bottom = section.page_height.pt - section.bottom_margin.pt
    anchor = U.add_page_line(header, round(x, 1), round(y_top, 1), round(y_bottom, 1))
    U.add_page_line(header, round(section.left_margin.pt, 1),
                    round(y_bottom, 1), round(y_bottom, 1),
                    x2_pt=round(section.page_width.pt - section.right_margin.pt, 1), paragraph=anchor)

    # Page one uses the opening band; continuation pages need a single rule.
    if not first_page:
        U.add_page_line(header, round(section.left_margin.pt, 1),
                        round(y_top, 1), round(y_top, 1),
                        x2_pt=round(section.page_width.pt - section.right_margin.pt, 1),
                        paragraph=anchor)

    if h.get("cmi") is True:
        # Page-anchored badge beside the logo, without changing header height.
        from docx.oxml import parse_xml
        anchor.add_run()._r.append(parse_xml(
            '<w:pict xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:v="urn:schemas-microsoft-com:vml">'
            '<v:rect id="CMIBadge" style="position:absolute;left:440pt;top:27pt;'
            'width:36pt;height:17pt;mso-position-horizontal-relative:page;'
            'mso-position-vertical-relative:page" strokecolor="black" strokeweight="0.5pt" fillcolor="white">'
            '<v:textbox inset="0,0,0,0"><w:txbxContent><w:p><w:pPr>'
            '<w:spacing w:before="0" w:after="0"/><w:jc w:val="center"/>'
            '</w:pPr><w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
            '<w:sz w:val="20"/></w:rPr><w:t>CMI</w:t></w:r></w:p></w:txbxContent></v:textbox>'
            '</v:rect></w:pict>'
        ))

    # --- title row: PROPOSAL | Pg X of Y | logo ---
    trow = header.add_table(rows=1, cols=3, width=PAGE_BODY_W)
    trow.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.clear_table_borders(trow)
    U.set_col_widths(trow, [Inches(3.5), Inches(2.1), Inches(2.0)])

    c0 = trow.cell(0, 0).paragraphs[0]
    U.no_space(c0, after=0)
    _run(c0, "PROPOSAL", bold=True, size=30, font=SERIF)

    # boxed "Pg. X of Y" — nested 1-cell table so the border hugs the text
    midcell = trow.cell(0, 1)
    midcell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    U.no_space(midcell.paragraphs[0], after=0)
    pgbox = midcell.add_table(rows=1, cols=1)
    pgbox.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.set_cell_borders(pgbox.cell(0, 0), sz="6")
    c1 = pgbox.cell(0, 0).paragraphs[0]
    c1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    U.no_space(c1, before=1, after=1)
    _run(c1, "Pg. ", size=11)
    U.add_field(c1, "PAGE", "1")
    _run(c1, " of ", size=11)
    U.add_field(c1, "NUMPAGES", "1")
    suffix = _quote_suffix(h.get("bid_number"))
    if suffix:
        _run(c1, " — " + suffix, size=11)

    c2 = trow.cell(0, 2).paragraphs[0]
    c2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    U.no_space(c2, after=0)
    if os.path.isfile(LOGO):
        c2.add_run().add_picture(LOGO, width=Inches(1.15))

    # --- fields grid: 2 columns ---
    grid = header.add_table(rows=4, cols=2, width=PAGE_BODY_W)
    grid.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.clear_table_borders(grid)
    U.set_col_widths(grid, [Inches(4.6), Inches(3.0)])

    def field(cell, label, value, value_bold=False, hang=None):
        p = cell.paragraphs[0]
        U.no_space(p, before=3, after=3)
        if hang is not None:
            # value starts at a fixed tab column and wrapped/2nd lines return to
            # the same column, so every line of the value lines up vertically
            p.paragraph_format.left_indent = hang
            p.paragraph_format.first_line_indent = -hang
            p.paragraph_format.tab_stops.add_tab_stop(hang)
            _run(p, label, bold=True, size=10)
            _run(p, "\t", size=10)
        else:
            _run(p, f"{label} ", bold=True, size=10)
        if value:
            for i, ln in enumerate(str(value).split("\n")):
                if i:
                    p.add_run().add_break()
                _run(p, ln, bold=value_bold, size=10)
        return p

    field(grid.cell(0, 0), "For:", h.get("for"))
    field(grid.cell(0, 1), "Phone:", h.get("phone"))
    field(grid.cell(1, 0), "Address:", h.get("address"))
    # Let Email start directly below Phone instead of leaving an empty row.
    email_cell = grid.cell(1, 1).merge(grid.cell(2, 1))
    field(email_cell, "Email:", h.get("email"))
    # Date + Terms share a line
    p = grid.cell(2, 0).paragraphs[0]
    U.no_space(p, before=3, after=3)
    _run(p, "Date: ", bold=True, size=10)
    _run(p, f"{h.get('date','')}      ", size=10)
    _run(p, "Terms: ", bold=True, size=10)
    _run(p, h.get("terms", "") or "", size=10)
    field(grid.cell(3, 0), "Job Address:", h.get("job_address"),
          value_bold=True, hang=Inches(1.15))
    field(grid.cell(3, 1), "Attention:", h.get("attention"))

    # Keep Word's required trailing header paragraph, without a second rule.
    trailing = header.add_paragraph()
    U.no_space(trailing, before=0, after=0)


# ----------------------------------------------------------------------------
# page footer — fine print + signature/address block (repeats every page)
# ----------------------------------------------------------------------------
FINE_PRINT = (
    "The above proposal is valid for 30 days.  Agreements are contingent upon "
    "strikes, accidents or other conditions beyond our control.  We carry "
    "manufacturers’, contractors’, & employers’ liability & workman’s compensation "
    "insurance. Customer agrees that all equipment is the property of contractor "
    "& allows contractor access to property to remove equipment if full payment is "
    "not made per contract terms. A 1 ½% finance charge per month is charged on all "
    "past due accounts, plus all attorney fees & court cost for collection."
)


def _build_footer(section, h, total=None, *, first_page=False):
    footer = section.first_page_footer if first_page else section.footer
    footer.is_linked_to_previous = False
    for p in list(footer.paragraphs):
        p._element.getparent().remove(p._element)

    # --- fine print + Metro logo in the bottom-right corner (like the original) ---
    fp = footer.add_paragraph()
    # The footer separator is page-anchored with the amount divider above.
    U.no_space(fp, before=2, after=2, line=0.9)
    _run(fp, FINE_PRINT, size=6.5)
    ids = footer.add_paragraph()
    U.no_space(ids, before=0, after=0)
    _run(ids, f"CCB # {h.get('ccb','')}   CC # {h.get('cc','')}        "
              f"{h.get('job_footer','')}", size=7)
    lg = footer.add_paragraph()
    lg.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    U.no_space(lg, before=2, after=0)
    if os.path.isfile(LOGO):
        lg.add_run().add_picture(LOGO, width=Inches(1.1))

    # --- signature / address block ---
    sig = footer.add_table(rows=2, cols=2, width=PAGE_BODY_W)
    sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.clear_table_borders(sig)
    U.set_col_widths(sig, [Inches(3.8), Inches(3.8)])

    a = sig.cell(0, 0).paragraphs[0]
    U.no_space(a, after=1)
    _run(a, "WE ACCEPT THE ABOVE PROPOSAL:", size=9)
    addr = sig.cell(0, 1).paragraphs[0]
    addr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    U.no_space(addr, after=0)
    _run(addr, "2525 NE COLUMBIA BLVD PORTLAND OR. 97211", bold=True, size=8)
    addr2 = sig.cell(1, 1).paragraphs[0]
    addr2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    U.no_space(addr2, before=0, after=0)
    _run(addr2, "(503) 595-4716    (503) 285-1793 Fax", bold=True, size=8)

    by = sig.cell(1, 0).paragraphs[0]
    U.no_space(by, before=4, after=0)
    _run(by, "BY: __________________________  DATE: __________", size=9)
    sub = sig.cell(1, 0).add_paragraph()
    U.no_space(sub, before=4, after=0)
    _run(sub, "Submitted By:   ", size=9)
    _run(sub, (h.get("submitted_by") or "").upper(), size=9)
    if h.get("bid_number"):
        bn = sig.cell(1, 0).add_paragraph()
        U.no_space(bn, before=0, after=0)
        _run(bn, f"                {h.get('bid_number')}", size=8)


# ----------------------------------------------------------------------------
# body content
# ----------------------------------------------------------------------------
DEFAULT_BAND_TITLE = "WE PROPOSE TO FURNISH THE FOLLOWING"


def _band(body, title=DEFAULT_BAND_TITLE):
    """Opening band, rendered once in the body, never as a repeating header."""
    t = body.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.clear_table_borders(t)
    U.set_col_widths(t, [CONTENT_W, AMOUNT_W])
    for c in t.rows[0].cells:
        U.set_cell_borders(c, edges=("top", "bottom"), sz="10")
    U.set_cell_borders(t.cell(0, 1), edges=("top", "bottom", "left"), sz="10")
    lp = t.cell(0, 0).paragraphs[0]
    lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    U.no_space(lp, before=1, after=1)
    _run(lp, title, bold=True, size=11, smallcaps=True)
    rp = t.cell(0, 1).paragraphs[0]
    rp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    U.no_space(rp, before=1, after=1)
    _run(rp, "AMOUNT", bold=True, size=10, smallcaps=True)
    # This band belongs only on page one; continuation pages start with scope.
    return t


QTY_TAB, DESC_TAB = Inches(0.62), Inches(1.25)


def _format_amount_text(val, deduct=False):
    """Render a value for the AMOUNT column: a percent stays as-is, a number gets
    a '$' prefix, anything else (a note like 'by others') renders verbatim."""
    import re
    s = str(val).strip()
    if not s:
        return ""
    if "%" in s:
        body = s
    elif re.fullmatch(r"\$?[\d,]+(\.\d+)?", s):
        body = f"$ {s.lstrip('$').strip()}"
    else:
        body = s
    return f"<{body}>" if deduct else body


def _format_scope_para(p, qty, text, label="", reserve_amount=True, sub=False,
                       atqty=False, leftnote=False):
    """Format an existing paragraph as a 3-column scope line (label / qty / desc).
    With sub=True, render an indented '— text' sub-note that hangs under the item
    above it (e.g. '— With drive rail, 208/230 1PH.'). With atqty=True, the text
    starts at the qty/number column (lining up with the '1)' markers) and wraps at
    that same column. With leftnote=True, the text starts at the far-left
    label column (level with 'Install:') and wraps across the full width."""
    U.no_space(p, before=0, after=0, line=1.0)
    pf = p.paragraph_format
    if leftnote:
        pf.left_indent = Inches(0)
        pf.first_line_indent = Inches(0)
        pf.right_indent = RIGHT_INDENT if reserve_amount else TEXT_GAP
        _run(p, text, size=10)
        return p
    if sub:
        pf.left_indent = Inches(1.5)          # dash under the description column
        pf.first_line_indent = Inches(-0.25)
        pf.right_indent = RIGHT_INDENT if reserve_amount else TEXT_GAP
        _run(p, "—  ", size=10)
        _run(p, text, size=10)
        return p
    if atqty:
        # dash at the label column (aligns with Install:/Supply:), text at the qty
        # column (aligns with the '1)' markers), with wrapped text aligned there.
        pf.left_indent = QTY_TAB
        pf.first_line_indent = -QTY_TAB
        pf.right_indent = RIGHT_INDENT if reserve_amount else TEXT_GAP
        pf.tab_stops.add_tab_stop(QTY_TAB)
        _run(p, "—\t", size=10)
        _run(p, text, size=10)
        return p
    pf.left_indent = DESC_TAB
    pf.first_line_indent = -DESC_TAB
    # keep text clear of the AMOUNT divider (full body indent, or a small gap
    # when already inside a content-width cell, e.g. an option block)
    pf.right_indent = RIGHT_INDENT if reserve_amount else TEXT_GAP
    pf.tab_stops.add_tab_stop(QTY_TAB)
    pf.tab_stops.add_tab_stop(DESC_TAB)
    marker = f"{qty})" if qty not in (None, 0, "") else "—"
    _run(p, (label or "") + f"\t{marker}\t", size=10)
    _run(p, text, size=10)
    return p


def _scope_line(container, qty, text, label="", reserve_amount=True):
    """One scope line, in three aligned columns like the original:
        Install:   1)        <description>
                   1)        <description>
        Other:     —         <no-count description>
    `label` (e.g. "Install:" / "Other:") prints on the rows it's given; the qty
    and description columns stay aligned via fixed tab stops + a hanging indent
    so wrapped text lines up too. Used for gate scope and inside option blocks.
    """
    return _format_scope_para(container.add_paragraph(), qty, text,
                              label=label, reserve_amount=reserve_amount)


def _amount_cell(cell, amount, deduct=False, before=0, after=0):
    """Fill an AMOUNT cell: bottom-aligned, price/percent/note (empty if none).
    The cell exists either way, so it stays clickable/editable in Word."""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.BOTTOM
    rp = cell.paragraphs[0]
    U.no_space(rp, before=before, after=after, line=1.0)
    if amount not in (None, ""):
        _run(rp, _format_amount_text(amount, deduct), bold=True, size=10)
    return rp


def _gate_block(body, gate):
    """One gate location as a single 2-column table (title + scope lines).

    Every row carries a real AMOUNT cell on the right — so the salesman can click
    into the price column and type in Word even where no price was entered. Rows
    are chained keep-with-next so the whole gate holds together on one page
    (one-gate-per-page when it won't fit the remaining space, like the sample).
    """
    fmt = quote_format.validate(gate.get("format", {}))
    if fmt.get("page_break"):
        _page_break(body)
    lines = gate.get("lines", [])
    t = body.add_table(rows=1 + len(lines), cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.clear_table_borders(t)
    U.set_col_widths(t, [CONTENT_W, AMOUNT_W])
    for row in t.rows:
        U.cant_split_row(row)

    tp = t.cell(0, 0).paragraphs[0]
    U.no_space(tp, before=10, after=2)
    _run(tp, gate.get("title", ""), bold=True, underline=True, size=10.5)
    keepers = [tp]

    first_scope = True
    for i, ln in enumerate(lines, start=1):
        lp = t.cell(i, 0).paragraphs[0]
        if ln.get("amount_note") is not None:
            # custom priced note: bold, right-aligned against the AMOUNT column
            # (e.g. "Complete as Stated Above for the Lump Sum Price of"). The
            # left indent only sets where it wraps, so a long lump-sum phrase
            # still fits on one line while a short note hugs the right.
            lp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            lp.paragraph_format.left_indent = Inches(1.5)
            lp.paragraph_format.right_indent = TEXT_GAP
            U.no_space(lp, before=2, after=2)
            if ln.get("amount_note"):
                _run(lp, ln["amount_note"], bold=True, size=10)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"),
                         before=2, after=2)
        elif ln.get("sub"):                # indented "— text" sub-note under the item
            _format_scope_para(lp, None, ln.get("text", ""),
                               reserve_amount=False, sub=True)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        elif ln.get("atqty"):              # note starting at the qty/number column
            _format_scope_para(lp, None, ln.get("text", ""),
                               reserve_amount=False, atqty=True)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        elif ln.get("leftnote") or ln.get("header"):           # note starting at the far-left label column
            _format_scope_para(lp, None, ln.get("text", ""),
                               reserve_amount=False, leftnote=True)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        else:
            label = ln.get("label")        # explicit Install:/Supply:/Other: (or "")
            if label is None:              # no choice made -> default first counted line
                label = "Install:" if (first_scope and
                                       ln.get("qty") not in (None, 0, "")) else ""
            first_scope = False
            _format_scope_para(lp, ln.get("qty"), ln["text"],
                               label=label, reserve_amount=False)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        _format_row(t.rows[i], ln, fmt)
        keepers.append(lp)

    # Keep only the title glued to its first line (so a heading never strands at
    # the bottom of a page). Let the rest of the lines flow naturally, so a long
    # gate fills the current page and breaks mid-gate instead of jumping whole to
    # the next page and leaving the first one empty.
    if len(keepers) > 1:
        keepers[0].paragraph_format.keep_with_next = True
    _format_section(t, fmt)
    return t


def _format_section(table, fmt):
    heading = table.cell(0, 0).paragraphs[0]
    if "space_before" in fmt:
        heading.paragraph_format.space_before = Pt(fmt["space_before"])
    if fmt.get("keep_together"):
        for row in table.rows[:-1]:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True


def _format_row(row, line, section):
    # Section typography supplies defaults; per-line choices take precedence.
    fmt = {k: v for k, v in section.items()
           if k in ("font_size", "space_after", "line_spacing")}
    if line.get("header"):
        fmt.update(bold=True, underline=True, space_before=6, keep_next=True)
    fmt.update(quote_format.validate(line.get("format", {})))
    p = row.cells[0].paragraphs[0]
    pf = p.paragraph_format
    start = fmt.get("start", "auto")
    if start != "auto":
        # Explicit text-only layout intentionally hides the label/quantity marker.
        p.clear()
        _run(p, line.get("amount_note", line.get("text", "")), size=10)
        pos = {"left": 0, "quantity": QTY_TAB, "description": DESC_TAB}[start]
        pf.left_indent = pos
        pf.first_line_indent = 0
    # A Supply label starts a separate group, with one blank line above it.
    # Apply to both scope and option rows; explicit row spacing still wins.
    if p.text.lstrip().lower().startswith("supply:"):
        fmt.setdefault("space_before", 12)
    if fmt.get("wrap") in ("start", "description"):
        first = (pf.left_indent or 0) + (pf.first_line_indent or 0)
        if start == "auto":
            first = (0 if line.get("header") or line.get("leftnote") or "amount_note" in line else
                     Inches(1.5) if line.get("sub") else QTY_TAB if line.get("atqty") else DESC_TAB)
        target = DESC_TAB if fmt["wrap"] == "description" else first
        origin = (pf.left_indent or 0) + (pf.first_line_indent or 0)
        pf.left_indent = target
        pf.first_line_indent = origin - target
    if "align" in fmt:
        p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                       "right": WD_ALIGN_PARAGRAPH.RIGHT}[fmt["align"]]
    for cell in row.cells:
        for para in cell.paragraphs:
            for key in ("space_before", "space_after"):
                if key in fmt:
                    setattr(para.paragraph_format, key, Pt(fmt[key]))
            if "line_spacing" in fmt:
                para.paragraph_format.line_spacing = fmt["line_spacing"]
            if "keep_next" in fmt:
                para.paragraph_format.keep_with_next = fmt["keep_next"]
            for run in para.runs:
                if "font_size" in fmt:
                    run.font.size = Pt(fmt["font_size"])
    for run in p.runs:
        if "bold" in fmt:
            run.bold = fmt["bold"]
        if "italic" in fmt:
            run.italic = fmt["italic"]
        if "underline" in fmt:
            run.underline = fmt["underline"]
    row.cells[1].vertical_alignment = {"top": WD_ALIGN_VERTICAL.TOP,
        "center": WD_ALIGN_VERTICAL.CENTER, "bottom": WD_ALIGN_VERTICAL.BOTTOM}[fmt.get("amount_align", "bottom")]

    price = quote_format.validate_price(line.get("price_format", {}))
    cell = row.cells[1]
    if "amount_align" in price:
        cell.vertical_alignment = {"top": WD_ALIGN_VERTICAL.TOP,
            "center": WD_ALIGN_VERTICAL.CENTER, "bottom": WD_ALIGN_VERTICAL.BOTTOM}[price["amount_align"]]
    for para in cell.paragraphs:
        if "align" in price:
            para.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT,
                "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}[price["align"]]
        for run in para.runs:
            if "font_size" in price:
                run.font.size = Pt(price["font_size"])
            for key in ("bold", "italic", "underline"):
                if key in price:
                    setattr(run, key, price[key])


def _page_break(body):
    p = body.add_paragraph()
    U.no_space(p, after=0)
    p.add_run().add_break(WD_BREAK.PAGE)


def render_body(body, doc):
    if "rmr_quote" in doc:
        import rmr_quotes
        rmr_quotes.render(body, doc["rmr_quote"])
        return
    if "pm_quote" in doc:
        import pm_quotes
        pm_quotes.render(body, doc["pm_quote"])
        return
    # Keep the opening band outside the repeating page header and scope tables.
    _band(body, doc.get("band_title", DEFAULT_BAND_TITLE))

    # tariff notes (italic, * bullet)
    for n in doc.get("tariff_notes", []):
        p = _para(body, before=2, after=2)
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.first_line_indent = Inches(-0.2)
        _run(p, "✱  ", size=9)
        _run(p, n, italic=True, bold=True, size=9.5)

    # intro sentence (bold, centered)
    if doc.get("intro"):
        p = _para(body, align=WD_ALIGN_PARAGRAPH.CENTER, before=6, after=2)
        _run(p, doc["intro"], bold=True, size=12)

    # Centered summary: print only the wording entered by the user.
    if doc.get("gate_summary"):
        for g in doc["gate_summary"]:
            gp = _para(body, align=WD_ALIGN_PARAGRAPH.CENTER, before=0, after=0)
            _run(gp, g, bold=True, size=11)

    # Optional free text between the centered summary and the work locations.
    if (doc.get("summary_text") or "").strip():
        p = _para(body, before=6, after=4)
        _run(p, doc["summary_text"], size=10)
        fmt = quote_format.validate(doc.get("summary_text_format", {}))
        pf = p.paragraph_format
        start = fmt.get("start", "auto")
        origin = {"auto": 0, "left": 0, "quantity": QTY_TAB, "description": DESC_TAB}[start]
        target = DESC_TAB if fmt.get("wrap") == "description" else origin
        pf.left_indent = target
        pf.first_line_indent = origin - target
        if "align" in fmt:
            pf.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT,
                            "center": WD_ALIGN_PARAGRAPH.CENTER,
                            "right": WD_ALIGN_PARAGRAPH.RIGHT}[fmt["align"]]
        for key in ("space_before", "space_after"):
            if key in fmt:
                setattr(pf, key, Pt(fmt[key]))
        if "line_spacing" in fmt:
            pf.line_spacing = fmt["line_spacing"]
        if "keep_next" in fmt:
            pf.keep_with_next = fmt["keep_next"]
        for run in p.runs:
            if "font_size" in fmt:
                run.font.size = Pt(fmt["font_size"])
            for key in ("bold", "italic", "underline"):
                if key in fmt:
                    setattr(run, key, fmt[key])

    # per-gate scope — one 2-column table per gate (description | editable AMOUNT)
    for gate in doc.get("gates", []):
        _gate_block(body, gate)
        if gate.get("options"):
            render_options(body, gate["options"], doc.get("options_title", DEFAULT_OPTIONS_TITLE))

    # options — flow right after the gates; only spill to a new page if there
    # isn't room (no forced page break)
    if doc.get("options"):
        render_options(body, doc["options"],
                       doc.get("options_title", DEFAULT_OPTIONS_TITLE))

    # notes / warranties / exclusions — likewise flow after options and only
    # break to a new page when out of space
    if any(doc.get(k) for k in ("notes", "warranties", "exclusions")):
        render_nwe(body, doc)


def _detail_option(body, opt):
    """A titled option block rendered like a gate block: bold-underlined title
    plus coded/free-text scope lines, each with its own editable AMOUNT cell so
    the salesman can price individual items. An optional price note and the
    block-level amount (the circled option total) render together on a final row
    at the bottom, under the items — the note bold and right-aligned in the
    description column, the amount beside it in the AMOUNT column, aligned."""
    fmt = quote_format.validate(opt.get("format", {}))
    if fmt.get("page_break"):
        _page_break(body)
    lines = opt.get("lines", [])
    note = opt.get("note")
    block_amt = opt.get("amount")
    has_footer = bool(note) or (block_amt not in (None, ""))
    t = body.add_table(rows=1 + len(lines) + (1 if has_footer else 0), cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    U.clear_table_borders(t)
    U.set_col_widths(t, [CONTENT_W, AMOUNT_W])
    for row in t.rows:
        U.cant_split_row(row)

    tp = t.cell(0, 0).paragraphs[0]
    U.no_space(tp, before=2, after=2)
    if opt.get("title"):
        _run(tp, opt["title"], bold=True, underline=True, size=10.5)
    keepers = [tp]

    first_scope = True
    for i, ln in enumerate(lines, start=1):
        lp = t.cell(i, 0).paragraphs[0]
        if ln.get("amount_note") is not None:
            # custom priced note: bold, right-aligned against the AMOUNT column
            lp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            lp.paragraph_format.left_indent = Inches(1.5)
            lp.paragraph_format.right_indent = TEXT_GAP
            U.no_space(lp, before=2, after=2)
            if ln.get("amount_note"):
                _run(lp, ln["amount_note"], bold=True, size=10)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"),
                         before=2, after=2)
        elif ln.get("sub"):                # indented "— text" sub-note
            _format_scope_para(lp, None, ln.get("text", ""),
                               reserve_amount=False, sub=True)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        elif ln.get("atqty"):              # note starting at the qty/number column
            _format_scope_para(lp, None, ln.get("text", ""),
                               reserve_amount=False, atqty=True)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        elif ln.get("leftnote") or ln.get("header"):           # note starting at the far-left label column
            _format_scope_para(lp, None, ln.get("text", ""),
                               reserve_amount=False, leftnote=True)
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        else:
            label = ln.get("label")        # explicit Install:/Supply:/Other: (or "")
            if label is None:
                label = "Install:" if (first_scope and
                                       ln.get("qty") not in (None, 0, "")) else ""
            first_scope = False
            p = _format_scope_para(lp, ln.get("qty"), ln["text"],
                                   label=label, reserve_amount=False)
            if ln.get("bold"):
                for r in p.runs:
                    r.bold = True
            _amount_cell(t.cell(i, 1), ln.get("amount"), ln.get("deduct"))
        keepers.append(lp)

    for i, ln in enumerate(lines, start=1):
        _format_row(t.rows[i], ln, fmt)
    _format_section(t, fmt)

    # footer row: price note + block amount, under the items and aligned. The
    # note is bold, right-aligned against the AMOUNT divider; the amount cell is
    # bottom-aligned so the price sits level with the note.
    if has_footer:
        fr = 1 + len(lines)
        fp = t.cell(fr, 0).paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fp.paragraph_format.right_indent = TEXT_GAP
        U.no_space(fp, before=2, after=2)
        if note:
            _run(fp, note, bold=True, size=9)
        _amount_cell(t.cell(fr, 1), block_amt, opt.get("deduct"),
                     before=2, after=2)
        keepers.append(fp)

    # keep the title glued to its first line so a heading never strands alone
    if len(keepers) > 1:
        keepers[0].paragraph_format.keep_with_next = True
    _para(body, after=8)   # spacer between options


DEFAULT_OPTIONS_TITLE = "OPTIONS – Circle options chosen to be added to totals:"


def render_options(body, options, title=DEFAULT_OPTIONS_TITLE):
    first_break = bool(options and quote_format.validate(options[0].get("format", {})).get("page_break"))
    if title:
        head = _para(body, align=WD_ALIGN_PARAGRAPH.CENTER, before=14, after=6)
        head.paragraph_format.keep_with_next = True
        _run(head, title, bold=True, underline=True, size=10.5)
    else:
        head = _para(body, before=10, after=0)   # just a gap before the options
    if first_break:
        head.paragraph_format.page_break_before = True

    for index, opt in enumerate(options):
        # detailed option: a titled block of coded/free-text scope lines + an
        # amount (e.g. "Residential Elevator:" with a Brivo panel, a reader, ...)
        if isinstance(opt, dict) and opt.get("lines") is not None and "kind" not in opt:
            if index == 0 and first_break:
                opt = {**opt, "format": {**opt.get("format", {}), "page_break": False}}
            _detail_option(body, opt)
            continue

        # each option is a 2-col table row: text | amount
        if index > 0 and quote_format.validate(opt.get("format", {})).get("page_break"):
            _page_break(body)
        t = body.add_table(rows=1, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        U.clear_table_borders(t)
        U.set_col_widths(t, [CONTENT_W, AMOUNT_W])
        U.set_cell_borders(t.cell(0, 1), edges=("left",), sz="6")
        left = t.cell(0, 0)
        lp = left.paragraphs[0]
        U.no_space(lp, after=2)

        if opt.get("kind") == "block":
            title = opt.get("title", "")
            first = lp
            if title:                     # titled block (e.g. Low Voltage) -> "—" bullets
                _run(lp, title, bold=True, underline=True, size=10)
                first = None
            for b in opt.get("bullets", []):
                bp = first if first is not None else left.add_paragraph()
                first = None
                U.no_space(bp, after=0)
                bp.paragraph_format.left_indent = Inches(0.3)
                bp.paragraph_format.first_line_indent = Inches(-0.2)
                _run(bp, "—  " if title else "•  ", size=10)
                _run(bp, b, size=10)
            # priced sub-lines: each label gets its own row so the amount on the
            # right lines up with it
            for sub in opt.get("priced", []):
                st = body.add_table(rows=1, cols=2)
                st.alignment = WD_TABLE_ALIGNMENT.CENTER
                U.clear_table_borders(st)
                U.set_col_widths(st, [CONTENT_W, AMOUNT_W])
                U.set_cell_borders(st.cell(0, 1), edges=("left",), sz="6")
                sp = st.cell(0, 0).paragraphs[0]
                U.no_space(sp, after=0)
                sp.paragraph_format.left_indent = Inches(0.6)
                _run(sp, "✱  ", size=10)
                _run(sp, sub["label"], bold=True, size=10)
                ap = st.cell(0, 1).paragraphs[0]
                ap.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                U.no_space(ap, after=0)
                amt = str(sub.get("amount", "")).lstrip("$").strip()
                if amt:                       # strip any leading $ so it isn't doubled
                    _run(ap, f"${amt}", bold=True, size=10)
        else:
            _run(lp, "•  ", size=10)
            _run(lp, opt.get("text", ""), size=10)
            # optional note right-aligned in the main column, next to the price
            note = opt.get("note") or ("Cost Per Gate" if opt.get("cost_per_gate") else "")
            if note:
                cg = left.add_paragraph()
                cg.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                U.no_space(cg, after=0)
                _run(cg, note, bold=True, size=9)
                # bottom-align the price so it lines up with the note (its last line)
                t.cell(0, 1).vertical_alignment = WD_ALIGN_VERTICAL.BOTTOM
            _amount_cell(t.cell(0, 1), opt.get("amount"), opt.get("deduct"))
        # spacer
        sp = _para(body, after=4)


def render_nwe(body, doc):
    breaks = doc.get("nwe_page_breaks", [])
    start_group = "group" in breaks
    def section(key, label, bullet="✱"):
        nonlocal start_group
        items = doc.get(key, [])
        if not items:
            return
        h = _para(body, before=10, after=2)
        if start_group or key in breaks:
            h.paragraph_format.page_break_before = True
        start_group = False
        h.paragraph_format.keep_with_next = True   # don't orphan the header
        _run(h, label, bold=True, underline=True, size=10.5)
        for it in items:
            p = body.add_paragraph()
            U.no_space(p, after=1, line=1.0)
            p.paragraph_format.left_indent = Inches(0.3)
            p.paragraph_format.first_line_indent = Inches(-0.2)
            p.paragraph_format.right_indent = RIGHT_INDENT
            _run(p, f"{bullet}  ", size=9.5)
            _run(p, it, size=9.5)

    section("notes", "Notes:")
    section("warranties", "Warranties:")
    section("exclusions", "Exclusions:")


# ----------------------------------------------------------------------------
# entry point
# ----------------------------------------------------------------------------
def build_proposal(doc, out_path):
    import formatting_profiles
    profile = formatting_profiles.validate(doc.get("formatting_profile", "standard"))
    document = Document()
    # base style
    normal = document.styles["Normal"]
    normal.font.name = SERIF
    normal.font.size = Pt(10)

    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.left_margin = Inches(0.45)
    section.right_margin = Inches(0.45)
    section.top_margin = Inches(2.7)      # must exceed header height so the band
    section.bottom_margin = Inches(2.3)   # lands here; footer block + logo room below
    section.header_distance = Inches(0.3)
    section.footer_distance = Inches(0.3)
    U.set_page_border(section)

    section.different_first_page_header_footer = True
    for first_page in (True, False):
        _build_header(section, doc["header"], first_page=first_page)
        _build_footer(section, doc["header"], total=doc.get("total"),
                      first_page=first_page)
    render_body(document, doc)

    formatting_profiles.apply(document, profile)

    document.save(out_path)
    return out_path
