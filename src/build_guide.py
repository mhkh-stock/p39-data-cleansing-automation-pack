"""P39 — render docs/pipeline_guide.md as docs/pipeline_guide.pdf.

A small Markdown-to-PDF renderer: headings, paragraphs, bullet
lists, fenced code blocks and pipe tables. No external Markdown
dependency — the guide is written to this renderer's subset, and
the checks verify the PDF exists with the right page count.
Run:  python3 src/build_guide.py   (after docs/pipeline_guide.md)
"""
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
BLUE = colors.HexColor("#1F3864")
GREY = colors.HexColor("#555555")

H1 = ParagraphStyle("h1", fontSize=16, leading=20, textColor=BLUE,
                    spaceBefore=2 * mm, spaceAfter=3 * mm,
                    fontName="Helvetica-Bold")
H2 = ParagraphStyle("h2", fontSize=12, leading=15, textColor=BLUE,
                    spaceBefore=4 * mm, spaceAfter=2 * mm,
                    fontName="Helvetica-Bold")
BODY = ParagraphStyle("body", fontSize=10, leading=14, spaceAfter=2 * mm)
CODE = ParagraphStyle("code", fontSize=8.5, leading=11,
                      fontName="Courier", textColor=colors.HexColor("#222222"))
CELL = ParagraphStyle("cell", fontSize=8.5, leading=11)
CELLH = ParagraphStyle("cellh", fontSize=8.5, leading=11,
                       fontName="Helvetica-Bold", textColor=colors.white)


def inline(text):
    """A little inline markup: `code`, **bold**, *italic*."""
    text = re.sub(r"`([^`]+)`", r'<font face="Courier">\1</font>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", text)
    return text


def main():
    md = (ROOT / "docs" / "pipeline_guide.md").read_text().splitlines()
    doc = SimpleDocTemplate(
        str(ROOT / "docs" / "pipeline_guide.pdf"), pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="P39 — Pipeline guide (SAMPLE)", author="Muhammad Hashir")
    story = []
    i = 0
    while i < len(md):
        line = md[i]
        if line.startswith("```"):
            block = []
            i += 1
            while i < len(md) and not md[i].startswith("```"):
                block.append(md[i])
                i += 1
            story.append(Preformatted("\n".join(block), CODE))
            story.append(Spacer(1, 2 * mm))
        elif line.startswith("|") and i + 1 < len(md) \
                and md[i + 1].strip().startswith("|-"):
            headers = [c.strip() for c in line.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(md) and md[i].startswith("|"):
                rows.append([c.strip() for c in
                             md[i].strip().strip("|").split("|")])
                i += 1
            data = [[Paragraph(inline(h), CELLH) for h in headers]]
            for r in rows:
                data.append([Paragraph(inline(c), CELL) for c in r])
            ncols = len(headers)
            widths = [170 * mm / ncols] * ncols
            t = Table(data, colWidths=widths, repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), BLUE),
                ("GRID", (0, 0), (-1, -1), 0.4,
                 colors.HexColor("#9BB0D0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t)
            story.append(Spacer(1, 2 * mm))
            continue
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), H1))
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), H2))
        elif line.startswith("- ") or line.startswith("1. "):
            story.append(Paragraph("• " + inline(line[2:]), BODY))
        elif line.strip():
            story.append(Paragraph(inline(line), BODY))
        i += 1
    doc.build(story)
    print("wrote docs/pipeline_guide.pdf")


if __name__ == "__main__":
    main()
