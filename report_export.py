"""
report_export.py
-----------------
Bonus feature: renders the Synthesizer's markdown report as a downloadable
PDF, giving the app PDF-in / PDF-out symmetry — you upload a resume PDF and
can leave with a polished report PDF, not just a wall of markdown.

Kept deliberately simple: markdown -> HTML (via the `markdown` library) ->
PDF (via fpdf2's basic HTML renderer). This won't reproduce every possible
markdown construct pixel-perfectly, but it handles exactly what the
Synthesizer Agent is prompted to produce (headings, bullet/numbered lists,
bold/italic, paragraphs) cleanly and reliably.
"""

import markdown
from fpdf import FPDF
from fpdf.enums import XPos, YPos

# fpdf2's core "Helvetica" font only supports latin-1. LLM output routinely
# uses "smart" Unicode punctuation (em-dashes, curly quotes, ellipses) that
# would otherwise crash PDF generation entirely. Rather than bundling a full
# Unicode TTF font (bigger deploy footprint, another asset to ship), map the
# common cases to their plain-ASCII equivalents and safely drop anything else.
_UNICODE_REPLACEMENTS = {
    "\u2014": " - ",  # em dash —
    "\u2013": "-",  # en dash –
    "\u2018": "'",
    "\u2019": "'",  # curly single quotes
    "\u201c": '"',
    "\u201d": '"',  # curly double quotes
    "\u2026": "...",  # ellipsis
    "\u2022": "-",  # bullet •
}


def _sanitize_for_pdf(text: str) -> str:
    for bad, good in _UNICODE_REPLACEMENTS.items():
        text = text.replace(bad, good)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def markdown_to_pdf(report_markdown: str, candidate_name: str = "", target_role: str = "", score=None) -> bytes:
    report_markdown = _sanitize_for_pdf(report_markdown)
    html = markdown.markdown(report_markdown, extensions=["extra"])

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, "Resume Analysis Report", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    subtitle_bits = [_sanitize_for_pdf(b) for b in [candidate_name, target_role] if b]
    if score is not None:
        subtitle_bits.append(f"Score: {score}/10")
    if subtitle_bits:
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(90, 90, 90)
        pdf.cell(0, 8, "  |  ".join(subtitle_bits), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_text_color(0, 0, 0)

    pdf.ln(4)
    pdf.set_font("Helvetica", size=11)
    pdf.write_html(html)

    return bytes(pdf.output())
