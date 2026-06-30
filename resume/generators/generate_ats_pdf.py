#!/usr/bin/env python3
"""
Build an ATS-friendly PDF from a JSON Resume file (jsonresume.org schema).

Single column, standard fonts, real text (not outlines), simple section headings.
Use for Teal and similar tools: import the PDF, then adjust styling in Teal.

Examples:
  python generate_ats_pdf.py
  python generate_ats_pdf.py --json resume/job-exports/acme-staff-engineer/resume.json \\
      --out resume/job-exports/acme-staff-engineer/resume-ats.pdf
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from fpdf import FPDF

# Layout tuned for ATS parsers: generous margins, single column, no tables.
PAGE_MARGIN_MM = 18
LINE_HEIGHT = 5.2
BODY_PT = 10
HEADER_PT = 11
NAME_PT = 15
SECTION_PT = 11

# Core PDF fonts (no external TTF) parse reliably for ATS / Teal.
FONT = "Helvetica"


def _ascii_safe(s: str) -> str:
    """Keep PDF core-font safe text for maximum parser compatibility."""
    return (
        s.replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "-")
        .replace("\u00b7", "")
    )


def _month_year(s: str | None) -> str:
    if not s or not str(s).strip():
        return "Present"
    s = str(s).strip()
    m = re.match(r"^(\d{4})-(\d{2})", s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        month_names = (
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        )
        return f"{month_names[mo - 1]} {y}"
    return s


def _wrap_lines(text: str, max_chars: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for w in words:
        add = len(w) if not cur else 1 + len(w)
        if cur_len + add > max_chars and cur:
            lines.append(" ".join(cur))
            cur = [w]
            cur_len = len(w)
        else:
            cur.append(w)
            cur_len += add
    if cur:
        lines.append(" ".join(cur))
    return lines


class ResumePDF(FPDF):
    def __init__(self) -> None:
        super().__init__()
        self.set_auto_page_break(auto=True, margin=PAGE_MARGIN_MM)
        self.set_margins(PAGE_MARGIN_MM, PAGE_MARGIN_MM, PAGE_MARGIN_MM)


def _section(pdf: ResumePDF, title: str) -> None:
    pdf.ln(3)
    pdf.set_font(FONT, "B", SECTION_PT)
    pdf.set_text_color(0, 0, 0)
    pdf.multi_cell(0, LINE_HEIGHT + 1, title.upper(), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


def _body(pdf: ResumePDF, text: str) -> None:
    text = _ascii_safe(text)
    pdf.set_font(FONT, "", BODY_PT)
    pdf.set_text_color(20, 20, 20)
    inner_w = pdf.w - 2 * PAGE_MARGIN_MM
    max_chars = max(30, int(inner_w / 2.2))
    for line in _wrap_lines(text, max_chars):
        pdf.multi_cell(0, LINE_HEIGHT, line, new_x="LMARGIN", new_y="NEXT")


def build_pdf(data: dict, dest: Path) -> None:
    pdf = ResumePDF()
    pdf.add_page()

    basics = data.get("basics") or {}
    name = _ascii_safe(str(basics.get("name") or ""))
    label = _ascii_safe(str(basics.get("label") or ""))
    pdf.set_font(FONT, "B", NAME_PT)
    pdf.cell(0, 8, name, new_x="LMARGIN", new_y="NEXT")
    if label:
        pdf.set_font(FONT, "B", HEADER_PT)
        pdf.cell(0, LINE_HEIGHT, label, new_x="LMARGIN", new_y="NEXT")

    parts: list[str] = []
    loc = basics.get("location") or {}
    city, region = loc.get("city"), loc.get("region")
    if city or region:
        parts.append(", ".join(x for x in (city, region) if x))
    if basics.get("phone"):
        parts.append(str(basics["phone"]))
    if basics.get("email"):
        parts.append(str(basics["email"]))
    for prof in basics.get("profiles") or []:
        if prof.get("url"):
            parts.append(str(prof["url"]))

    pdf.set_font(FONT, "", BODY_PT - 1)
    pdf.set_text_color(40, 40, 40)
    contact = " | ".join(parts)
    if contact:
        inner_w = pdf.w - 2 * PAGE_MARGIN_MM
        mc = max(30, int(inner_w / 2.35))
        for line in _wrap_lines(contact, mc):
            pdf.multi_cell(0, LINE_HEIGHT - 0.3, line, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(2)
    summary = basics.get("summary")
    if summary:
        _body(pdf, str(summary))
        pdf.ln(2)

    work = data.get("work") or []
    if work:
        _section(pdf, "Professional experience")
        for job in work:
            company = _ascii_safe(str(job.get("company") or ""))
            position = _ascii_safe(str(job.get("position") or ""))
            location = _ascii_safe(str(job.get("location") or ""))
            sd = _month_year(job.get("startDate"))
            ed = _month_year(job.get("endDate")) if job.get("endDate") else "Present"

            headline = f"{company} - {position}"
            sub = f"{location}  |  {sd} - {ed}"

            pdf.set_font(FONT, "B", BODY_PT + 0.5)
            pdf.multi_cell(0, LINE_HEIGHT, headline, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font(FONT, "", BODY_PT - 0.5)
            pdf.set_text_color(55, 55, 55)
            pdf.multi_cell(0, LINE_HEIGHT - 0.5, sub, new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(20, 20, 20)

            summ = job.get("summary")
            if summ:
                pdf.set_font(FONT, "", BODY_PT)
                _body(pdf, str(summ))
            for hl in job.get("highlights") or []:
                bullet = "- " + _ascii_safe(str(hl).strip())
                pdf.set_font(FONT, "", BODY_PT)
                inner_w = pdf.w - 2 * PAGE_MARGIN_MM - 4
                pdf.set_x(PAGE_MARGIN_MM + 3)
                pdf.multi_cell(inner_w, LINE_HEIGHT, bullet, new_x="LMARGIN", new_y="NEXT")
                pdf.set_x(PAGE_MARGIN_MM)
            pdf.ln(1.5)

    edu = data.get("education") or []
    if edu:
        _section(pdf, "Education")
        for e in edu:
            inst = _ascii_safe(str(e.get("institution") or ""))
            study = _ascii_safe(str(e.get("studyType") or ""))
            area = _ascii_safe(str(e.get("area") or ""))
            line1 = ", ".join(x for x in (study, area) if x)
            if line1:
                line1 = f"{line1}, {inst}" if inst else line1
            else:
                line1 = inst
            pdf.set_font(FONT, "B", BODY_PT)
            pdf.multi_cell(0, LINE_HEIGHT, line1.strip(), new_x="LMARGIN", new_y="NEXT")
            rn = ""
            if e.get("endDate"):
                rn = _month_year(e.get("endDate"))
            elif e.get("startDate"):
                rn = _month_year(e.get("startDate"))
            if rn:
                pdf.set_font(FONT, "", BODY_PT - 0.5)
                pdf.multi_cell(
                    0,
                    LINE_HEIGHT - 0.5,
                    rn,
                    new_x="LMARGIN",
                    new_y="NEXT",
                )

    certs = data.get("certificates") or data.get("certifications") or []
    if certs:
        _section(pdf, "Certifications")
        for c in certs:
            line = _ascii_safe(str(c.get("name") or ""))
            issuer = c.get("issuer")
            if issuer:
                line = (
                    _ascii_safe(f"{line} ({issuer})" if line else str(issuer))
                )
            if line:
                pdf.set_font(FONT, "", BODY_PT)
                pdf.multi_cell(
                    0,
                    LINE_HEIGHT,
                    "- " + line,
                    new_x="LMARGIN",
                    new_y="NEXT",
                )

    skills = data.get("skills") or []
    if skills:
        _section(pdf, "Skills")
        for grp in skills:
            gname = _ascii_safe(str(grp.get("name") or ""))
            kws = grp.get("keywords") or []
            if gname:
                pdf.set_font(FONT, "B", BODY_PT)
                pdf.multi_cell(0, LINE_HEIGHT, gname + ":", new_x="LMARGIN", new_y="NEXT")
            if kws:
                pdf.set_font(FONT, "", BODY_PT)
                _body(pdf, ", ".join(str(k).strip() for k in kws if str(k).strip()))
            pdf.ln(1)

    dest.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(dest))


def main() -> int:
    root = Path(__file__).resolve().parent
    resume_root = root / "resume"
    p = argparse.ArgumentParser(description="JSON Resume -> ATS-friendly PDF")
    p.add_argument(
        "--json",
        type=Path,
        default=resume_root / "resume.json",
        help="Path to resume JSON",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=resume_root / "resume-ats.pdf",
        help="Output PDF path",
    )
    args = p.parse_args()
    jp = Path(args.json)
    if not jp.is_file():
        print(f"Missing JSON: {jp}", file=sys.stderr)
        return 1
    data = json.loads(jp.read_text(encoding="utf-8"))
    out = Path(args.out)
    build_pdf(data, out)
    print(out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
