# Ph.D. Defense Slides — Project Plan & Requirements Tracker

Single source of truth for what this deck must do, how it is implemented, and what is
still open. Update this file whenever a requirement or design decision changes.

- **Stack:** Quarto + reveal.js, custom local extension at `_extensions/defense/`
- **Entry point:** `defense.qmd` (rendered with `format: defense-revealjs`)
- **Build:** `quarto render defense.qmd` (a pre-render script regenerates `_generated/`)

---

## 1. Locked design decisions

| # | Decision | Value |
|---|---|---|
| D1 | Citation format | `Chen, **Buckner** et al., *ICRA* 2023 — best paper` (venue italic, note after em-dash) |
| D2 | Paper labels | Chapter-scoped, e.g. `[2.1]`, `[NC.1]`; shown on outline, inline citations, and contributions slides |
| D3 | Own-name emphasis | **Bold** |
| D4 | Papers per chapter (layout budget) | Max **2** |
| D5 | Nav bar | Five numbered segments with short chapter names, active segment accent-filled, clickable to jump |
| D6 | Sequential PDF figures | One real slide per page, title repeated, no transition — but the footer page counter stays **fixed on one number** for the whole run |
| D7 | PDF rasterization | SVG (vector) by default, `format="png"` to force 300 DPI PNG, automatic PNG fallback if SVG conversion fails |
| D8 | Footer counter `x/y` | Main content only — title slide, chapter dividers' backup counterparts, and all backup slides are excluded from both `x` and `y` |
| D9 | Accent color | Neutral deep navy placeholder `#1F3A5F`, single variable in `config/deck.yml` |
| D10 | Body font | CMU Sans Serif, bundled as web fonts in the repo so it renders on any machine and in PDF export |
| D11 | Media model | One master PDF per figure family; pick a single page or a page list from the same file. `.mp4` video uses identical placement logic to images |
| D12 | Slide shell is a flex column | Set via reveal's `display: flex` config, **not** CSS — see § 2.3 |
| D13 | Outline slide titles | Generated transition slides are title-free (recovers 69px for the outline); the introduction's outline keeps its authored title and so renders ~9% smaller. Accepted asymmetry |
| D14 | Sequential outline build | First block visible on arrival so the slide is never blank; remaining blocks uncover one press at a time |
| D15 | Outline overflow | Scale-to-fit via `--d-outline-fit` (floor 0.6) rather than clipping or scrolling |
| D16 | "Not covered" | Outline slide only; no nav bar segment, no transition slide, no backup slides |
| D17 | Chapter icons | `chapters/NN-*/media/chpt_icon.{svg,png,jpg,webp,pdf}` — staggered + fragment-synced on the intro outline; single hero on each chapter opener |

---

## 2. Requirements → implementation map

### 2.1 Title slide
- [x] Big title at top
- [x] "Ph.D. Defense" in gray directly below
- [x] Large centered text box: candidate name + committee + university affiliation
- [x] Affiliation logos in a row at the bottom
- [x] Custom full-bleed background image

Implementation: `_extensions/defense/partials/title-slide.html` (Pandoc template partial),
driven by `config/deck.yml` → `title`, `subtitle`, `candidate`, `committee`, `affiliations`,
`logos`, `background`. **User must supply** the background image and logo files in
`extras/media/`.

### 2.2 Deck structure
- [x] Five chapters: 1 = Introduction, 2–5 = technical chapters
- [x] Each chapter can be independently disabled
- [x] A sixth pseudo-chapter, "Not covered", for papers that will not be discussed

Implementation: `config/chapters.yml` is the single source of truth (number, id, short name
for the nav bar, full title, bib keys, `enabled` flag). `defense.qmd` includes every chapter;
`deck.lua` deletes the blocks of any chapter whose `enabled` is `false` and drops it from the
nav bar and outline slide.

### 2.3 Every non-title slide
- [x] Nav bar above the slide title showing progression
- [x] Left-aligned bold slide title below the nav bar
- [x] Banner across the top with affiliation logo on the right
- [x] Content area in the middle, CMU Sans Serif
- [x] Footer: talk title bottom-left, `x/y` page counter bottom-right

Implementation: `defense.js` injects the nav bar, banner, and footer as fixed overlays outside
`.slides` and updates them on `slidechanged`. `deck.lua` wraps each slide's content in
`div.slide-body` so the content area is a flex box that vertically centers its contents in the
space left over by the nav bar, title, and footer. Layout constants live in `theme.scss`.

**Gotcha worth remembering:** the slide `<section>` itself must be a flex column for
`.slide-body` to grow into the leftover space, and a stylesheet *cannot* make it one. reveal.js
writes its `display` config value onto the active slide as an **inline style**, which beats any
CSS rule, so `display: flex` in `theme.scss` was silently ignored and every slide came out
top-aligned. The fix is `display: flex` under `revealjs:` in
`_extensions/defense/_extension.yml`, which Quarto forwards into `Reveal.initialize`.

### 2.4 Chapter outline slide
- [x] Lists chapters 2–5 as `Chapter X. Title` plus their papers (one line per citation)
- [x] Plus a "Not covered" block, max two lines
- [x] Appears at every chapter transition with the active chapter normal and the rest grayed
- [x] First appearance (in the introduction) uncovers each block sequentially

Implementation: `{{< outline >}}` for the introduction's sequential build,
`{{< chapter N >}}` at the top of each chapter's `main.qmd` for the graying transition slide.
Both render from the same `chapters.yml` data.

**Height budget (measured, not estimated).** The outline is the tightest layout in the deck, so
it is tuned against real numbers from `screenshot_slides.py --probe`. At a 1600×900 canvas the
content box is 660px tall on a title-less slide and 591px with a title, and the outline costs
roughly 65px per block plus 36px per citation line plus an 11px gap. The documented maximum
(5 blocks × 2 citation lines) therefore needs ~724px and does not fit at full size on a titled
slide. Two consequences:

1. The generated transition slide hides its `h2` (`Outline` would be redundant next to the
   outline itself) to buy back ~69px. With the placeholder content it lands at 652px in a 660px
   box, i.e. full size, no scaling.
2. `fitOutlines()` in `defense.js` is the safety net: when the content is taller than the box it
   sets `--d-outline-fit` to `available / needed` (floor 0.6) and the outline scales about its
   center. This is why the introduction's outline, which keeps its authored title and so gets the
   smaller 591px box, renders ~9% smaller than the transition slides. Every outline slide holds
   identical content, so they all resolve to the same factor within a given context.

The introduction's sequential build leaves the first block un-fragmented so the slide is never
blank on arrival; the remaining blocks uncover one press at a time.

### 2.5 Extra slides
- [x] "Next Chapter: {company}" slide → `extras/next-chapter.qmd`
- [x] Acknowledgements with photo collage → `extras/acknowledgements.qmd`, `{{< collage >}}`
- [x] Backup: one divider slide per chapter, then arbitrarily many backup slides

### 2.6 Repository layout
```
defense.qmd                    top level; includes chapters, toggles live in chapters.yml
config/                        deck.yml, chapters.yml, contributions.yml, macros.tex
bib/references.bib
chapters/NN-name/main.qmd      main content
chapters/NN-name/backup.qmd    backup content + auto contributions slides
chapters/NN-name/media/        externally supplied media for that chapter
extras/media/                  title background, logos, collage, next-chapter assets
_extensions/defense/           format, filters, theme, JS, fonts, title partial
scripts/prepare.py             pre-render: bib + config -> _generated/
_generated/                    derived artifacts (git-ignored)
```

### 2.7 Custom tooling
- [x] **Sequential figure display** — `{{< pdfseq file.pdf pages="1-6" >}}`; point at the PDF
      once, specify placement via the same arguments as `{{< fig >}}`
- [x] **Single page from a master PDF** — `{{< fig file.pdf page=4 >}}`
- [x] **Video** — `{{< vid clip.mp4 >}}`, same placement arguments
- [x] **Citation management** — `{{< cite key >}}` reading `bib/references.bib`; shows year,
      first author or all authors up to and including you (bolded), optional short venue and
      optional note
- [x] **Math macros** — `config/macros.tex`, injected into MathJax for every slide

### 2.8 Content layout
- [x] Image alone → centered in the space remaining after nav bar, title, and footer
- [x] Text + images → images horizontally centered above/below the text with user-specified
      padding (`pad`, `pad-top`, `pad-bottom` arguments)

### 2.9 Backup contributions slides
- [x] One slide per cited paper per chapter: full title, full author list, venue, year, plus a
      list of your contributions, labeled `[2.1]` etc. for Q&A backreferencing

Implementation: `{{< contributions N >}}`; content comes from `config/contributions.yml`
keyed by bib key.

---

## 3. Custom syntax reference (quick)

| Syntax | Purpose |
|---|---|
| `{{< chapter 3 >}}` | Chapter transition slide + binds following slides to chapter 3 |
| `{{< outline >}}` | Full outline slide, sequential reveal (introduction) |
| `{{< cite key >}}` | Inline citation |
| `{{< cite key venue=false note="submitted" >}}` | Citation with overrides |
| `{{< fig path >}}` | Centered figure (png/jpg/svg/pdf) |
| `{{< fig path page=3 width=80% >}}` | One page of a master PDF |
| `{{< pdfseq path pages="2-7" >}}` | One slide per page, fixed page counter |
| `{{< vid path autoplay=true loop=true >}}` | Centered video |
| `{{< collage extras/media/collage >}}` | Photo grid from a folder |
| `{{< backup >}}` | Starts the backup region |
| `{{< backup-divider 3 >}}` | Backup divider slide for chapter 3 |
| `{{< contributions 3 >}}` | Auto contributions slides for chapter 3's papers |

---

## 4. Open items / needs user input

| Item | Status |
|---|---|
| Dissertation title, chapter titles, committee names, university | Placeholders in `config/deck.yml` and `config/chapters.yml` |
| Title-slide background image | Placeholder generated; replace `extras/media/title-background.png` |
| Affiliation logos | Placeholders generated; replace `extras/media/logo-*.png` |
| Real `bib/references.bib` | Placeholder entries in place |
| Accent color / institutional palette | Navy placeholder, see `config/deck.yml` |
| Next-chapter company name and logo | Placeholder |
| Acknowledgements collage photos | Drop files in `extras/media/collage/` |

All layout and behavior questions are resolved (see D12–D16). Everything remaining is content you
supply; the deck renders and passes all checks with placeholders in the meantime.

## 5. Deferred / possible later revisions
- Nav bar visual treatment is explicitly a first pass, per user; revisit after content exists.
- Speaker-notes and PDF-export passes not yet tuned.
- Outline typography is tuned to the current placeholder content with ~8px of headroom. Real
  chapter titles long enough to wrap will trip the scale-to-fit fallback (D15); if that reads as
  too small, the lever is `short:`-style shorter titles on the outline rather than more shrinking.
