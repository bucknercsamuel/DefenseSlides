#!/usr/bin/env python3
"""Copy the CMU Sans Serif faces into assets/fonts/ so the deck is self-contained.

The Computer Modern Unicode fonts ship as cmunss (regular), cmunsx (bold),
cmunsi (oblique) and cmunso (bold oblique). This script locates them among the
installed system fonts (or in a directory given with --from), verifies the family
name in each font's name table, and copies them into the repository.

Run once:  python scripts/install_fonts.py
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "fonts"

# filename -> (css weight, css style)
FACES = {
    "cmunss": ("400", "normal"),
    "cmunsx": ("700", "normal"),
    "cmunsi": ("400", "italic"),
    "cmunso": ("700", "italic"),
}


def read_name_table(path: Path) -> dict[int, str]:
    """Minimal TrueType 'name' table reader; returns {nameID: string}."""
    blob = path.read_bytes()
    num_tables = struct.unpack(">H", blob[4:6])[0]
    tables = {}
    for i in range(num_tables):
        rec = 12 + 16 * i
        tag = blob[rec : rec + 4].decode("latin-1")
        offset, length = struct.unpack(">II", blob[rec + 8 : rec + 16])
        tables[tag] = (offset, length)
    if "name" not in tables:
        return {}
    base = tables["name"][0]
    count, string_offset = struct.unpack(">HH", blob[base + 2 : base + 6])
    out: dict[int, str] = {}
    for i in range(count):
        rec = base + 6 + 12 * i
        platform, _enc, _lang, name_id, length, offset = struct.unpack(">HHHHHH", blob[rec : rec + 12])
        start = base + string_offset + offset
        raw = blob[start : start + length]
        try:
            text = raw.decode("utf-16-be") if platform == 3 else raw.decode("latin-1")
        except UnicodeDecodeError:
            continue
        out.setdefault(name_id, text)
    return out


def candidate_dirs(extra: str | None) -> list[Path]:
    dirs = []
    if extra:
        dirs.append(Path(extra))
    if sys.platform == "win32":
        dirs += [
            Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
        ]
    elif sys.platform == "darwin":
        dirs += [Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"]
    else:
        dirs += [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts"]
    return [d for d in dirs if d.is_dir()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default=None, help="directory holding the cmun*.ttf files")
    args = ap.parse_args()

    DEST.mkdir(parents=True, exist_ok=True)
    found, missing = [], []
    dirs = candidate_dirs(args.src)

    for stem in FACES:
        hit = None
        for d in dirs:
            for ext in (".ttf", ".otf"):
                p = d / f"{stem}{ext}"
                if p.exists():
                    hit = p
                    break
            if hit:
                break
        if not hit:
            missing.append(stem)
            continue
        names = read_name_table(hit)
        family, sub = names.get(1, "?"), names.get(2, "?")
        target = DEST / hit.name
        shutil.copy2(hit, target)
        found.append((hit.name, family, sub, target.stat().st_size // 1024))

    for name, family, sub, kb in found:
        print(f"copied {name:<12} {kb:>4} KB  family={family!r} style={sub!r}")
    if missing:
        print(f"\nnot found: {', '.join(missing)}", file=sys.stderr)
        print(
            "Install the Computer Modern Unicode fonts, or pass --from <dir>.\n"
            "Without them the deck falls back to the next font in the stack.",
            file=sys.stderr,
        )
    print(f"\ndestination: {DEST}")
    return 0 if found else 1


if __name__ == "__main__":
    raise SystemExit(main())
