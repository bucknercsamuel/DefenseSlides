#!/usr/bin/env python3
"""Pre-render step for the defense deck.

Runs automatically before every `quarto render` (see `project.pre-render` in
_quarto.yml). It does three things:

1. Reads config/*.yml and bib/references.bib, formats every citation, and writes
   _generated/deck.json for the Lua filters and the browser-side JS to consume.
2. Converts the math macros in config/macros.tex into a MathJax-ready payload.
3. Scans every .qmd for {{< fig >}} / {{< pdfseq >}} / {{< vid >}} calls, renders
   the requested PDF pages to SVG (or PNG), and records them in the same JSON so
   the Lua filter never has to shell out.

Only dependency outside the standard library is PyYAML.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "_generated"
MEDIA_OUT = GEN / "media"

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
VIDEO_EXT = {".mp4", ".webm", ".ogv", ".mov"}


def warn(msg: str) -> None:
    print(f"[defense] warning: {msg}", file=sys.stderr)


def read_text(path: Path) -> str:
    """Read a source file, tolerating files an editor saved as cp1252."""
    raw = path.read_bytes()
    for encoding in ("utf-8", "utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    warn(f"{path} is not valid UTF-8; decoding with replacements")
    return raw.decode("utf-8", errors="replace")


def info(msg: str) -> None:
    print(f"[defense] {msg}")


# ---------------------------------------------------------------------------
# BibTeX parsing (small, self-contained; assumes well-formed .bib)
# ---------------------------------------------------------------------------

def _strip_bib_comments(text: str) -> str:
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("%"))


def _matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    for j in range(open_idx, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return j
    return len(text) - 1


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    parts, depth, buf, quoted = [], 0, [], False
    for ch in text:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == '"' and depth == 0:
            quoted = not quoted
        if ch == sep and depth == 0 and not quoted:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


# LaTeX accent commands, as combining marks so that any base letter works. The
# result is NFC-normalized, so `\c{c}` becomes a single "ç" rather than "c" plus a
# floating cedilla.
_COMBINING = {
    "'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303",
    "=": "\u0304", ".": "\u0307", "u": "\u0306", "v": "\u030c", "H": "\u030b",
    "c": "\u0327", "k": "\u0328", "r": "\u030a", "d": "\u0323", "b": "\u0331",
}
# Standalone letter commands. Longest first so that \ss is not read as \s.
_LETTERS = [
    ("ss", "ß"), ("ae", "æ"), ("AE", "Æ"), ("oe", "œ"), ("OE", "Œ"),
    ("aa", "å"), ("AA", "Å"), ("dh", "ð"), ("th", "þ"),
    ("i", "\u0131"), ("j", "\u0237"), ("l", "ł"), ("L", "Ł"),
    ("o", "ø"), ("O", "Ø"),
]
_ACCENT_BRACED = re.compile(r"\\([\'`^\"~=.uvHckrdb])\s*\{(\\?[^{}])\}")
_ACCENT_BARE = re.compile(r"\\([\'`^\"~=.])\s*(\w)")
_ACCENT_WORD = re.compile(r"\\([uvHckrdb])\s+(\w)")


def _latex_to_unicode(v: str) -> str:
    """Decode the LaTeX escapes that show up in real bibliographies.

    Without this, `A{\\c{c}}ikme{\\c{s}}e` reaches the slide as `A\\ccikme\\cse`,
    which is a very visible way to misspell a committee member's name.
    """
    v = re.sub(r"\\([&%$#_])", r"\1", v)
    for cmd, char in _LETTERS:
        v = re.sub(r"\\" + cmd + r"(?![A-Za-z])", char, v)

    def accent(m: re.Match) -> str:
        return m.group(2).lstrip("\\") + _COMBINING[m.group(1)]

    for _ in range(3):  # nested forms such as \'{\i} need more than one pass
        v, n = _ACCENT_BRACED.subn(accent, v)
        v2, n2 = _ACCENT_WORD.subn(accent, v)
        v, n3 = _ACCENT_BARE.subn(accent, v2)
        if not (n or n2 or n3):
            break
    v = v.replace("---", "\u2014").replace("--", "\u2013")
    return unicodedata.normalize("NFC", v.replace("~", " "))


def _clean_value(value: str) -> str:
    v = value.strip()
    while (v.startswith("{") and v.endswith("}")) or (v.startswith('"') and v.endswith('"')):
        v = v[1:-1].strip()
    # Decode before dropping braces: the braces are part of the escape syntax.
    v = _latex_to_unicode(v)
    v = v.replace("{", "").replace("}", "")
    v = re.sub(r"\s*\n\s*", " ", v)
    return re.sub(r"\s{2,}", " ", v).strip()


def parse_bib(path: Path) -> dict[str, dict]:
    if not path.exists():
        warn(f"bib file not found: {path}")
        return {}
    text = _strip_bib_comments(read_text(path))
    entries: dict[str, dict] = {}
    pos = 0
    header = re.compile(r"@(\w+)\s*\{\s*([^,\s{}]+)\s*,", re.MULTILINE)
    while True:
        m = header.search(text, pos)
        if not m:
            break
        open_idx = text.index("{", m.start())
        close_idx = _matching_brace(text, open_idx)
        body = text[m.end() : close_idx]
        fields: dict[str, str] = {"entrytype": m.group(1).lower()}
        for chunk in _split_top_level(body):
            if "=" not in chunk:
                continue
            name, _, value = chunk.partition("=")
            fields[name.strip().lower()] = _clean_value(value)
        entries[m.group(2)] = fields
        pos = close_idx + 1
    return entries


# ---------------------------------------------------------------------------
# Author names
# ---------------------------------------------------------------------------

def split_authors(raw: str) -> list[str]:
    return [a.strip() for a in re.split(r"\s+and\s+", raw or "", flags=re.IGNORECASE) if a.strip()]


def name_parts(name: str) -> tuple[str, str]:
    """Return (surname, given) for either 'Surname, Given' or 'Given Surname'."""
    if "," in name:
        surname, _, given = name.partition(",")
        return surname.strip(), given.strip()
    words = name.split()
    if not words:
        return "", ""
    return words[-1].strip(), " ".join(words[:-1]).strip()


def _norm(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def self_matchers(aliases: list[str]) -> set[tuple[str, str]]:
    """Normalize aliases to (surname, first-initial) pairs; '' initial = wildcard."""
    out = set()
    for alias in aliases:
        surname, given = name_parts(alias)
        initial = _norm(given)[:1]
        out.add((_norm(surname), initial))
    return out


def is_self(name: str, matchers: set[tuple[str, str]]) -> bool:
    surname, given = name_parts(name)
    s, i = _norm(surname), _norm(given)[:1]
    return (s, i) in matchers or (s, "") in matchers


def full_name(name: str) -> str:
    surname, given = name_parts(name)
    return f"{given} {surname}".strip() if given else surname


# ---------------------------------------------------------------------------
# Citation formatting
#   Chen, <b>Buckner</b> et al., <em>ICRA</em> 2023 &mdash; best paper
# ---------------------------------------------------------------------------

def esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def format_authors_short(authors: list[str], matchers: set[tuple[str, str]], et_al: str) -> str:
    if not authors:
        return "Anonymous"
    self_idx = next((i for i, a in enumerate(authors) if is_self(a, matchers)), None)
    if self_idx is None:
        shown = [esc(name_parts(authors[0])[0])]
        truncated = len(authors) > 1
    else:
        shown = []
        for i in range(self_idx + 1):
            surname = esc(name_parts(authors[i])[0])
            shown.append(f'<strong class="cite-self">{surname}</strong>' if i == self_idx else surname)
        truncated = self_idx < len(authors) - 1
    joined = ", ".join(shown)
    return f"{joined} {et_al}" if truncated else joined


def format_authors_full(authors: list[str], matchers: set[tuple[str, str]]) -> str:
    out = []
    for a in authors:
        n = esc(full_name(a))
        out.append(f'<strong class="cite-self">{n}</strong>' if is_self(a, matchers) else n)
    if len(out) > 1:
        return ", ".join(out[:-1]) + ", and " + out[-1]
    return out[0] if out else "Anonymous"


def build_citation(key: str, entry: dict, overrides: dict, cfg: dict,
                   matchers: set[tuple[str, str]], label: str | None) -> dict:
    cites = cfg.get("citations", {})
    et_al = cites.get("et_al", "et al.")
    note_sep = cites.get("note_separator", " â€” ")

    authors = split_authors(entry.get("author", ""))
    year = str(overrides.get("year") or entry.get("year") or "")

    venue_override = overrides.get("venue", None)
    if venue_override is False or str(venue_override).lower() == "false":
        venue = ""
    else:
        venue = str(venue_override or entry.get("shortvenue") or "")
    if not cites.get("show_venue", True):
        venue = ""

    note_override = overrides.get("note", None)
    if note_override is False or str(note_override).lower() == "false":
        note = ""
    else:
        note = str(note_override or entry.get("status") or "")

    short_authors = format_authors_short(authors, matchers, et_al)

    tail = []
    if venue:
        tail.append(f'<em class="cite-venue">{esc(venue)}</em>')
    if year:
        tail.append(f'<span class="cite-year">{esc(year)}</span>')
    core = short_authors + (", " + " ".join(tail) if tail else "")
    if note:
        core += f'<span class="cite-note">{esc(note_sep)}{esc(note)}</span>'

    return {
        "key": key,
        "label": label,
        "title": esc(entry.get("title", "(untitled)")),
        "year": year,
        "venue": esc(venue),
        "venue_long": esc(entry.get("booktitle") or entry.get("journal") or ""),
        "note": esc(note),
        "authors_short": short_authors,
        "authors_full": format_authors_full(authors, matchers),
        "n_authors": len(authors),
        "html": core,
        "pages": esc(entry.get("pages", "")),
        "volume": esc(entry.get("volume", "")),
        "number": esc(entry.get("number", "")),
    }


# ---------------------------------------------------------------------------
# Math macros
# ---------------------------------------------------------------------------

def build_macros(path: Path) -> str:
    if not path.exists():
        warn(f"macros file not found: {path}")
        return ""
    lines = []
    for raw in read_text(path).splitlines():
        line = raw.split("%")[0].strip() if not raw.lstrip().startswith("%") else ""
        if not line:
            continue
        m = re.match(r"\\DeclareMathOperator\*?\{(\\\w+)\}\{(.*)\}\s*$", line)
        if m:
            line = f"\\newcommand{{{m.group(1)}}}{{\\operatorname{{{m.group(2)}}}}}"
        lines.append(line)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Media: path shorthand + PDF page rendering
# ---------------------------------------------------------------------------

def build_path_aliases(chapters: list[dict]) -> dict[str, str]:
    """@2/ -> chapters/02-chapter02/media/, @extras/ -> extras/media/ ..."""
    aliases = {"@extras": "extras/media"}
    for ch in chapters:
        d = str(ch.get("dir", "")).rstrip("/")
        if not d:
            continue
        aliases[f"@{ch['number']}"] = f"{d}/media"
        aliases[f"@{ch['id']}"] = f"{d}/media"
    return aliases


def expand_path(raw: str, aliases: dict[str, str]) -> str:
    p = raw.strip().strip('"').strip("'").replace("\\", "/")
    if p.startswith("@"):
        head, _, rest = p.partition("/")
        base = aliases.get(head)
        if base:
            return f"{base}/{rest}" if rest else base
        warn(f"unknown media alias '{head}' in '{raw}'")
    return p


def parse_page_spec(spec: str, n_pages: int) -> list[int]:
    """'1', '2-5', '1,3,7-9', 'all' -> sorted list of 1-based page numbers."""
    spec = (spec or "").strip().lower()
    if not spec or spec == "all":
        return list(range(1, n_pages + 1))
    pages: list[int] = []
    for chunk in spec.replace(" ", "").split(","):
        if not chunk:
            continue
        if "-" in chunk:
            a, _, b = chunk.partition("-")
            try:
                lo, hi = int(a), int(b)
            except ValueError:
                warn(f"bad page range '{chunk}'")
                continue
            pages.extend(range(lo, hi + 1))
        else:
            try:
                pages.append(int(chunk))
            except ValueError:
                warn(f"bad page number '{chunk}'")
    seen, out = set(), []
    for p in pages:
        if p in seen:
            continue
        if n_pages and (p < 1 or p > n_pages):
            warn(f"page {p} out of range 1..{n_pages}")
            continue
        seen.add(p)
        out.append(p)
    return out


def pdf_page_count(pdf: Path) -> int:
    if not shutil.which("pdfinfo"):
        warn("pdfinfo not on PATH; cannot determine PDF page counts")
        return 0
    try:
        out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=60)
        m = re.search(r"^Pages:\s+(\d+)", out.stdout, re.MULTILINE)
        return int(m.group(1)) if m else 0
    except Exception as exc:  # noqa: BLE001
        warn(f"pdfinfo failed on {pdf}: {exc}")
        return 0


def slug(rel_path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", rel_path.rsplit(".", 1)[0]).strip("-").lower()


def render_pdf_page(pdf: Path, rel_path: str, page: int, fmt: str, dpi: int) -> str | None:
    """Render one page to _generated/media/<slug>/pNNN.<ext>; return project-relative path.

    Tries SVG first when requested and silently falls back to PNG.
    """
    if not shutil.which("pdftocairo"):
        warn("pdftocairo not on PATH; cannot convert PDF pages")
        return None

    out_dir = MEDIA_OUT / slug(rel_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    def attempt(kind: str) -> Path | None:
        ext = "svg" if kind == "svg" else "png"
        target = out_dir / f"p{page:03d}.{ext}"
        if target.exists() and target.stat().st_mtime >= pdf.stat().st_mtime and target.stat().st_size > 64:
            return target
        cmd = ["pdftocairo", f"-{kind}", "-f", str(page), "-l", str(page)]
        if kind == "png":
            cmd += ["-r", str(dpi), "-singlefile"]
        cmd += [str(pdf), str(target if kind == "svg" else target.with_suffix(""))]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except Exception as exc:  # noqa: BLE001
            warn(f"pdftocairo crashed on {pdf} p{page} ({kind}): {exc}")
            return None
        if res.returncode != 0:
            warn(f"pdftocairo {kind} failed on {pdf} p{page}: {res.stderr.strip()[:200]}")
            return None
        return target if target.exists() and target.stat().st_size > 64 else None

    got = attempt("svg") if fmt == "svg" else None
    if got is None:
        got = attempt("png")
    if got is None:
        return None
    return got.relative_to(ROOT).as_posix()


ICON_EXTS = (".svg", ".png", ".jpg", ".jpeg", ".webp", ".pdf")


def resolve_chapter_icon(chapter: dict, deck_cfg: dict) -> str | None:
    """Locate chapters/<dir>/media/chpt_icon.{ext}; PDF icons are rasterized to page 1."""
    d = chapter.get("dir")
    if not d:
        return None
    media = ROOT / d / "media"
    if not media.is_dir():
        return None
    found: Path | None = None
    for ext in ICON_EXTS:
        candidate = media / f"chpt_icon{ext}"
        if candidate.exists():
            found = candidate
            break
    if found is None:
        return None
    rel = found.relative_to(ROOT).as_posix()
    if found.suffix.lower() != ".pdf":
        return rel
    mcfg = deck_cfg.get("media", {}) or {}
    fmt = str(mcfg.get("pdf_format", "svg")).lower()
    dpi = int(mcfg.get("pdf_dpi", 300))
    return render_pdf_page(found, rel, 1, fmt, dpi) or None


SHORTCODE_RE = re.compile(r"\{\{<\s*(fig|pdfseq|vid|collage)\s+(.*?)>\}\}", re.DOTALL)
KWARG_RE = re.compile(r'([A-Za-z][\w-]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s]+))')


def parse_shortcode_args(blob: str) -> tuple[list[str], dict[str, str]]:
    kwargs = {}
    for m in KWARG_RE.finditer(blob):
        kwargs[m.group(1).lower()] = next(g for g in m.groups()[1:] if g is not None)
    positional = [t for t in KWARG_RE.sub(" ", blob).split() if t]
    return [t.strip('"').strip("'") for t in positional], kwargs


def scan_media(deck_cfg: dict, aliases: dict[str, str]) -> dict:
    """Find every media reference in the deck and pre-render PDF pages."""
    mcfg = deck_cfg.get("media", {})
    default_fmt = str(mcfg.get("pdf_format", "svg")).lower()
    dpi = int(mcfg.get("pdf_dpi", 300))

    manifest: dict[str, dict] = {}
    page_counts: dict[str, int] = {}
    collages: dict[str, list[str]] = {}

    qmds = [p for p in ROOT.rglob("*.qmd") if "_generated" not in p.parts and "_extensions" not in p.parts]
    for qmd in qmds:
        # HTML comments hold documentation examples, not real media references.
        text = re.sub(r"<!--.*?-->", "", read_text(qmd), flags=re.DOTALL)
        for m in SHORTCODE_RE.finditer(text):
            name, blob = m.group(1), m.group(2)
            positional, kwargs = parse_shortcode_args(blob)
            raw = kwargs.get("src") or (positional[0] if positional else "")
            if not raw:
                warn(f"{qmd.name}: {{{{< {name} >}}}} without a path")
                continue

            if name == "collage" and "," not in raw:
                rel = expand_path(raw, aliases)
                folder = (ROOT / rel).resolve()
                if folder.is_dir():
                    files = sorted(
                        p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT
                    )
                    collages[rel] = [p.relative_to(ROOT).as_posix() for p in files]
                    if not files:
                        warn(f"collage folder {rel} contains no images")
                elif not folder.exists():
                    warn(f"{qmd.name}: missing collage folder {rel}")
                continue

            rel = expand_path(raw, aliases)
            abs_path = (ROOT / rel).resolve()
            ext = Path(rel).suffix.lower()

            if ext in VIDEO_EXT or ext in IMAGE_EXT:
                if not abs_path.exists():
                    warn(f"{qmd.name}: missing media file {rel}")
                continue
            if ext != ".pdf":
                warn(f"{qmd.name}: unsupported media type '{ext}' for {rel}")
                continue
            if not abs_path.exists():
                warn(f"{qmd.name}: missing PDF {rel}")
                continue

            n_pages = page_counts.get(rel)
            if n_pages is None:
                n_pages = pdf_page_count(abs_path)
                page_counts[rel] = n_pages

            fmt = str(kwargs.get("format", default_fmt)).lower()
            if name == "pdfseq":
                spec = kwargs.get("pages", "all")
            else:
                spec = kwargs.get("pages") or kwargs.get("page") or "1"
            for page in parse_page_spec(spec, n_pages):
                mkey = f"{rel}|{page}|{fmt}"
                if mkey in manifest:
                    continue
                out = render_pdf_page(abs_path, rel, page, fmt, dpi)
                if out:
                    manifest[mkey] = {"path": out, "page": page, "source": rel}

    return {"pages": manifest, "page_counts": page_counts, "collages": collages}


# ---------------------------------------------------------------------------
# Web fonts
# ---------------------------------------------------------------------------

# The fourth field is the font's own full name, needed for `local()`. Using the
# bare family name there instead would resolve every weight to the installed
# regular face, so bold and italic would silently render as regular.
FONT_FACES = [
    ("cmunss.ttf", "400", "normal", "CMU Sans Serif Medium"),
    ("cmunsx.ttf", "700", "normal", "CMU Sans Serif Bold"),
    ("cmunsi.ttf", "400", "italic", "CMU Sans Serif Medium Italic"),
    ("cmunso.ttf", "700", "italic", "CMU Sans Serif Bold Oblique"),
]


def build_fonts_css(deck_cfg: dict) -> str:
    """@font-face rules for CMU Sans Serif.

    The embedded copy comes first and `local()` is only the fallback. Ordering it
    the other way meant the browser matched an installed face by family name for
    every rule, which quietly collapsed all four weights onto the regular face.
    """
    fcfg = deck_cfg.get("fonts", {}) or {}
    if not fcfg.get("enable", True):
        return ""
    family = fcfg.get("family", "CMU Sans Serif")
    embed = bool(fcfg.get("embed", True))
    src_dir = ROOT / "assets" / "fonts"

    rules = []
    for filename, weight, style, face_name in FONT_FACES:
        path = src_dir / filename
        sources = []
        if embed:
            if not path.exists():
                warn(f"font {filename} not in assets/fonts; run scripts/install_fonts.py")
            else:
                import base64

                b64 = base64.b64encode(path.read_bytes()).decode("ascii")
                sources.append(f'url("data:font/ttf;base64,{b64}") format("truetype")')
        sources.append(f'local("{face_name}")')
        rules.append(
            "@font-face{"
            f'font-family:"{family}";'
            f"font-style:{style};font-weight:{weight};font-display:block;"
            f"src:{','.join(sources)};"
            "}"
        )
    return "".join(rules)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def load_yaml(path: Path) -> dict:
    if not path.exists():
        warn(f"config file not found: {path}")
        return {}
    return yaml.safe_load(read_text(path)) or {}


def main() -> int:
    deck = load_yaml(ROOT / "config" / "deck.yml")
    chapters_cfg = load_yaml(ROOT / "config" / "chapters.yml")
    contrib_cfg = load_yaml(ROOT / "config" / "contributions.yml").get("contributions", {}) or {}
    bib = parse_bib(ROOT / "bib" / "references.bib")

    matchers = self_matchers(deck.get("candidate", {}).get("aliases", []) or [])
    all_chapters = chapters_cfg.get("chapters", []) or []
    chapters = [c for c in all_chapters if c.get("enabled", True)]
    not_covered = chapters_cfg.get("not_covered", {}) or {}

    refs: dict[str, dict] = {}
    labels: dict[str, str] = {}

    def register(key: str, overrides: dict, label: str | None) -> dict | None:
        entry = bib.get(key)
        if entry is None:
            warn(f"bib key '{key}' referenced in config but missing from references.bib")
            entry = {"author": "Unknown", "title": f"MISSING BIB ENTRY: {key}", "year": ""}
        cit = build_citation(key, entry, overrides or {}, deck, matchers, label)
        c = contrib_cfg.get(key, {}) or {}
        cit["role"] = esc(str(c.get("role", "")))
        cit["contributions"] = [esc(str(x)) for x in (c.get("contributions", []) or [])]
        refs[key] = cit
        if label:
            labels[key] = label
        return cit

    # Chapter papers get chapter-scoped labels: [2.1], [2.2], ...
    # Technical chapters (2–5) also pick up chapters/<dir>/media/chpt_icon.{ext}
    # for the outline stagger / chapter-opener hero.
    outline_blocks = []
    for ch in chapters:
        num = ch.get("number")
        papers = []
        for i, p in enumerate(ch.get("papers", []) or [], start=1):
            key = p.get("key") if isinstance(p, dict) else str(p)
            overrides = p if isinstance(p, dict) else {}
            label = f"{num}.{i}"
            cit = register(key, overrides, label)
            papers.append(key)
        if num != 1:
            icon = resolve_chapter_icon(ch, deck)
            outline_blocks.append({
                "kind": "chapter",
                "number": num,
                "id": ch.get("id"),
                "heading": f"Chapter {num}. {ch.get('title', '')}",
                "papers": papers,
                "icon": icon,
            })
            if not icon:
                warn(f"chapter {num}: no media/chpt_icon.{{svg,png,jpg,webp,pdf}} — "
                     f"outline will omit that icon")

    nc_label = str(not_covered.get("label", "NC"))
    nc_papers = []
    for i, p in enumerate(not_covered.get("papers", []) or [], start=1):
        key = p.get("key") if isinstance(p, dict) else str(p)
        overrides = p if isinstance(p, dict) else {}
        register(key, overrides, f"{nc_label}.{i}")
        nc_papers.append(key)
    if nc_papers or not_covered:
        outline_blocks.append({
            "kind": "not_covered",
            "number": "nc",
            "id": "not_covered",
            "heading": not_covered.get("title", "Not covered today"),
            "papers": nc_papers,
        })

    # Everything else in the .bib is citable inline, just without a label.
    for key, entry in bib.items():
        if key not in refs:
            register(key, {}, None)

    aliases = build_path_aliases(all_chapters)
    media = scan_media(deck, aliases)

    payload = {
        "deck": deck,
        "chapters": chapters,
        "chapters_all": all_chapters,
        "not_covered": not_covered,
        "outline": outline_blocks,
        "refs": refs,
        "labels": labels,
        "macros": build_macros(ROOT / "config" / "macros.tex"),
        "aliases": aliases,
        "media": media,
        "nav": [
            {"number": c.get("number"), "short": c.get("short", ""), "id": c.get("id", "")}
            for c in chapters
        ],
    }

    GEN.mkdir(parents=True, exist_ok=True)
    (GEN / "deck.json").write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")

    fonts_css = build_fonts_css(deck)
    (GEN / "fonts.css").write_text(fonts_css, encoding="utf-8")

    info(f"prepared {len(refs)} references, {len(media['pages'])} PDF page renders, "
         f"{len(payload['nav'])} enabled chapters, {len(fonts_css) // 1024} KB of font CSS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
