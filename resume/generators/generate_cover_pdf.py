#!/usr/bin/env python3
"""
Plain UTF-8 text or Markdown-derived letter -> ATS-friendly PDF (Helvetica).

Double newlines separate paragraphs; single newlines preserved inside paragraphs.
Uses the same margins and ASCII normalization as generate_ats_pdf.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from generate_ats_pdf import (
    BODY_PT,
    FONT,
    LINE_HEIGHT,
    PAGE_MARGIN_MM,
    ResumePDF,
    _ascii_safe,
    _wrap_lines,
)


def cover_text_to_pdf(text: str, dest: Path) -> None:
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise ValueError("Empty cover letter text")

    paragraphs: list[str] = []
    for block in re.split(r"\n\s*\n+", text):
        b = "\n".join(line.rstrip() for line in block.split("\n")).strip()
        if b:
            paragraphs.append(b)

    pdf = ResumePDF()
    pdf.add_page()
    pdf.set_font(FONT, "", BODY_PT)
    pdf.set_text_color(20, 20, 20)
    inner_w = pdf.w - 2 * PAGE_MARGIN_MM
    max_chars = max(30, int(inner_w / 2.2))

    for para in paragraphs:
        for raw_line in para.split("\n"):
            line = _ascii_safe(raw_line.strip())
            if not line:
                pdf.ln(LINE_HEIGHT * 0.5)
                continue
            for wl in _wrap_lines(line, max_chars):
                pdf.multi_cell(
                    0,
                    LINE_HEIGHT,
                    wl,
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
        pdf.ln(LINE_HEIGHT * 1.4)

    dest.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(dest))


def main() -> int:
    p = argparse.ArgumentParser(description="Cover letter markdown/text -> ATS-friendly PDF")
    p.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Cover letter (.md or .txt)",
    )
    p.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output PDF path",
    )
    args = p.parse_args()
    inp = Path(args.input)
    if not inp.is_file():
        print(f"Missing input: {inp}", file=sys.stderr)
        return 1
    cover_text_to_pdf(inp.read_text(encoding="utf-8"), Path(args.out))
    print(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
