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

    nav.forEach(function (ch) {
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
  // -------------------------------------------------------------------------
  var pdfDocCache = {};
  var pdfRenderToken = new WeakMap();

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

  function renderPdfCanvas(canvas) {
    var src = canvas.getAttribute("data-pdf-src");
    if (!src) return;
    var frame = canvas.parentElement;
    if (!frame) return;

    var slideScale = window.Reveal && Reveal.getScale ? Reveal.getScale() : 1;
    if (!isFinite(slideScale) || slideScale <= 0) slideScale = 1;
    var dpr = window.devicePixelRatio || 1;
    // Never paint below 1× slide CSS pixels — headless / small windows use
    // scale<1 and would otherwise look soft even after a successful render.
    var pixelScale = Math.max(slideScale, 1) * dpr;

    // Frame box in slide coordinates (pre-scale).
    var boxW = frame.clientWidth;
    var boxH = frame.clientHeight;
    if (boxW < 4 || boxH < 4) return;

    var token = (pdfRenderToken.get(canvas) || 0) + 1;
    pdfRenderToken.set(canvas, token);

    loadPdf(src)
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
        canvas.width = Math.max(1, Math.floor(viewport.width));
        canvas.height = Math.max(1, Math.floor(viewport.height));
        canvas.style.width = cssW + "px";
        canvas.style.height = cssH + "px";
        var ctx = canvas.getContext("2d", { alpha: false });
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        return page.render({ canvasContext: ctx, viewport: viewport }).promise.then(function () {
          if (pdfRenderToken.get(canvas) !== token) return;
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
    if (!pdfLib()) return;
    var scope = root || document;
    var list = scope.querySelectorAll
      ? scope.querySelectorAll("canvas.d-pdf-canvas")
      : [];
    Array.prototype.forEach.call(list, renderPdfCanvas);
  }

  function schedulePdfRender(root) {
    // Two rAFs: wait until reveal finishes applying its scale transform.
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () {
        renderPdfCanvases(root);
      });
    });
  }

  function currentSlideRoot() {
    return (window.Reveal && Reveal.getCurrentSlide && Reveal.getCurrentSlide()) || document;
  }

  // -------------------------------------------------------------------------
  // Boot
  // -------------------------------------------------------------------------
  function init() {
    buildChrome();
    numberPages();
    update(Reveal.getCurrentSlide());
    fitLayout();
    // Only the visible slide: painting every PDF up front races the worker and
    // often leaves the current slide blank under headless / slow disks.
    schedulePdfRender(currentSlideRoot());
    Reveal.on("resize", function () {
      fitLayout();
      schedulePdfRender(currentSlideRoot());
    });

    Reveal.on("slidechanged", function (e) {
      update(e.currentSlide);
      fitLayout();
      schedulePdfRender(e.currentSlide);
    });
    Reveal.on("overviewshown", function () {
      var r = document.querySelector(".reveal");
      if (r) r.classList.add("on-title-slide");
    });
    Reveal.on("overviewhidden", function () {
      update(Reveal.getCurrentSlide());
      schedulePdfRender(currentSlideRoot());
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
