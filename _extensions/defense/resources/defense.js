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

    var logo = deck.banner_logo || {};
    var logoWrap = el("div", "d-banner-logo");
    if (logo.src) {
      var img = document.createElement("img");
      img.src = logo.src;
      img.alt = "";
      if (logo.height) img.style.height = logo.height + "rem";
      logoWrap.appendChild(img);
    }
    banner.appendChild(logoWrap);

    var footer = el("div", "d-chrome d-footer");
    var talk = deck.talk || {};
    footer.appendChild(el("div", "d-footer-title", talk.footer || talk.title || ""));
    var page = el("div", "d-footer-page", "");
    footer.appendChild(page);

    chrome = { banner: banner, nav: navEl, footer: footer, page: page };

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

  // -------------------------------------------------------------------------
  // Boot
  // -------------------------------------------------------------------------
  function init() {
    buildChrome();
    numberPages();
    update(Reveal.getCurrentSlide());
    fitOutlines();
    Reveal.on("resize", fitOutlines);

    Reveal.on("slidechanged", function (e) {
      update(e.currentSlide);
      fitOutlines();
    });
    Reveal.on("overviewshown", function () {
      var r = document.querySelector(".reveal");
      if (r) r.classList.add("on-title-slide");
    });
    Reveal.on("overviewhidden", function () {
      update(Reveal.getCurrentSlide());
    });

    if (isPrinting()) materializeForPrint();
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
