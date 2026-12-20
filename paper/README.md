# paper/

Manuscript work for the Korean pseudonymization study. **Kept on its own branch; not
merged into `main`.** If one journal rejects it, `paper/core/` is reused and a new
journal folder (like `paper/eswa/`) is added.

| Path | Content |
|---|---|
| `core/outline.md` | Journal-neutral outline: RQs, contributions tied to results, section claims with number sources, tables/figures, threats to validity, reviewer-attack matrix, gaps |
| `core/references.md` | Reference list with verification status |
| `eswa/format_and_declarations.md` | ESWA scope framing, format limits (unverified), declarations, anonymization checklist, desk-reject risk |
| `eswa/manuscript.md` | Full blinded manuscript source (Markdown) |
| `eswa/title_page.md` | Title page with author details and declarations (not blinded) |
| `eswa/highlights.md` | Highlights |
| `eswa/cover_letter.md` | Cover letter draft |
| `eswa/build_docx.py` | Builds the Word files in `eswa/out/` |
| `outline_summary_ko.md` | Korean summary for the author |

No AI Hub text appears anywhere in `paper/`; only aggregates from `artifacts/` and
`reports/` are used.
