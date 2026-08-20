#!/usr/bin/env python3
"""
JSON Resume -> Teal-style PDF (Poppins, two-column summary sidebar).

Layout calibrated against Teal exports (US Letter 8.5x11, 2026).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from fpdf import FPDF

from generate_ats_pdf import _wrap_lines

FONT_DIR = Path(__file__).resolve().parents[2] / "fonts"
FONT = "Poppins"

ACCENT_RED = (232, 49, 49)
ACCENT_MUSTARD = (198, 156, 47)
TEXT_DARK = (20, 20, 20)
TEXT_MUTED = (40, 40, 40)

# Measured from Teal export (Poppins, US Letter 8.5x11): 54pt side margins.
PAGE_MARGIN_LR = 19.05
PAGE_MARGIN_TOP = 29.0
PAGE_MARGIN_BOTTOM = 14.922
PAGE2_MARGIN_TOP = 19.68
HEADER_BAR_TOP = 19.05
HEADER_BAR_H = 1.587
LINE_HEIGHT = 4.233
BODY_PT = 10
NAME_PT = 22
NAME_CELL_H = 7.76
SECTION_PT = 10
LEFT_COL_W = 133.5
RIGHT_COL_X = 152.4
RIGHT_COL_W = 44.45
SKILLS_CONTENT_OFFSET = 7.7
SKILLS_LINE_HEIGHT = 4.0
SKILLS_GROUP_GAP = 1.41
EDUCATION_CONTENT_OFFSET = 7.66
EDUCATION_AFTER_SKILLS_GAP = 8.0
EDU_LINE_TIGHT = 3.46
EDU_LINE_LOOSE = 5.01
CONTACT_SEP = "\u2022"
META_SEP = "\u2022"
BULLET = "\u2022"
# Teal left-column leading (measured from export).
JOB_SECTION_LH = 5.29
BULLET_INTRA_LH = 4.69
BULLET_INTER_GAP = 1.2
BULLET_FIRST_GAP = 0.6
JOB_END_GAP = 3.57
BULLET_FIRST_INDENT = 2.1
BULLET_CONT_INDENT = 5.5
CERT_ENTRY_GAP = 2.4


def _teal_safe(s: str) -> str:
    return (
        s.replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u00b7", BULLET)
    )


def _month_year_slash(s: str | None, present: bool = False) -> str:
    if present or not s or not str(s).strip():
        return "Present"
    m = re.match(r"^(\d{4})-(\d{2})", str(s).strip())
    if m:
        return f"{int(m.group(2)):02d}/{m.group(1)}"
    return str(s)


def _contact_line(basics: dict) -> str:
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
        url = str(prof.get("url") or "")
        if "linkedin.com" in url:
            parts.append(url.replace("https://", "").replace("http://", ""))
        elif url:
            parts.append(url)
    return f" {CONTACT_SEP} ".join(parts)


class TealPDF(FPDF):
    def __init__(self) -> None:
        super().__init__(format="letter")
        self.add_font(FONT, "", str(FONT_DIR / "Poppins-Light.ttf"))
        self.add_font(FONT, "B", str(FONT_DIR / "Poppins-SemiBold.ttf"))
        self.set_auto_page_break(auto=False, margin=PAGE_MARGIN_BOTTOM)
        self.set_margins(PAGE_MARGIN_LR, PAGE_MARGIN_TOP, PAGE_MARGIN_LR)


def parse_accent(name: str) -> tuple[int, int, int]:
    key = name.strip().lower()
    if key in ("red", "teal"):
        return ACCENT_RED
    if key in ("mustard", "gold"):
        return ACCENT_MUSTARD
    raise ValueError(f"Unknown accent {name!r}; use red or mustard")


def draw_header_bar(pdf: TealPDF, accent: tuple[int, int, int]) -> None:
    pdf.set_fill_color(*accent)
    pdf.rect(
        PAGE_MARGIN_LR,
        HEADER_BAR_TOP,
        pdf.w - 2 * PAGE_MARGIN_LR,
        HEADER_BAR_H,
        style="F",
    )


def _page_bottom(pdf: TealPDF) -> float:
    return pdf.h - PAGE_MARGIN_BOTTOM


def _page_top(pdf: TealPDF) -> float:
    return PAGE2_MARGIN_TOP if pdf.page_no() > 1 else PAGE_MARGIN_TOP


def _ensure_space(pdf: TealPDF, x: float, lh: float = LINE_HEIGHT) -> None:
    if pdf.get_y() + lh > _page_bottom(pdf):
        pdf.add_page()
        pdf.set_xy(x, _page_top(pdf))


def _write_at(
    pdf: TealPDF,
    x: float,
    y: float,
    w: float,
    text: str,
    *,
    bold: bool = False,
    size: float = BODY_PT,
    lh: float = LINE_HEIGHT,
    color: tuple[int, int, int] = TEXT_DARK,
    align: str = "L",
) -> float:
    pdf.set_font(FONT, "B" if bold else "", size)
    pdf.set_text_color(*color)
    pdf.set_xy(x, y)
    pdf.multi_cell(w, lh, _teal_safe(text), align=align, new_x="LEFT", new_y="NEXT")
    return pdf.get_y()


def _wrap_col(text: str, w: float, *, narrow: bool = False) -> list[str]:
    divisor = 1.85 if narrow else 2.05
    max_chars = max(12, int(w / divisor))
    return _wrap_lines(_teal_safe(text), max_chars)


def _render_skills_column(
    pdf: TealPDF,
    skills: list,
    x: float,
    w: float,
    y: float,
) -> float:
    for grp in skills:
        gname = _teal_safe(str(grp.get("name") or ""))
        kws = sorted(
            (_teal_safe(str(k).strip()) for k in (grp.get("keywords") or []) if str(k).strip()),
            key=str.lower,
        )
        if gname:
            y = _write_at(pdf, x, y, w, f"{gname}:", bold=True, lh=SKILLS_LINE_HEIGHT)
        if kws:
            y = _write_at(pdf, x, y, w, ", ".join(kws), lh=SKILLS_LINE_HEIGHT)
        y += SKILLS_GROUP_GAP
    return y


def _render_education_column(pdf: TealPDF, education: list, x: float, w: float, y: float) -> float:
    for e in education:
        study = _teal_safe(str(e.get("studyType") or ""))
        area = _teal_safe(str(e.get("area") or ""))
        inst = _teal_safe(str(e.get("institution") or ""))
        loc = _teal_safe(str(e.get("location") or ""))

        if study and area and " " in area:
            first, rest = area.split(" ", 1)
            y = _write_at(pdf, x, y, w, f"{study}, {first}", bold=True, lh=EDU_LINE_TIGHT)
            y = _write_at(pdf, x, y, w, rest, bold=True, lh=EDU_LINE_TIGHT)
        else:
            line1 = ", ".join(part for part in (study, area) if part)
            if line1:
                y = _write_at(pdf, x, y, w, line1, bold=True, lh=EDU_LINE_TIGHT)

        if inst:
            y += EDU_LINE_LOOSE - EDU_LINE_TIGHT
            y = _write_at(pdf, x, y, w, inst, lh=EDU_LINE_TIGHT)
        if loc:
            y = _write_at(pdf, x, y, w, loc, lh=LINE_HEIGHT)
        end = _month_year_slash(e.get("endDate")) if e.get("endDate") else ""
        if end and end != "Present":
            y = _write_at(pdf, x, y, w, end, lh=LINE_HEIGHT)
    return y


def _estimate_job_height(job: dict, w: float, *, include_summary: bool) -> float:
    meta_parts = [
        p
        for p in (
            _teal_safe(str(job.get("company") or "")),
            _teal_safe(str(job.get("location") or "")),
            f"{_month_year_slash(job.get('startDate'))} - {_month_year_slash(job.get('endDate'), present=not job.get('endDate'))}",
        )
        if p
    ]
    h = JOB_SECTION_LH * max(1, len(_wrap_col(f" {META_SEP} ".join(meta_parts), w)))
    if job.get("position"):
        h += JOB_SECTION_LH
    if include_summary and job.get("summary"):
        h += JOB_SECTION_LH * len(_wrap_col(str(job["summary"]), w))
    highlights = job.get("highlights") or []
    if highlights:
        h += BULLET_FIRST_GAP
    for i, hl in enumerate(highlights):
        if i > 0:
            h += BULLET_INTER_GAP
        lines = _wrap_col(f"{BULLET} {_teal_safe(str(hl).strip())}", w - BULLET_CONT_INDENT)
        h += len(lines) * BULLET_INTRA_LH
    h += JOB_END_GAP
    return h


def _fit_page1_job_count(work: list, start_y: float, page_bottom: float, col_w: float) -> int:
    if not work:
        return 0
    available = page_bottom - start_y
    used = 0.0
    count = 0
    for job in work:
        h = _estimate_job_height(job, col_w, include_summary=True)
        if count == 0 or used + h <= available:
            used += h
            count += 1
        else:
            break
    return count


def _render_job(
    pdf: TealPDF,
    job: dict,
    x: float,
    w: float,
    *,
    include_summary: bool = True,
) -> None:
    company = _teal_safe(str(job.get("company") or ""))
    position = _teal_safe(str(job.get("position") or ""))
    location = _teal_safe(str(job.get("location") or ""))
    sd = _month_year_slash(job.get("startDate"))
    ed = _month_year_slash(job.get("endDate"), present=not job.get("endDate"))
    meta_parts = [p for p in (company, location, f"{sd} - {ed}") if p]

    _ensure_space(pdf, x)
    _col_cell(pdf, x, w, f" {META_SEP} ".join(meta_parts), bold=True, lh=JOB_SECTION_LH)

    if position:
        _col_cell(pdf, x, w, position, bold=True, lh=JOB_SECTION_LH)

    if include_summary and job.get("summary"):
        for line in _wrap_col(str(job["summary"]), w):
            _col_cell(pdf, x, w, line, lh=JOB_SECTION_LH)

    highlights = job.get("highlights") or []
    for i, hl in enumerate(highlights):
        if i == 0:
            pdf.ln(BULLET_FIRST_GAP)
        else:
            pdf.ln(BULLET_INTER_GAP)
        lines = _wrap_col(f"{BULLET} {_teal_safe(str(hl).strip())}", w - BULLET_CONT_INDENT)
        for j, line in enumerate(lines):
            _ensure_space(pdf, x, BULLET_INTRA_LH)
            indent = BULLET_FIRST_INDENT if j == 0 else BULLET_CONT_INDENT
            pdf.set_font(FONT, "", BODY_PT)
            pdf.set_text_color(*TEXT_DARK)
            pdf.set_x(x + indent)
            pdf.multi_cell(
                w - indent,
                BULLET_INTRA_LH,
                line,
                align="L",
                new_x="LEFT",
                new_y="NEXT",
            )
    pdf.ln(JOB_END_GAP)


def _col_cell(
    pdf: TealPDF,
    x: float,
    w: float,
    text: str,
    *,
    bold: bool = False,
    size: float = BODY_PT,
    lh: float = LINE_HEIGHT,
    color: tuple[int, int, int] = TEXT_DARK,
) -> None:
    _ensure_space(pdf, x, lh)
    pdf.set_font(FONT, "B" if bold else "", size)
    pdf.set_text_color(*color)
    pdf.set_x(x)
    pdf.multi_cell(w, lh, _teal_safe(text), align="L", new_x="LEFT", new_y="NEXT")


def build_teal_pdf(
    data: dict,
    dest: Path,
    *,
    accent: tuple[int, int, int] = ACCENT_MUSTARD,
) -> None:
    pdf = TealPDF()
    pdf.add_page()
    draw_header_bar(pdf, accent)

    basics = data.get("basics") or {}
    left_x = PAGE_MARGIN_LR
    name = _teal_safe(str(basics.get("name") or ""))
    label = _teal_safe(str(basics.get("label") or ""))

    pdf.set_xy(left_x, PAGE_MARGIN_TOP)
    pdf.set_font(FONT, "B", NAME_PT)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, NAME_CELL_H, name, new_x="LMARGIN", new_y="NEXT")

    contact = _contact_line(basics)
    if contact:
        pdf.ln(2)
        pdf.set_font(FONT, "", BODY_PT)
        pdf.set_text_color(*TEXT_MUTED)
        pdf.multi_cell(0, LINE_HEIGHT, _teal_safe(contact), new_x="LMARGIN", new_y="NEXT")

    col_top = pdf.get_y() + 4

    if label:
        _write_at(pdf, left_x, col_top, LEFT_COL_W, label, bold=True)

    work = data.get("work") or []
    skills = data.get("skills") or []
    education = data.get("education") or []
    certs = data.get("certificates") or data.get("certifications") or []

    skills_end_y = col_top
    if skills:
        _write_at(
            pdf,
            RIGHT_COL_X,
            col_top,
            RIGHT_COL_W,
            "SKILLS",
            bold=True,
            size=SECTION_PT,
            lh=LINE_HEIGHT + 0.4,
            color=accent,
        )
        skills_end_y = _render_skills_column(
            pdf,
            skills,
            RIGHT_COL_X,
            RIGHT_COL_W,
            col_top + SKILLS_CONTENT_OFFSET,
        )

    summary = basics.get("summary")
    left_y = col_top + 9.8
    if summary:
        for line in _wrap_col(str(summary), LEFT_COL_W):
            left_y = _write_at(pdf, left_x, left_y, LEFT_COL_W, line)

    left_y += 2.0
    pdf.set_xy(left_x, left_y)
    _col_cell(
        pdf,
        left_x,
        LEFT_COL_W,
        "WORK EXPERIENCE",
        bold=True,
        size=SECTION_PT,
        lh=LINE_HEIGHT + 0.4,
        color=accent,
    )
    pdf.ln(2)

    jobs_start_y = pdf.get_y()
    page1_count = _fit_page1_job_count(work, jobs_start_y, _page_bottom(pdf), LEFT_COL_W)
    # Current role + Caesars always stay on page 1. Tighten copy if they do not fit.
    page1_count = max(page1_count, min(2, len(work)))
    page1_jobs = work[:page1_count]
    page2_jobs = work[page1_count:]

    for job in page1_jobs:
        _render_job(pdf, job, left_x, LEFT_COL_W, include_summary=True)

    if education:
        saved_page = pdf.page_no()
        saved_x, saved_y = pdf.get_x(), pdf.get_y()
        pdf.page = 1
        education_y = skills_end_y + EDUCATION_AFTER_SKILLS_GAP
        _write_at(
            pdf,
            RIGHT_COL_X,
            education_y,
            RIGHT_COL_W,
            "EDUCATION",
            bold=True,
            size=SECTION_PT,
            lh=LINE_HEIGHT + 0.4,
            color=accent,
        )
        _render_education_column(
            pdf,
            education,
            RIGHT_COL_X,
            RIGHT_COL_W,
            education_y + EDUCATION_CONTENT_OFFSET,
        )
        pdf.page = saved_page
        pdf.set_xy(saved_x, saved_y)

    if page2_jobs or certs:
        if pdf.page_no() == 1:
            pdf.add_page()
            pdf.set_xy(left_x, PAGE2_MARGIN_TOP)
        else:
            pdf.ln(JOB_END_GAP)
            pdf.set_x(left_x)
        for job in page2_jobs:
            _render_job(pdf, job, left_x, LEFT_COL_W, include_summary=False)
        if certs:
            pdf.ln(2)
            _col_cell(
                pdf,
                left_x,
                LEFT_COL_W,
                "CERTIFICATIONS",
                bold=True,
                size=SECTION_PT,
                lh=LINE_HEIGHT + 0.4,
                color=accent,
            )
            pdf.ln(1)
            for c in certs:
                cname = _teal_safe(str(c.get("name") or ""))
                issuer = _teal_safe(str(c.get("issuer") or ""))
                if not issuer and "Adobe" in cname:
                    issuer = "Adobe"
                if cname:
                    _col_cell(pdf, left_x, LEFT_COL_W, cname, bold=True, lh=JOB_SECTION_LH)
                if issuer:
                    _col_cell(
                        pdf,
                        left_x,
                        LEFT_COL_W,
                        issuer,
                        size=BODY_PT,
                        lh=JOB_SECTION_LH,
                        color=TEXT_MUTED,
                    )
                pdf.ln(CERT_ENTRY_GAP)

    dest.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(dest))


def main() -> int:
    root = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description="JSON Resume -> Teal-style PDF")
    p.add_argument("--json", type=Path, default=root / "resume" / "resume.json")
    p.add_argument("--out", type=Path, default=root / "resume" / "resume-teal.pdf")
    p.add_argument(
        "--accent",
        choices=("mustard", "gold", "red", "teal"),
        default="mustard",
        help="Header bar and section accent color (red = Teal export default)",
    )
    args = p.parse_args()
    jp = Path(args.json)
    if not jp.is_file():
        print(f"Missing JSON: {jp}", file=sys.stderr)
        return 1
    data = json.loads(jp.read_text(encoding="utf-8"))
    build_teal_pdf(data, Path(args.out), accent=parse_accent(args.accent))
    print(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
