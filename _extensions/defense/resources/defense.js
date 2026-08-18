/* Chrome for the defense deck: nav bar, banner logo, footer, page counter.
 *
 * The chrome is mounted inside `.slides` rather than `.reveal` so that its px
 * values are slide units and it scales with the deck. Reveal only ever queries
 * `.slides > section`, so an extra div sibling is inert.
 *
 * Page numbering is ours rather than reveal's because consecutive slides that
 * share a `data-page-group` (a sequential PDF walk-through) must all report the
 * same number, and the title slide and backup slides are excluded from the total.
 */
(function () {
  "use strict";

  var CFG = window.DEFENSE_DECK || {};
  var deck = CFG.deck || {};
  var nav = CFG.nav || [];
  var strings = CFG.strings || {};

  var pageOf = new WeakMap();
  var totalPages = 0;
  var chapterFirstSlide = {};
  var chrome = {};

  function el(tag, cls, html) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  }

  function isPrinting() {
    var c = document.documentElement.classList;
    return c.contains("print-pdf") || c.contains("reveal-print");
  }

  // -------------------------------------------------------------------------
  // Build
  // -------------------------------------------------------------------------
  function buildBrandLogos() {
    // Right-aligned strip inside the nav banner. Accepts banner_logos list or a
    // legacy single banner_logo. Height is CSS-driven (80% of the banner = 10%
    // top/bottom margin); per-logo `height` in deck.yml is ignored here.
    var logos = deck.banner_logos;
    if (!logos || !logos.length) {
      var one = deck.banner_logo;
      logos = one && one.src ? [one] : [];
    }
    var wrap = el("div", "d-brand-logos");
    logos.forEach(function (logo) {
      if (!logo || !logo.src) return;
      var img = document.createElement("img");
      img.src = logo.src;
      img.alt = "";
      wrap.appendChild(img);
    });
    return wrap;
  }

  function buildChrome() {
    var banner = el("div", "d-chrome d-banner");
    var navEl = el("div", "d-nav");

    // Only chapters that actually have slides (enabled-but-not-included chapters
    // otherwise leave dead nav segments after a partial defense.qmd).
    var present = {};
    if (window.Reveal && Reveal.getSlides) {
      Reveal.getSlides().forEach(function (s) {
        if (s.dataset && s.dataset.chapter) present[String(s.dataset.chapter)] = true;
      });
    }
    var navItems = nav.filter(function (ch) {
      return present[String(ch.number)];
    });
    if (!navItems.length) navItems = nav;

    navItems.forEach(function (ch) {
      var item = el("div", "d-nav-item");
      item.dataset.chapter = String(ch.number);
      item.appendChild(el("span", "d-nav-num", String(ch.number)));
      if (ch.short) item.appendChild(el("span", "d-nav-label", ch.short));
      item.addEventListener("click", function () {
        var target = chapterFirstSlide[String(ch.number)];
        if (target && window.Reveal) {
          var idx = Reveal.getIndices(target);
          Reveal.slide(idx.h, idx.v);
        }
      });
      navEl.appendChild(item);
    });
    banner.appendChild(navEl);
    banner.appendChild(buildBrandLogos());

    var footer = el("div", "d-chrome d-footer");
    var talk = deck.talk || {};
    footer.appendChild(el("div", "d-footer-title", talk.footer || talk.title || ""));
    var page = el("div", "d-footer-page", "");
    footer.appendChild(page);

    chrome = { banner: banner, brand: null, nav: navEl, footer: footer, page: page };

    var slides = document.querySelector(".reveal .slides");
    if (!slides) return;
    slides.appendChild(banner);
    slides.appendChild(footer);
  }

  // -------------------------------------------------------------------------
  // Page numbering
  // -------------------------------------------------------------------------
  function numberPages() {
    var slides = window.Reveal ? Reveal.getSlides() : [];
    var n = 0;
    var lastGroup = null;

    slides.forEach(function (s) {
      var skip = s.dataset.nopage === "1" || s.classList.contains("d-title-slide");
      if (skip) {
        pageOf.set(s, null);
        lastGroup = null;
        return;
      }
      var group = s.dataset.pageGroup || null;
      if (group && group === lastGroup) {
        pageOf.set(s, n);
      } else {
        n += 1;
        pageOf.set(s, n);
      }
      lastGroup = group;

      var ch = s.dataset.chapter;
      if (ch && !chapterFirstSlide[ch]) chapterFirstSlide[ch] = s;
    });

    totalPages = n;

    // Chapters whose slides are all backup still deserve a nav target.
    slides.forEach(function (s) {
      var ch = s.dataset.chapter;
      if (ch && !chapterFirstSlide[ch]) chapterFirstSlide[ch] = s;
    });
  }

  // -------------------------------------------------------------------------
  // Per-slide update
  // -------------------------------------------------------------------------
  function footerTextFor(slide) {
    if (slide.dataset.backup === "1") {
      var label = strings.backup || "Backup";
      var ch = slide.dataset.chapter;
      return ch ? label + " &middot; Ch. " + ch : label;
    }
    var p = pageOf.get(slide);
    if (p == null) return "";
    return p + "/" + totalPages;
  }

  function update(slide) {
    if (!slide) return;
    var revealEl = document.querySelector(".reveal");
    var onTitle = slide.classList.contains("d-title-slide");
    if (revealEl) revealEl.classList.toggle("on-title-slide", onTitle);
    if (onTitle) return;

    if (chrome.page) chrome.page.innerHTML = footerTextFor(slide);

    var current = slide.dataset.chapter || "";
    var seen = true;
    Array.prototype.forEach.call(chrome.nav ? chrome.nav.children : [], function (item) {
      var num = item.dataset.chapter;
      item.classList.toggle("active", num === current);
      item.classList.toggle("visited", seen && num !== current);
      item.classList.toggle("is-backup", num === current && slide.dataset.backup === "1");
      if (num === current) seen = false;
    });
  }

  // -------------------------------------------------------------------------
  // Print: the single chrome instance can't span pages, so clone it per slide.
  // -------------------------------------------------------------------------
  function materializeForPrint() {
    var slides = Reveal.getSlides();
    slides.forEach(function (s) {
      if (s.classList.contains("d-title-slide")) return;
      var banner = chrome.banner.cloneNode(true);
      var footer = chrome.footer.cloneNode(true);
      var current = s.dataset.chapter || "";
      Array.prototype.forEach.call(banner.querySelectorAll(".d-nav-item"), function (item) {
        var num = item.dataset.chapter;
        item.classList.toggle("active", num === current);
      });
      var page = footer.querySelector(".d-footer-page");
      if (page) page.innerHTML = footerTextFor(s);
      s.appendChild(banner);
      s.appendChild(footer);
    });
    if (chrome.banner.parentNode) chrome.banner.parentNode.removeChild(chrome.banner);
    if (chrome.footer.parentNode) chrome.footer.parentNode.removeChild(chrome.footer);
  }

  // -------------------------------------------------------------------------
  // Chapter outline: shrink to fit rather than overflow the slide.
  //
  // The theme is tuned so that the documented maximum (one heading plus two
  // citation lines per chapter) fits outright. Longer chapter titles or an extra
  // paper would otherwise spill past the footer, so scale the whole outline down
  // uniformly. Every outline slide holds identical content, so they all land on
  // the same factor and the deck stays visually consistent.
  // -------------------------------------------------------------------------
  var MIN_FIT = 0.6;

  function fitOutlines() {
    var outlines = document.querySelectorAll(".d-outline");
    Array.prototype.forEach.call(outlines, function (o) {
      var box = o.closest(".slide-body") || o.parentNode;
      // Slides that are not on screen have no layout, so they are measured when
      // they become current instead.
      if (!box || !box.clientHeight) return;
      o.style.setProperty("--d-outline-fit", 1);
      // scrollHeight ignores the transform, so this is the untransformed height.
      var need = o.scrollHeight;
      var avail = box.clientHeight;
      if (!need || !avail) return;
      var k = need > avail ? Math.max(MIN_FIT, avail / need) : 1;
      o.style.setProperty("--d-outline-fit", k.toFixed(4));
    });
  }

  // Scale the brick-stagger pack so a large outline_icon_stagger still fits the
  // right-hand column. Transform is ignored by offsetWidth, so measure at fit=1.
  function fitStaggerPacks() {
    var packs = document.querySelectorAll(".d-outline-icons-pack");
    Array.prototype.forEach.call(packs, function (pack) {
      var box = pack.parentNode; // .d-outline-icons.is-stagger
      if (!box || !box.clientWidth || !box.clientHeight) return;
      pack.style.setProperty("--d-stagger-fit", 1);
      var needW = pack.offsetWidth;
      var needH = pack.offsetHeight;
      if (!needW || !needH) return;
      var kx = box.clientWidth / needW;
      var ky = box.clientHeight / needH;
      var k = Math.min(1, kx, ky);
      if (k < MIN_FIT) k = MIN_FIT;
      pack.style.setProperty("--d-stagger-fit", k.toFixed(4));
    });
  }

  function fitLayout() {
    fitOutlines();
    fitStaggerPacks();
  }

  // -------------------------------------------------------------------------
  // PDF pages → canvas (pdf.js). Reveal CSS-scales .slides, which softens
  // bitmaps; painting at Reveal.getScale()*devicePixelRatio keeps pages sharp
  // and avoids Chrome's <object> PDF viewer chrome.
  //
  // Zero-lag transitions require warm paint at the *same* CSS box size the
  // on-screen frame will use. Off-screen frames report 0×0, so we remember the
  // first measured on-screen .d-pdf-frame and reuse it for every warm paint.
  // -------------------------------------------------------------------------
  var pdfDocCache = {};
  var pdfRenderToken = new WeakMap();
  var pdfWarmStarted = false;
  var measuredPdfFrame = null; // { w, h } from a real on-screen .d-pdf-frame

  function pdfLib() {
    var lib = window.pdfjsLib || window["pdfjs-dist/build/pdf"] || null;
    if (lib && lib.GlobalWorkerOptions && !lib._defenseWorkerConfigured) {
      lib.GlobalWorkerOptions.workerSrc = "_generated/pdfjs/pdf.worker.min.js";
      lib._defenseWorkerConfigured = true;
    }
    return lib;
  }

  function loadPdf(src) {
    if (pdfDocCache[src]) return pdfDocCache[src];
    var lib = pdfLib();
    if (!lib) return Promise.reject(new Error("pdf.js missing"));
    pdfDocCache[src] = lib.getDocument({ url: src }).promise;
    return pdfDocCache[src];
  }

  function pdfPixelScale() {
    var slideScale = window.Reveal && Reveal.getScale ? Reveal.getScale() : 1;
    if (!isFinite(slideScale) || slideScale <= 0) slideScale = 1;
    var dpr = window.devicePixelRatio || 1;
    // Never paint below 1× slide CSS pixels — headless / small windows use
    // scale<1 and would otherwise look soft even after a successful render.
    return Math.max(slideScale, 1) * dpr;
  }

  function pdfLayoutKey(boxW, boxH, pixelScale) {
    return Math.round(boxW) + "x" + Math.round(boxH) + "@" + pixelScale.toFixed(3);
  }

  // Mirror theme.scss: section padding + title band. Used so we can warm-paint
  // while still on the title slide (off-screen frames report 0×0).
  function cssDerivedPdfFrame() {
    var cfg = (window.Reveal && Reveal.getConfig && Reveal.getConfig()) || {};
    var sw = cfg.width || 1600;
    var sh = cfg.height || 900;
    var padX = 64;
    var banner = 76 + 8;
    var footer = 54 + 6;
    var title = Math.ceil(46 * 1.12) + 26;
    return {
      w: Math.max(320, sw - 2 * padX),
      h: Math.max(240, sh - banner - footer - title),
      fromCss: true,
    };
  }

  function invalidatePdfKeys() {
    var nodes = document.querySelectorAll("canvas.d-pdf-canvas");
    Array.prototype.forEach.call(nodes, function (c) {
      delete c.dataset.pdfKey;
    });
  }

  function frameBox(frame) {
    var w = frame.clientWidth;
    var h = frame.clientHeight;
    if (w >= 4 && h >= 4) {
      if (!measuredPdfFrame || measuredPdfFrame.fromCss) {
        var prev = measuredPdfFrame;
        measuredPdfFrame = { w: w, h: h, fromCss: false };
        // CSS seed was wrong enough that warm paints would miss — redo them.
        if (
          prev &&
          prev.fromCss &&
          (Math.abs(prev.w - w) > 2 || Math.abs(prev.h - h) > 2)
        ) {
          invalidatePdfKeys();
          warmPdfCanvases(currentSlideRoot());
        }
      }
      return { w: measuredPdfFrame.w, h: measuredPdfFrame.h };
    }
    if (!measuredPdfFrame) measuredPdfFrame = cssDerivedPdfFrame();
    return { w: measuredPdfFrame.w, h: measuredPdfFrame.h };
  }

  function renderPdfCanvas(canvas, opts) {
    opts = opts || {};
    var src = canvas.getAttribute("data-pdf-src");
    if (!src) return Promise.resolve();
    var frame = canvas.parentElement;
    if (!frame) return Promise.resolve();

    var pixelScale = pdfPixelScale();
    var box = frameBox(frame);
    var boxW = box.w;
    var boxH = box.h;

    var key = pdfLayoutKey(boxW, boxH, pixelScale);
    var ready = canvas.classList.contains("d-pdf-ready") && canvas.width > 0;
    if (!opts.force && canvas.dataset.pdfKey === key && ready) {
      return Promise.resolve();
    }

    var token = (pdfRenderToken.get(canvas) || 0) + 1;
    pdfRenderToken.set(canvas, token);

    return loadPdf(src)
      .then(function (pdf) {
        return pdf.getPage(1);
      })
      .then(function (page) {
        if (pdfRenderToken.get(canvas) !== token) return null;
        var base = page.getViewport({ scale: 1 });
        var fit = Math.min(boxW / base.width, boxH / base.height);
        if (!isFinite(fit) || fit <= 0) return null;
        var cssW = base.width * fit;
        var cssH = base.height * fit;
        var viewport = page.getViewport({ scale: fit * pixelScale });
        var tw = Math.max(1, Math.floor(viewport.width));
        var th = Math.max(1, Math.floor(viewport.height));
        // Paint off-screen first, then swap — avoids a blank frame when
        // replacing an already-visible canvas (setting width clears pixels).
        var target = canvas;
        var scratch = null;
        if (ready) {
          scratch = document.createElement("canvas");
          scratch.width = tw;
          scratch.height = th;
          target = scratch;
        } else {
          canvas.width = tw;
          canvas.height = th;
        }
        canvas.style.width = cssW + "px";
        canvas.style.height = cssH + "px";
        var ctx = target.getContext("2d", { alpha: false });
        // pdf.js mutates the context transform; reset so a reused canvas cannot
        // accumulate a second Y-flip (which shows up as upside-down pages).
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, tw, th);
        return page.render({
          canvasContext: ctx,
          viewport: viewport,
          intent: "display",
        }).promise.then(function () {
          if (pdfRenderToken.get(canvas) !== token) return;
          if (scratch) {
            canvas.width = tw;
            canvas.height = th;
            var dst = canvas.getContext("2d", { alpha: false });
            dst.setTransform(1, 0, 0, 1, 0, 0);
            dst.drawImage(scratch, 0, 0);
          }
          canvas.dataset.pdfKey = key;
          canvas.classList.add("d-pdf-ready");
          canvas.classList.remove("d-pdf-failed");
        });
      })
      .catch(function (err) {
        console.warn("[defense] PDF render failed:", src, err);
        canvas.classList.add("d-pdf-failed");
        canvas.classList.remove("d-pdf-ready");
      });
  }

  function renderPdfCanvases(root) {
    if (!pdfLib()) return Promise.resolve();
    var scope = root || document;
    var list = scope.querySelectorAll
      ? scope.querySelectorAll("canvas.d-pdf-canvas")
      : [];
    var jobs = [];
    Array.prototype.forEach.call(list, function (canvas) {
      jobs.push(renderPdfCanvas(canvas));
    });
    return Promise.all(jobs);
  }

  function schedulePdfRender(root, after) {
    // Two rAFs: wait until reveal finishes applying its scale transform.
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () {
        renderPdfCanvases(root).then(function () {
          if (typeof after === "function") after();
        });
      });
    });
  }

  function warmPdfDocuments() {
    if (pdfWarmStarted || !pdfLib()) return;
    pdfWarmStarted = true;
    var seen = {};
    var nodes = document.querySelectorAll("canvas.d-pdf-canvas[data-pdf-src]");
    Array.prototype.forEach.call(nodes, function (canvas) {
      var src = canvas.getAttribute("data-pdf-src");
      if (!src || seen[src]) return;
      seen[src] = true;
      loadPdf(src).catch(function () { /* warm only */ });
    });
  }

  function pdfCanvasesPreferringGroup(slide) {
    var nodes = Array.prototype.slice.call(
      document.querySelectorAll("canvas.d-pdf-canvas[data-pdf-src]")
    );
    var group = slide && slide.dataset ? slide.dataset.pageGroup : null;
    if (!group) return nodes;
    var first = [];
    var rest = [];
    nodes.forEach(function (canvas) {
      var section = canvas.closest("section");
      if (section && section.dataset && section.dataset.pageGroup === group) {
        first.push(canvas);
      } else {
        rest.push(canvas);
      }
    });
    return first.concat(rest);
  }

  // Paint every PDF canvas in the background. Prefer the current pdfseq group
  // so arrowing through Motivation pages is already warm after the first page.
  function warmPdfCanvases(slide) {
    if (!pdfLib()) return;
    var nodes = pdfCanvasesPreferringGroup(slide || currentSlideRoot());
    var i = 0;
    var running = 0;
    var limit = 6;
    function pump() {
      while (running < limit && i < nodes.length) {
        (function (canvas) {
          running += 1;
          renderPdfCanvas(canvas).then(function () {
            running -= 1;
            pump();
          });
        })(nodes[i++]);
      }
    }
    pump();
  }

  function prefetchNeighborPdfs(slide) {
    if (!window.Reveal || !Reveal.getSlides) return;
    var slides = Reveal.getSlides();
    var idx = slides.indexOf(slide);
    if (idx < 0) return;

    // Prefer the rest of this pdfseq page-group, then ± neighbors.
    var group = slide.dataset ? slide.dataset.pageGroup : null;
    var targets = [];
    if (group) {
      slides.forEach(function (s, j) {
        if (j !== idx && s.dataset && s.dataset.pageGroup === group) targets.push(s);
      });
    }
    [idx + 1, idx + 2, idx - 1, idx + 3].forEach(function (j) {
      if (j >= 0 && j < slides.length && targets.indexOf(slides[j]) < 0) {
        targets.push(slides[j]);
      }
    });

    // Paint the whole current group in parallel (up to 6), then the rest.
    var groupTargets = group
      ? targets.filter(function (s) {
          return s.dataset && s.dataset.pageGroup === group;
        })
      : [];
    var otherTargets = targets.filter(function (s) {
      return groupTargets.indexOf(s) < 0;
    });

    function paintSlide(s) {
      return renderPdfCanvases(s);
    }

    var parallel = groupTargets.slice(0, 6).map(paintSlide);
    Promise.all(parallel).then(function () {
      var queue = groupTargets.slice(6).concat(otherTargets);
      var k = 0;
      function step() {
        if (k >= queue.length) return;
        var s = queue[k++];
        paintSlide(s).then(function () {
          if (window.requestIdleCallback) {
            window.requestIdleCallback(step, { timeout: 250 });
          } else {
            setTimeout(step, 16);
          }
        });
      }
      step();
    });
  }

  function currentSlideRoot() {
    return (window.Reveal && Reveal.getCurrentSlide && Reveal.getCurrentSlide()) || document;
  }

  // -------------------------------------------------------------------------
  // Video: play=auto on slide enter; play=click advances with right-arrow /
  // space in document order before the next slide.
  // -------------------------------------------------------------------------
  function slideVideos(slide, selector) {
    if (!slide || !slide.querySelectorAll) return [];
    return Array.prototype.slice.call(slide.querySelectorAll(selector));
  }

  function pauseVideos(list) {
    list.forEach(function (v) {
      try {
        v.pause();
      } catch (e) { /* ignore */ }
    });
  }

  function playVideo(v, reset) {
    if (!v) return;
    try {
      if (reset) v.currentTime = 0;
      var p = v.play();
      if (p && p.catch) p.catch(function () { /* autoplay policy */ });
    } catch (e) { /* ignore */ }
  }

  function resetClickVideos(slide) {
    slideVideos(slide, 'video[data-play-on="click"]').forEach(function (v) {
      delete v.dataset.played;
      try {
        v.pause();
        v.currentTime = 0;
      } catch (e) { /* ignore */ }
      v.classList.remove("d-vid-playing", "d-vid-played");
    });
  }

  function onSlideVideos(slide, prev) {
    if (prev && prev !== slide) {
      pauseVideos(slideVideos(prev, "video"));
      resetClickVideos(prev);
    }
    if (!slide) return;
    resetClickVideos(slide);
    // Auto: start every play=auto / data-autoplay video on this slide.
    slideVideos(slide, 'video[data-play-on="auto"], video[data-autoplay]').forEach(function (v) {
      playVideo(v, true);
      v.classList.add("d-vid-playing");
    });
  }

  function nextClickVideo(slide) {
    var vids = slideVideos(slide, 'video[data-play-on="click"]');
    for (var i = 0; i < vids.length; i++) {
      if (vids[i].dataset.played !== "1") return vids[i];
    }
    return null;
  }

  function playNextClickVideo(slide) {
    var vids = slideVideos(slide, 'video[data-play-on="click"]');
    var next = nextClickVideo(slide);
    if (!next) return false;
    vids.forEach(function (v) {
      if (v !== next) {
        try { v.pause(); } catch (e) { /* ignore */ }
        v.classList.remove("d-vid-playing");
      }
    });
    next.dataset.played = "1";
    next.classList.add("d-vid-played", "d-vid-playing");
    playVideo(next, true);
    return true;
  }

  function installVideoKeys() {
    // Capture phase so we can consume right-arrow / space before Reveal advances.
    document.addEventListener(
      "keydown",
      function (e) {
        if (e.defaultPrevented) return;
        if (e.altKey || e.ctrlKey || e.metaKey) return;
        var forward =
          e.key === "ArrowRight" ||
          e.key === "ArrowDown" ||
          e.key === " " ||
          e.key === "PageDown" ||
          e.key === "Enter";
        if (!forward) return;
        if (!window.Reveal || (Reveal.isOverview && Reveal.isOverview())) return;
        var slide = Reveal.getCurrentSlide && Reveal.getCurrentSlide();
        if (!slide) return;
        // Let Reveal handle real fragments first when any remain.
        if (slide.querySelector && slide.querySelector(".fragment:not(.visible)")) return;
        if (!nextClickVideo(slide)) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        playNextClickVideo(slide);
      },
      true
    );
  }

  // -------------------------------------------------------------------------
  // Boot
  // -------------------------------------------------------------------------
  function init() {
    buildChrome();
    numberPages();
    update(Reveal.getCurrentSlide());
    fitLayout();
    installVideoKeys();
    onSlideVideos(Reveal.getCurrentSlide(), null);
    warmPdfDocuments();
    // Seed the frame size from theme geometry so warm-paint can run even while
    // the title slide is showing (off-screen PDF frames are 0×0).
    if (!measuredPdfFrame) measuredPdfFrame = cssDerivedPdfFrame();
    schedulePdfRender(currentSlideRoot(), function () {
      prefetchNeighborPdfs(Reveal.getCurrentSlide());
      warmPdfCanvases(Reveal.getCurrentSlide());
    });
    Reveal.on("resize", function () {
      fitLayout();
      measuredPdfFrame = null;
      // Size changed — force a fresh paint of the current slide, then neighbors.
      var root = currentSlideRoot();
      var canvases = root.querySelectorAll
        ? root.querySelectorAll("canvas.d-pdf-canvas")
        : [];
      Array.prototype.forEach.call(canvases, function (c) {
        delete c.dataset.pdfKey;
        c.classList.remove("d-pdf-ready");
      });
      schedulePdfRender(root, function () {
        prefetchNeighborPdfs(Reveal.getCurrentSlide());
        warmPdfCanvases(Reveal.getCurrentSlide());
      });
    });

    Reveal.on("slidechanged", function (e) {
      update(e.currentSlide);
      fitLayout();
      onSlideVideos(e.currentSlide, e.previousSlide);
      schedulePdfRender(e.currentSlide, function () {
        prefetchNeighborPdfs(e.currentSlide);
      });
    });
    Reveal.on("overviewshown", function () {
      var r = document.querySelector(".reveal");
      if (r) r.classList.add("on-title-slide");
    });
    Reveal.on("overviewhidden", function () {
      update(Reveal.getCurrentSlide());
      schedulePdfRender(currentSlideRoot(), function () {
        prefetchNeighborPdfs(Reveal.getCurrentSlide());
      });
    });

    if (isPrinting()) {
      materializeForPrint();
      setTimeout(function () {
        schedulePdfRender(document);
      }, 200);
    }
  }

  function whenReady(cb) {
    if (window.Reveal && Reveal.isReady && Reveal.isReady()) return cb();
    if (window.Reveal && Reveal.on) return Reveal.on("ready", cb);
    setTimeout(function () {
      whenReady(cb);
    }, 40);
  }

  whenReady(init);
})();
