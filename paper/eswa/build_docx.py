"""Build the submission Word files into paper/eswa/out/.

    python paper/eswa/build_docx.py

Needs pandoc and python-docx. Produces:
  manuscript_blinded.docx  (no author information; line and page numbers)
  title_page.docx, highlights.docx, cover_letter.docx
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)


def _fix_tables(text: str) -> str:
    """Give pipe-table columns widths proportional to their content and drop code
    marks inside tables, so Word does not squeeze long labels into narrow columns."""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= set("-: "):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i].replace("`", ""))
                i += 1
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in block]
            sep = rows[1]
            body = [r for k, r in enumerate(rows) if k != 1]
            ncol = len(sep)
            width = []
            for c in range(ncol):
                longest = max(len(r[c]) if c < len(r) else 0 for r in body)
                width.append(min(max(longest, 10), 28))
            new_sep = []
            for c, cell in enumerate(sep):
                left = cell.startswith(":")
                right = cell.endswith(":")
                dashes = "-" * width[c]
                new_sep.append((":" if left else "") + dashes + (":" if right else ""))
            block[1] = "| " + " | ".join(new_sep) + " |"
            out.extend(block)
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out) + "\n"


def pandoc(src: str, dst: Path) -> None:
    tmp = OUT / ("_" + src)
    tmp.write_text(_fix_tables((HERE / src).read_text(encoding="utf-8")), encoding="utf-8")
    subprocess.run(
        ["pandoc", str(tmp), "-f", "markdown", "-t", "docx",
         "--columns", "60", "--resource-path", str(HERE), "-o", str(dst)],
        check=True,
    )
    tmp.unlink()


def add_page_number(section) -> None:
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def style(path: Path, line_numbers: bool, double: bool) -> None:
    doc = Document(str(path))
    for name in ("Normal", "Body Text", "First Paragraph", "Compact"):
        if name in [s.name for s in doc.styles]:
            st = doc.styles[name]
            st.font.name = "Times New Roman"
            st.font.size = Pt(12)
            st.element.rPr.rFonts.set(qn("w:eastAsia"), "Batang")
            if double and name != "Compact":
                st.paragraph_format.line_spacing = 2.0
    for st in doc.styles:
        if st.name.startswith("Heading") or st.name == "Title":
            st.font.name = "Times New Roman"
    for section in doc.sections:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        if line_numbers:
            ln = OxmlElement("w:lnNumType")
            ln.set(qn("w:countBy"), "1")
            ln.set(qn("w:restart"), "continuous")
            section._sectPr.append(ln)
        add_page_number(section)
    # tables: full text width, columns proportional to their longest word/line
    text_width = Mm(160)
    for table in doc.tables:
        ncol = len(table.columns)
        weights = []
        for c in range(ncol):
            header = table.rows[0].cells[c].text
            body = [row.cells[c].text for row in table.rows[1:]]
            body_len = max((min(len(t), 30) for t in body), default=0)
            head_word = max((len(w) for w in header.split()), default=0)
            weights.append(max(body_len, head_word) + 5)
        total = sum(weights)
        tbl_pr = table._tbl.tblPr
        for el in tbl_pr.findall(qn("w:tblW")):
            tbl_pr.remove(el)
        tbl_w = OxmlElement("w:tblW")
        tbl_w.set(qn("w:w"), "5000")
        tbl_w.set(qn("w:type"), "pct")
        tbl_pr.append(tbl_w)
        grid = table._tbl.tblGrid
        for c, gc in enumerate(grid.findall(qn("w:gridCol"))):
            gc.set(qn("w:w"), str(int(text_width.twips * weights[c] / total)))
        for row in table.rows:
            for c, cell in enumerate(row.cells):
                cell.width = int(text_width * weights[c] / total)
    for table in doc.tables:
        table.style = doc.styles["Table"] if "Table" in [s.name for s in doc.styles] else table.style
        for row in table.rows:
            for cell in row.cells:
                for par in cell.paragraphs:
                    par.paragraph_format.line_spacing = 1.0
                    for run in par.runs:
                        run.font.size = Pt(9)
    core = doc.core_properties
    core.author = ""
    core.last_modified_by = ""
    core.comments = ""
    doc.save(str(path))


def main() -> None:
    targets = [
        ("manuscript.md", "manuscript_blinded.docx", True, True),
        ("title_page.md", "title_page.docx", False, False),
        ("highlights.md", "highlights.docx", False, False),
        ("cover_letter.md", "cover_letter.docx", False, False),
    ]
    for src, dst, lines, double in targets:
        path = OUT / dst
        pandoc(src, path)
        style(path, lines, double)
        print("wrote", path.relative_to(HERE.parents[1]))


if __name__ == "__main__":
    main()
