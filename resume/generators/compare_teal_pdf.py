#!/usr/bin/env python3
"""Compare generated Teal PDF against a Teal export."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pdfplumber


def _anchors(path: Path) -> dict:
    with pdfplumber.open(path) as pdf:
        words = pdf.pages[0].extract_words()
        anchors: dict[str, tuple[float, float]] = {}
        for t in ("Applicant", "WORK", "Self-employed", "SKILLS"):
            hits = [w for w in words if w["text"] == t]
            if hits:
                anchors[t] = (hits[0]["x0"], hits[0]["top"])
        pages = []
        for page in pdf.pages:
            lines = (page.extract_text() or "").strip().split("\n")
            pages.append({"count": len(lines), "last": lines[-1] if lines else ""})
        contact = pages[0]["count"] > 1 and (pdf.pages[0].extract_text() or "").split("\n")[1] or ""
        return {
            "pages": len(pdf.pages),
            "size": path.stat().st_size,
            "anchors": anchors,
            "page_data": pages,
            "contact": contact,
        }


def compare(ref: Path, gen: Path) -> int:
    ref_m = _anchors(ref)
    gen_m = _anchors(gen)
    issues: list[str] = []

    if ref_m["pages"] != gen_m["pages"]:
        issues.append(f"page count: ref={ref_m['pages']} gen={gen_m['pages']}")

    if "\u2022" not in gen_m["contact"] and "\u2022" in ref_m["contact"]:
        issues.append("contact line missing bullet separators")

    for key, (rx, ry) in ref_m["anchors"].items():
        if key not in gen_m["anchors"]:
            continue
        gx, gy = gen_m["anchors"][key]
        if abs(gx - rx) > 4 or abs(gy - ry) > 20:
            issues.append(f"{key} position drift: ref=({rx:.1f},{ry:.1f}) gen=({gx:.1f},{gy:.1f})")

    for i, (rp, gp) in enumerate(zip(ref_m["page_data"], gen_m["page_data"], strict=False)):
        if i > 0 and rp["last"] != gp["last"]:
            issues.append(f"page {i + 1} ending differs: ref={rp['last']!r} gen={gp['last']!r}")

    if issues:
        print("DIFFERENCES:")
        for item in issues:
            print(f"  - {item}")
        return 1

    print("OK: matches updated Teal export closely")
    print(f"  pages={gen_m['pages']} anchors aligned within tolerance")
    for key in ("WORK", "Self-employed"):
        if key in gen_m["anchors"] and key in ref_m["anchors"]:
            _, ry = ref_m["anchors"][key]
            _, gy = gen_m["anchors"][key]
            print(f"  {key} y: ref={ry:.1f} gen={gy:.1f} (delta {gy - ry:+.1f}pt)")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ref", type=Path, required=True)
    p.add_argument("--gen", type=Path, required=True)
    args = p.parse_args()
    if not args.ref.is_file():
        print(f"Missing reference: {args.ref}", file=sys.stderr)
        return 2
    if not args.gen.is_file():
        print(f"Missing generated: {args.gen}", file=sys.stderr)
        return 2
    return compare(args.ref, args.gen)


if __name__ == "__main__":
    raise SystemExit(main())
