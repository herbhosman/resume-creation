#!/usr/bin/env python3
"""Cover letter text -> Teal-style PDF (Poppins, bullet contact line)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from generate_ats_pdf import _wrap_lines
from generate_teal_pdf import (
    BODY_PT,
    FONT,
    LINE_HEIGHT,
    NAME_CELL_H,
    NAME_PT,
    PAGE_MARGIN_LR,
    PAGE_MARGIN_TOP,
    TEXT_MUTED,
    TealPDF,
    _contact_line,
    _teal_safe,
    draw_header_bar,
)


def _parse_cover_letter(text: str) -> tuple[dict, list[str]]:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").strip().split("\n")]
    basics: dict = {"name": "", "phone": "", "email": "", "location": {}, "profiles": []}
    body_start = 0

    if lines:
        basics["name"] = lines[0].strip()
        body_start = 1

    contact_idx = None
    for i in range(1, min(6, len(lines))):
        if "@" in lines[i] or re.search(r"\d{3}-\d{3}-\d{4}", lines[i]):
            contact_idx = i
            break

    if contact_idx is not None:
        contact_line = lines[contact_idx]
        parts = [p.strip() for p in re.split(r"\s*[|•]\s*", contact_line)]
        for part in parts:
            if re.search(r"\d{3}-\d{3}-\d{4}", part):
                basics["phone"] = part
            elif "@" in part:
                basics["email"] = part
            elif "linkedin" in part:
                basics["profiles"] = [{"url": part if part.startswith("http") else f"https://{part}"}]
            elif part:
                if "," in part:
                    city, _, region = part.partition(",")
                    basics["location"] = {"city": city.strip(), "region": region.strip()}
                else:
                    basics["location"] = {"city": part}
        body_start = contact_idx + 1

    while body_start < len(lines) and not lines[body_start].strip():
        body_start += 1

    paragraphs: list[str] = []
    buf: list[str] = []
    for line in lines[body_start:]:
        if not line.strip():
            if buf:
                paragraphs.append("\n".join(buf))
                buf = []
        else:
            buf.append(line.strip())
    if buf:
        paragraphs.append("\n".join(buf))

    return basics, paragraphs


def build_teal_cover_pdf(text: str, dest: Path) -> None:
    basics, paragraphs = _parse_cover_letter(text)
    pdf = TealPDF()
    pdf.add_page()
    draw_header_bar(pdf)

    name = _teal_safe(str(basics.get("name") or ""))
    pdf.set_xy(PAGE_MARGIN_LR, PAGE_MARGIN_TOP)
    pdf.set_font(FONT, "B", NAME_PT)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, NAME_CELL_H, name, new_x="LMARGIN", new_y="NEXT")

    contact = _contact_line(basics)
    if contact:
        pdf.ln(2)
        pdf.set_font(FONT, "", BODY_PT)
        pdf.set_text_color(*TEXT_MUTED)
        pdf.multi_cell(0, LINE_HEIGHT, _teal_safe(contact), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(12)
    pdf.set_font(FONT, "", BODY_PT)
    pdf.set_text_color(20, 20, 20)
    inner_w = pdf.w - 2 * PAGE_MARGIN_LR
    max_chars = max(30, int(inner_w / 1.85))

    for para in paragraphs:
        if para.startswith("Sincerely"):
            for line in para.split("\n"):
                pdf.multi_cell(0, LINE_HEIGHT, _teal_safe(line), new_x="LMARGIN", new_y="NEXT")
        else:
            text = _teal_safe(para.replace("\n", " "))
            for wl in _wrap_lines(text, max_chars):
                pdf.multi_cell(0, LINE_HEIGHT, wl, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(7.5)

    dest.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(dest))


def main() -> int:
    p = argparse.ArgumentParser(description="Cover letter -> Teal-style PDF")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    inp = Path(args.input)
    if not inp.is_file():
        print(f"Missing input: {inp}", file=sys.stderr)
        return 1
    build_teal_cover_pdf(inp.read_text(encoding="utf-8"), Path(args.out))
    print(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
