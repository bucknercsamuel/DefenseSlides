#!/usr/bin/env python3
"""Generate stand-in media so the template renders before real assets exist.

Creates a title background, affiliation logos, a collage folder, a single-page
vector figure, a multi-page vector figure for the sequential walk-through, and a
short video. Everything it writes is safe to delete and replace with real files.

    python scripts/make_placeholders.py            # only missing files
    python scripts/make_placeholders.py --force    # overwrite

Uses Pillow for rasters and hand-writes the PDFs so the figures stay vector,
which is what the SVG conversion path in the deck expects.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    print("Pillow is required: pip install pillow", file=sys.stderr)
    raise SystemExit(1)

ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = ROOT / "assets" / "fonts" / "cmunss.ttf"
FONT_BOLD = ROOT / "assets" / "fonts" / "cmunsx.ttf"

NAVY = (31, 58, 95)
NAVY_LIGHT = (62, 103, 149)
PALE = (231, 236, 243)
GRAY = (138, 143, 152)

FORCE = False


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold and FONT_BOLD.exists() else FONT_PATH
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def should_write(path: Path) -> bool:
    if path.exists() and not FORCE:
        print(f"  keep    {path.relative_to(ROOT)}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    return True


def done(path: Path) -> None:
    print(f"  write   {path.relative_to(ROOT)}")


# ---------------------------------------------------------------------------
# Rasters
# ---------------------------------------------------------------------------

def make_logo(path: Path, text: str, color=NAVY, w: int = 620, h: int = 160) -> None:
    if not should_write(path):
        return
    img = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([2, 2, h - 2, h - 2], radius=12, fill=color)
    d.text((h / 2, h / 2), text[:1].upper(), font=font(74, True), fill="white", anchor="mm")
    d.text((h + 22, h / 2), text, font=font(46, True), fill=color, anchor="lm")
    img.save(path)
    done(path)


def make_title_background(path: Path, w: int = 1920, h: int = 1080) -> None:
    """Soft diagonal wash with a faint grid, light enough to read text over."""
    if not should_write(path):
        return
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(0, h, 4):
        t = y / h
        shade = tuple(int(255 - (255 - c) * 0.10 * t) for c in NAVY)
        d.rectangle([0, y, w, y + 4], fill=shade)
    for x in range(0, w, 96):
        d.line([(x, 0), (x, h)], fill=(*NAVY, 12), width=1)
    for y in range(0, h, 96):
        d.line([(0, y), (w, y)], fill=(*NAVY, 12), width=1)
    d.polygon([(0, h), (0, h - 260), (w * 0.42, h)], fill=(*NAVY, 22))
    d.polygon([(w, 0), (w, 210), (w * 0.68, 0)], fill=(*NAVY_LIGHT, 20))
    d.rectangle([0, h - 12, w, h], fill=(*NAVY, 255))
    img.save(path)
    done(path)


def make_collage(folder: Path, count: int = 8) -> None:
    hues = [(31, 58, 95), (68, 96, 130), (120, 88, 72), (86, 110, 84),
            (140, 100, 118), (70, 116, 122), (150, 124, 78), (96, 96, 112)]
    for i in range(count):
        path = folder / f"photo-{i + 1:02d}.png"
        if not should_write(path):
            continue
        w, h = 640, 480
        img = Image.new("RGB", (w, h), hues[i % len(hues)])
        d = ImageDraw.Draw(img, "RGBA")
        for r in range(9, 0, -1):
            d.ellipse(
                [w / 2 - r * 34, h / 2 - r * 30, w / 2 + r * 34, h / 2 + r * 30],
                outline=(255, 255, 255, 16), width=6,
            )
        d.text((w / 2, h / 2), f"photo {i + 1}", font=font(52, True),
               fill=(255, 255, 255, 210), anchor="mm")
        img.save(path)
        done(path)


def make_raster_figure(path: Path) -> None:
    if not should_write(path):
        return
    w, h = 1400, 800
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, 0, w - 1, h - 1], outline=PALE, width=3)
    d.line([(140, h - 120), (w - 90, h - 120)], fill=GRAY, width=3)
    d.line([(140, 90), (140, h - 120)], fill=GRAY, width=3)
    pts = [(140 + i * (w - 240) / 40, h - 120 - (h - 260) * (1 - 2.718 ** (-i / 9)))
           for i in range(41)]
    d.line(pts, fill=NAVY, width=7, joint="curve")
    pts2 = [(x, y + 130 - i * 1.6) for i, (x, y) in enumerate(pts)]
    d.line(pts2, fill=NAVY_LIGHT, width=7, joint="curve")
    d.text((w / 2, 46), "Placeholder raster figure (PNG)", font=font(44, True),
           fill=NAVY, anchor="mm")
    d.text((w - 110, 150), "ours", font=font(34, True), fill=NAVY, anchor="rm")
    d.text((w - 110, 300), "baseline", font=font(34), fill=NAVY_LIGHT, anchor="rm")
    img.save(path)
    done(path)


# ---------------------------------------------------------------------------
# Vector PDFs, written by hand to keep them vector
# ---------------------------------------------------------------------------

class PDF:
    """Minimal single-resource PDF writer (Helvetica only)."""

    def __init__(self, width: float = 720, height: float = 405):
        self.width = width
        self.height = height
        self.pages: list[str] = []

    def add_page(self, content: str) -> None:
        self.pages.append(content)

    def write(self, path: Path) -> None:
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        # WinAnsiEncoding so that punctuation such as the em-dash survives.
        font_regular = add(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
        )
        font_bold = add(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
        )

        # The /Pages object is written after the per-page content+page pairs, so
        # its id has to be predicted in order to set each page's /Parent.
        pages_id = len(objects) + 2 * len(self.pages) + 1
        page_ids = []
        for content in self.pages:
            stream = content.encode("cp1252", errors="replace")
            content_id = add(
                b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
            )
            page_ids.append(add(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox "
                f"[0 0 {self.width:.0f} {self.height:.0f}] /Contents {content_id} 0 R "
                f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> >>"
                .encode("latin-1")
            ))

        kids = " ".join(f"{i} 0 R" for i in page_ids)
        real_pages_id = add(
            f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")
        )
        assert real_pages_id == pages_id, (real_pages_id, pages_id)
        catalog_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1"))

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n".encode()
        out += b"0000000000 65535 f \n"
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode()
        out += (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(out))


def rgb(c) -> str:
    return f"{c[0] / 255:.3f} {c[1] / 255:.3f} {c[2] / 255:.3f}"


def text_op(x: float, y: float, size: float, s: str, bold: bool = False, color=(26, 26, 26)) -> str:
    s = s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    fnt = "F2" if bold else "F1"
    return f"BT {rgb(color)} rg /{fnt} {size:.1f} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm ({s}) Tj ET\n"


def rect_op(x, y, w, h, fill=None, stroke=None, lw: float = 1.2) -> str:
    ops = ""
    if fill:
        ops += f"{rgb(fill)} rg "
    if stroke:
        ops += f"{rgb(stroke)} RG {lw:.1f} w "
    ops += f"{x:.1f} {y:.1f} {w:.1f} {h:.1f} re "
    if fill and stroke:
        ops += "B\n"
    elif fill:
        ops += "f\n"
    else:
        ops += "S\n"
    return ops


def line_op(x1, y1, x2, y2, color=GRAY, lw: float = 1.4) -> str:
    return f"{rgb(color)} RG {lw:.1f} w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S\n"


def make_pipeline_pdf(path: Path, steps: int = 5) -> None:
    """One page per step; boxes fill in left to right so stepping is obvious."""
    if not should_write(path):
        return
    pdf = PDF(720, 405)
    labels = ["Sensing", "Estimation", "Planning", "Control", "Hardware"]
    for page in range(1, steps + 1):
        c = text_op(48, 352, 21, f"Placeholder pipeline — step {page} of {steps}", bold=True, color=NAVY)
        c += line_op(48, 338, 672, 338, PALE, 2.0)
        bw, gap = 108, 20
        x0 = (720 - (steps * bw + (steps - 1) * gap)) / 2
        for i in range(steps):
            x = x0 + i * (bw + gap)
            active = i < page
            c += rect_op(x, 196, bw, 74,
                         fill=NAVY if active else (255, 255, 255),
                         stroke=NAVY if active else PALE,
                         lw=1.6)
            c += text_op(x + bw / 2 - 3.1 * len(labels[i]) * 0.9, 227, 12.5, labels[i],
                         bold=active, color=(255, 255, 255) if active else GRAY)
            if i < steps - 1:
                ax = x + bw + 4
                c += line_op(ax, 233, ax + gap - 8, 233, NAVY if active else PALE, 1.6)
        c += text_op(48, 132, 13, "Each page of this PDF becomes one slide.", color=GRAY)
        c += text_op(48, 110, 13, "The footer page counter stays on a single number", color=GRAY)
        c += text_op(48, 88, 13, "for the whole walk-through.", color=GRAY)
        c += rect_op(48, 48, 624, 22, fill=PALE)
        c += text_op(58, 55, 12, f"page {page} / {steps}", color=NAVY)
        pdf.add_page(c)
    pdf.write(path)
    done(path)


def make_single_pdf(path: Path) -> None:
    if not should_write(path):
        return
    pdf = PDF(720, 405)
    c = text_op(48, 356, 21, "Placeholder vector figure (PDF)", bold=True, color=NAVY)
    c += line_op(48, 342, 672, 342, PALE, 2.0)
    c += line_op(96, 92, 660, 92, GRAY, 1.6)
    c += line_op(96, 92, 96, 316, GRAY, 1.6)
    for i in range(6):
        x = 130 + i * 88
        h = 30 + i * 34
        c += rect_op(x, 92, 46, h, fill=NAVY if i % 2 == 0 else NAVY_LIGHT)
        c += text_op(x + 12, 78, 11, f"c{i + 1}", color=GRAY)
    c += text_op(300, 320, 13, "condition", color=GRAY)
    c += text_op(48, 20, 12,
                 "Referenced with: {{< fig @2/example-figure.pdf page=1 >}}", color=GRAY)
    pdf.add_page(c)
    pdf.write(path)
    done(path)


def make_multi_figure_pdf(path: Path, pages: int = 4) -> None:
    """A master PDF holding several unrelated figures on separate pages."""
    if not should_write(path):
        return
    pdf = PDF(720, 405)
    titles = ["Figure A — system overview", "Figure B — ablation",
              "Figure C — hardware results", "Figure D — failure cases"]
    for i in range(pages):
        c = text_op(48, 356, 21, titles[i % len(titles)], bold=True, color=NAVY)
        c += line_op(48, 342, 672, 342, PALE, 2.0)
        for j in range(4):
            y = 120 + j * 52
            w = 120 + ((i * 7 + j * 53) % 380)
            c += rect_op(96, y, w, 30, fill=NAVY if j % 2 == 0 else NAVY_LIGHT)
            c += text_op(56, y + 9, 12, f"m{j + 1}", color=GRAY)
        c += text_op(48, 62, 13,
                     f"This is page {i + 1} of a master PDF; pull it out with page={i + 1}.",
                     color=GRAY)
        pdf.add_page(c)
    pdf.write(path)
    done(path)


# ---------------------------------------------------------------------------
# Video
# ---------------------------------------------------------------------------

def make_chapter_icon(path: Path, chapter: int, label: str) -> None:
    """Square chapter icon for the outline stagger / chapter-opener hero."""
    if not should_write(path):
        return
    # Warm terracotta family so placeholders match the active theme.
    fills = {
        2: (184, 90, 42),
        3: (212, 120, 74),
        4: (160, 74, 44),
        5: (196, 106, 26),
    }
    color = fills.get(chapter, (184, 90, 42))
    w = h = 720
    img = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([36, 36, w - 36, h - 36], radius=36,
                        outline=(255, 255, 255), width=6)
    d.text((w / 2, h / 2 - 40), f"Ch. {chapter}", font=font(92, True),
           fill="white", anchor="mm")
    d.text((w / 2, h / 2 + 70), label[:22], font=font(36),
           fill=(255, 240, 230), anchor="mm")
    img.save(path)
    done(path)


def make_video(path: Path, seconds: int = 6, color: str = None, label: str = "") -> None:
    if not should_write(path):
        return
    if not shutil.which("ffmpeg"):
        print("  skip    ffmpeg not on PATH, no placeholder video", file=sys.stderr)
        return
    if color:
        text = (label or path.stem).replace(":", "\\:")
        vf = (
            f"drawtext=text='{text}':fontsize=72:fontcolor=white:"
            f"x=(w-text_w)/2:y=(h-text_h)/2:box=1:boxcolor=black@0.35:boxborderw=16"
        )
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"color=c={color}:s=960x540:d={seconds}:r=30",
            "-vf", vf,
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:v", "libx264",
            "-crf", "28", str(path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc=size=1280x720:rate=30:duration={seconds}",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:v", "libx264",
            "-crf", "28", str(path),
        ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"  skip    ffmpeg failed: {res.stderr.strip()[:160]}", file=sys.stderr)
        return
    done(path)


# ---------------------------------------------------------------------------

def main() -> int:
    global FORCE
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite existing placeholders")
    FORCE = ap.parse_args().force

    extras = ROOT / "extras" / "media"
    print("extras/")
    make_title_background(extras / "title-background.png")
    make_logo(extras / "logo-university.png", "University")
    make_logo(extras / "logo-lab.png", "Lab Name", NAVY_LIGHT)
    make_logo(extras / "logo-next.png", "Company", (52, 78, 65))
    make_collage(extras / "collage")

    print("chapter media/")
    ch2 = ROOT / "chapters" / "02-chapter02" / "media"
    make_single_pdf(ch2 / "example-figure.pdf")
    make_pipeline_pdf(ch2 / "pipeline.pdf", steps=5)
    make_chapter_icon(ch2 / "chpt_icon.png", 2, "Viewplanning")

    ch3 = ROOT / "chapters" / "03-chapter03" / "media"
    make_multi_figure_pdf(ch3 / "figures.pdf", pages=4)
    make_raster_figure(ch3 / "results.png")
    make_chapter_icon(ch3 / "chpt_icon.png", 3, "Active SLAM")

    ch4 = ROOT / "chapters" / "04-chapter04" / "media"
    make_raster_figure(ch4 / "overview.png")
    make_video(ch4 / "rollout.mp4")
    make_chapter_icon(ch4 / "chpt_icon.png", 4, "Graph-SCvx")

    ch5 = ROOT / "chapters" / "05-chapter05" / "media"
    make_single_pdf(ch5 / "concept.pdf")
    make_chapter_icon(ch5 / "chpt_icon.png", 5, "CI-SCvx")
    make_video(ch5 / "tile-a.mp4", seconds=4, color="0xB85A2A", label="Mode A")
    make_video(ch5 / "tile-b.mp4", seconds=4, color="0x1F3A5F", label="Mode B")
    make_video(ch5 / "tile-c.mp4", seconds=4, color="0x2F6B4F", label="Mode C")
    make_video(ch5 / "tile-d.mp4", seconds=4, color="0x5A3A6E", label="Mode D")

    for n in (1, 2, 3, 4, 5):
        name = "introduction" if n == 1 else f"chapter{n:02d}"
        (ROOT / "chapters" / f"{n:02d}-{name}" / "media").mkdir(parents=True, exist_ok=True)

    print("\nplaceholders ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
