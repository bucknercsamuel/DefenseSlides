#!/usr/bin/env python3
"""Structural checks on the rendered deck.

Renders are easy to break in ways that still produce valid HTML (a filter that
silently stops stamping attributes, a shortcode that leaks through as text). This
script asserts the invariants the deck depends on and prints a slide inventory.

    quarto render defense.qmd && python scripts/verify_deck.py
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "defense.html"

SECTION_RE = re.compile(r"<section\b([^>]*)>", re.IGNORECASE)
ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')
MISSING_CITE_RE = re.compile(r'cite-missing[^>]*>\s*\[\?\?\s*([^\]]+)\]')

# Bib keys that are knowingly unresolved, kept in the deck as visible reminders.
# They are reported as pending rather than failing, so that a citation breaking by
# accident is still a hard failure instead of being lost in expected noise.
PENDING_CITES = {
    "smith2019external",   # introduction: external baseline, reference not chosen yet
    "lee2021theta",        # introduction: own-paper example, reference not chosen yet
}


def attrs_of(tag: str) -> dict[str, str]:
    return {k.lower(): v for k, v in ATTR_RE.findall(tag)}


def main() -> int:
    if not HTML.exists():
        print(f"missing {HTML.name}; run: quarto render defense.qmd", file=sys.stderr)
        return 1
    doc = HTML.read_text(encoding="utf-8")

    sections = [attrs_of(m.group(1)) for m in SECTION_RE.finditer(doc)]
    slides = [s for s in sections if "stack" not in s.get("class", "")]

    failures: list[str] = []

    def check(condition: bool, label: str, detail: str = "") -> None:
        status = "ok  " if condition else "FAIL"
        print(f"  [{status}] {label}" + (f"  {detail}" if detail else ""))
        if not condition:
            failures.append(label)

    print(f"\ndefense.html — {len(doc) // 1024} KB, {len(slides)} slides\n")

    print("infrastructure")
    check("window.DEFENSE_DECK" in doc, "JS config injected")
    check("d-nav-item" in doc, "chrome JS inlined")
    check("@font-face" in doc, "CMU Sans Serif web fonts embedded")
    check("--d-accent" in doc, "theme variables injected")
    check("d-math-macros" in doc, "math macros injected before body")
    macro_pos = doc.find("d-math-macros")
    first_slide = doc.find("<section")
    check(0 < macro_pos < first_slide, "macros precede the first slide",
          f"macros@{macro_pos} slides@{first_slide}")

    print("\nleaked syntax")
    for token in ("{{<", "d-marker", "d-media-missing"):
        check(token not in doc, f"no {token!r} left in output")

    unresolved = {k.strip() for k in MISSING_CITE_RE.findall(doc)}
    unexpected = sorted(unresolved - PENDING_CITES)
    check(not unexpected, "no unresolved citations", ", ".join(unexpected))
    pending = sorted(unresolved & PENDING_CITES)
    if pending:
        print(f"  [todo] {len(pending)} citation(s) pending by choice  {', '.join(pending)}")

    print("\ntitle slide")
    title = [s for s in slides if "data-title-slide" in s]
    check(len(title) == 1, "exactly one title slide", f"found {len(title)}")
    if title:
        t = title[0]
        check("data-background-image" in t, "background image applied",
              t.get("data-background-image", ""))
        check(t.get("data-nopage") == "1", "title slide excluded from page count")
    check(sections[0] is title[0] if title else False, "title slide is first")

    print("\nchapters")
    chapters = sorted({s["data-chapter"] for s in slides if "data-chapter" in s},
                      key=lambda x: (len(x), x))
    check(len(chapters) >= 1, "at least one chapter bound to slides", str(chapters))
    # Slides after the last chapter (next-chapter, acknowledgements) legitimately
    # belong to no chapter; slides inside the main chapter run must all be bound.
    main = [s for s in slides if s.get("data-backup") != "1"]
    last_bound = max((i for i, s in enumerate(main) if "data-chapter" in s), default=-1)
    unbound = [i for i, s in enumerate(main[:last_bound])
               if "data-chapter" not in s and "data-title-slide" not in s
               and s.get("data-slide-kind") != "divider"]
    check(not unbound, "every slide inside the chapter run is bound to a chapter",
          f"unbound at {unbound}")

    print("\npage counter")
    counted, groups = [], {}
    n = 0
    last_group = None
    for s in slides:
        if s.get("data-nopage") == "1" or "data-title-slide" in s:
            last_group = None
            continue
        g = s.get("data-page-group")
        if g and g == last_group:
            groups.setdefault(g, 0)
        else:
            n += 1
        if g:
            groups[g] = groups.get(g, 0) + 1
        last_group = g
        counted.append(s)
    check(n > 0, "main slides are numbered", f"total = {n}")
    check(len(counted) > n, "page groups collapse multiple slides onto one number",
          f"{len(counted)} slides -> {n} numbers")
    check(bool(groups), "sequential PDF runs present", str(groups))
    backup = [s for s in slides if s.get("data-backup") == "1"]
    if backup:
        check(all(s.get("data-nopage") == "1" for s in backup),
              "backup slides excluded from the count", f"{len(backup)} backup")
    else:
        print("  [skip] backup slides (none in this render)")

    print("\ncontent")
    check(doc.count("slide-body") >= len(slides) - 2, "slide bodies wrapped",
          f"{doc.count('slide-body')} wrappers")
    check(doc.count("d-outline-block") >= 5, "outline rendered",
          f"{doc.count('d-outline-block')} blocks")
    if "d-outline-block fragment" in doc:
        check(True, "introduction outline reveals sequentially")
    if "d-outline-block dim" in doc:
        check(True, "non-focused chapters grayed on transitions")
    stagger_icons = len(re.findall(r'class="d-outline-icon(?:\s|")', doc))
    if stagger_icons:
        check(stagger_icons >= 4, "outline stagger icons present", f"{stagger_icons} icons")
    heroes = doc.count("d-outline-icon-hero")
    if heroes:
        check(heroes >= 1, "chapter-opener hero icons present", f"{heroes} heroes")
    check(doc.count("cite-label") > 0, "citation labels rendered",
          f"{doc.count('cite-label')} labels")
    check("cite-self" in doc, "own name emphasized in citations")
    contribs = doc.count("d-contrib-list")
    if contribs:
        check(contribs >= 1, "contributions slides generated", f"{contribs} slides")
    else:
        print("  [skip] contributions slides (none in this render)")
    check("d-collage" in doc, "acknowledgements collage rendered")
    check("<video" in doc, "video embedded")
    check("d-next-company" in doc, "next-chapter slide rendered")

    print("\nmedia files referenced")
    srcs = sorted(set(re.findall(r'(?:src|href)="([^"]+\.(?:png|jpe?g|svg|pdf|mp4))"', doc)))
    missing = [s for s in srcs if not (ROOT / html.unescape(s)).exists()]
    check(not missing, f"all {len(srcs)} media references resolve on disk", str(missing[:4]))

    print("\nslide inventory")
    for i, s in enumerate(slides):
        kind = s.get("data-slide-kind", "content")
        ch = s.get("data-chapter", "-")
        flags = []
        if s.get("data-backup") == "1":
            flags.append("backup")
        if s.get("data-page-group"):
            flags.append(s["data-page-group"])
        if s.get("data-nopage") == "1":
            flags.append("nopage")
        print(f"  {i:>3}  ch={ch:<3} {kind:<14} {' '.join(flags)}")

    print()
    if failures:
        print(f"{len(failures)} check(s) failed: " + "; ".join(failures))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
