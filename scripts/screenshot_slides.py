#!/usr/bin/env python3
"""Screenshot individual slides with headless Chrome/Edge.

Useful for eyeballing the layout without opening a browser, and for checking that
the nav bar, footer, and page counter land where they should.

    python scripts/screenshot_slides.py 0 1 5 9        # slide indices
    python scripts/screenshot_slides.py --all          # every slide (slow)

Images are written to _generated/shots/slide-NNN.png.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "defense.html"
OUT = ROOT / "_generated" / "shots"

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "google-chrome",
    "chromium",
]


def find_browser() -> str | None:
    for b in BROWSERS:
        if Path(b).exists() or shutil.which(b):
            return b
    return None


def slide_count() -> int:
    doc = HTML.read_text(encoding="utf-8")
    return len([t for t in re.findall(r"<section\b([^>]*)>", doc) if "stack" not in t])


# Overlay that paints the computed geometry of the slide shell onto the shot.
# Headless Chrome only guarantees post-layout state for --screenshot, so reading
# the numbers off the image is more reliable than --dump-dom.
PROBE = """
<script>
(function(){
  function report(){
    var lines = [];
    function info(name, el){
      if(!el){ lines.push(name + ' = MISSING'); return; }
      var cs = getComputedStyle(el), r = el.getBoundingClientRect();
      var over = el.scrollHeight - el.clientHeight;
      // Insets are measured against the slide shell, so equal L/R means centered.
      var p = (document.querySelector('.reveal .slides > section.present')
        || document.body).getBoundingClientRect();
      var L = Math.round(r.left - p.left), R = Math.round(p.right - r.right);
      lines.push(name + ': ' + Math.round(r.width) + 'x' + Math.round(r.height)
        + ' top=' + Math.round(r.top) + ' bottom=' + Math.round(r.bottom)
        + ' L=' + L + ' R=' + R + (Math.abs(L - R) > 1 ? ' OFF-CENTER' : '')
        + ' disp=' + cs.display + ' just=' + cs.justifyContent
        + ' weight=' + cs.fontWeight
        + (over > 1 ? '  OVERFLOW=' + over + 'px' : ''));
    }
    // Everything is reported in CSS px; divide by the reveal scale for slide units.
    var sc = document.querySelector('.reveal .slides');
    var m = getComputedStyle(sc).transform.match(/matrix\\(([\\d.]+)/);
    lines.push('scale   : ' + (m ? m[1] : '?')
      + '   (slide units = px / scale)');
    var sec = document.querySelector('.reveal .slides > section.present');
    info('slides  ', sc);
    info('section ', sec);
    info('h2      ', sec && sec.querySelector(':scope > h2'));
    info('body    ', sec && sec.querySelector(':scope > .slide-body'));
    info('outline ', sec && sec.querySelector('.d-outline'));
    ['.d-title-wrap', '.d-title-main', '.d-title-kicker', '.d-title-card',
     '.d-title-logos'].forEach(function (sel) {
      if (sec && sec.querySelector(sel)) info(sel.replace('.d-title-', 't:'), sec.querySelector(sel));
    });
    var brand = document.querySelector('.d-brand-logos');
    info('brand   ', brand);
    if (brand) {
      Array.prototype.forEach.call(brand.querySelectorAll('img'), function (img, i) {
        info('  logo' + i + ' ', img);
      });
    }
    var icons = sec ? sec.querySelector('.d-outline-icons') : null;
    info('icons   ', icons);
    if (icons) {
      Array.prototype.forEach.call(icons.querySelectorAll('.d-outline-icon, .d-outline-icon-hero'),
        function (el, i) {
          info('  ic' + i + '   ', el);
        });
    }
    var blocks = sec ? sec.querySelectorAll('.d-outline-block') : [];
    for (var i = 0; i < blocks.length; i++) {
      var b = blocks[i];
      var h = b.querySelector('.d-outline-heading');
      var li = b.querySelectorAll('.d-outline-papers li');
      lines.push('  block' + i + ' h=' + Math.round(b.getBoundingClientRect().height)
        + ' heading=' + (h ? Math.round(h.getBoundingClientRect().height) : '-')
        + ' li=' + li.length + 'x'
        + (li.length ? Math.round(li[0].getBoundingClientRect().height) : '-'));
    }
    var d = document.createElement('div');
    d.style.cssText = 'position:fixed;left:0;top:0;right:0;z-index:99999;background:#000;'
      + 'color:#0f0;font:13px monospace;padding:8px;white-space:pre-wrap;line-height:1.6';
    d.textContent = lines.join('\\n');
    document.body.appendChild(d);
  }
  function whenReady(cb){
    if (window.Reveal && Reveal.isReady && Reveal.isReady()) return cb();
    if (window.Reveal && Reveal.on) return Reveal.on('ready', cb);
    setTimeout(function(){ whenReady(cb); }, 25);
  }
  whenReady(report);
})();
</script>
</body>"""


# Force every fragment visible so staggered builds can be screenshotted fully.
SHOW_FRAGMENTS = """
<script>
(function(){
  function show(){
    document.querySelectorAll('.fragment').forEach(function(f){
      f.classList.add('visible', 'current-fragment');
      f.style.visibility = 'visible';
      f.style.opacity = '1';
    });
  }
  function whenReady(cb){
    if (window.Reveal && Reveal.isReady && Reveal.isReady()) return cb();
    if (window.Reveal && Reveal.on) return Reveal.on('ready', cb);
    setTimeout(function(){ whenReady(cb); }, 25);
  }
  whenReady(show);
})();
</script>
</body>"""


# Wait until pdf.js has painted canvases on the current slide (or timed out).
WAIT_PDF = """
<script>
(function(){
  function canvases(){
    var s = document.querySelector('.reveal .slides > section.present') || document;
    return Array.prototype.slice.call(s.querySelectorAll('canvas.d-pdf-canvas'));
  }
  function painted(c){
    return c.classList.contains('d-pdf-failed') || c.classList.contains('d-pdf-ready');
  }
  function whenReady(cb){
    if (window.Reveal && Reveal.isReady && Reveal.isReady()) return cb();
    if (window.Reveal && Reveal.on) return Reveal.on('ready', cb);
    setTimeout(function(){ whenReady(cb); }, 25);
  }
  whenReady(function(){
    var start = Date.now();
    (function poll(){
      var list = canvases();
      var pending = list.some(function(c){ return !painted(c); });
      var hasPdf = list.length > 0;
      if ((hasPdf && !pending) || Date.now() - start > 20000) {
        // Headless Chrome often omits canvas pixels from --screenshot; promote
        // painted canvases to <img> so the shot (and print) see the bitmap.
        list.forEach(function(c){
          if (!c.classList.contains('d-pdf-ready')) return;
          try {
            var img = new Image();
            img.src = c.toDataURL('image/png');
            img.alt = c.getAttribute('aria-label') || '';
            img.className = 'd-pdf-raster';
            img.style.width = c.style.width;
            img.style.height = c.style.height;
            img.style.maxWidth = '100%';
            img.style.maxHeight = '100%';
            c.parentNode.replaceChild(img, c);
          } catch (e) {}
        });
        return;
      }
      setTimeout(poll, 50);
    })();
  });
})();
</script>
</body>"""


def make_shot_copy(*, probe: bool = False, fragments: bool = False) -> Path:
    """Deck copy with wait-for-pdf (and optional probe / fragments) injects."""
    html = HTML.read_text(encoding="utf-8")
    inject = WAIT_PDF.replace("</body>", "")
    if fragments:
        inject += SHOW_FRAGMENTS.replace("</body>", "")
    if probe:
        inject += PROBE.replace("</body>", "")
    target = ROOT / "_probe.html"
    target.write_text(html.replace("</body>", inject + "</body>"), encoding="utf-8")
    return target


def shoot(browser: str, index: int, width: int, height: int, budget: int,
          source: Path | None = None) -> Path | None:
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"slide-{index:03d}.png"
    if target.exists():
        target.unlink()
    url = (source or HTML).resolve().as_uri() + f"#/{index}"
    cmd = [
        browser,
        "--headless=new",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--allow-file-access-from-files",
        "--use-gl=angle",
        "--enable-webgl",
        f"--virtual-time-budget={budget}",
        f"--window-size={width},{height}",
        f"--screenshot={target}",
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not target.exists():
        print(f"  slide {index}: no image ({res.stderr.strip()[:160]})", file=sys.stderr)
        return None
    print(f"  slide {index:>3} -> {target.relative_to(ROOT)}  ({target.stat().st_size // 1024} KB)")
    return target


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("slides", nargs="*", type=int, help="slide indices")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--budget", type=int, default=12000, help="virtual time budget in ms")
    ap.add_argument("--probe", action="store_true",
                    help="overlay computed geometry of the slide shell")
    ap.add_argument("--fragments", action="store_true",
                    help="reveal every fragment before capturing (for staggered builds)")
    args = ap.parse_args()

    if not HTML.exists():
        print("render the deck first: quarto render defense.qmd", file=sys.stderr)
        return 1
    browser = find_browser()
    if not browser:
        print("no Chrome/Edge found", file=sys.stderr)
        return 1

    indices = list(range(slide_count())) if args.all else (args.slides or [0])
    source = make_shot_copy(probe=args.probe, fragments=args.fragments)
    tags = ["wait-pdf"]
    if args.probe:
        tags.append("probe")
    if args.fragments:
        tags.append("fragments")
    print(f"{Path(browser).name}, {len(indices)} slide(s) ({', '.join(tags)})")
    ok = 0
    for i in indices:
        if shoot(browser, i, args.width, args.height, args.budget, source):
            ok += 1
    if source:
        source.unlink(missing_ok=True)
    return 0 if ok == len(indices) else 1


if __name__ == "__main__":
    raise SystemExit(main())
