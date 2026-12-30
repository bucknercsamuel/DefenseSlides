# Ph.D. Defense Slides

A Quarto/reveal.js deck with a custom extension for a defense talk: fixed chrome (nav bar,
affiliation banner, footer page counter), a data-driven chapter outline, a citation formatter
that reads your `.bib`, sequential PDF walkthroughs, and auto-generated contributions slides for
the Q&A.

`PROJECT.md` tracks requirements, design decisions, and open items. This file is the usage
reference.

## Quick start

```bash
quarto render defense.qmd          # writes defense.html
python scripts/verify_deck.py      # structural checks on the rendered deck
```

Open `defense.html` in a browser. Press `?` for reveal.js keybindings, `s` for speaker notes,
`e` for print view (then print to PDF).

### Requirements

| Tool | Why | Notes |
|---|---|---|
| Quarto ≥ 1.4 | renders the deck | `winget install Posit.Quarto` |
| Python ≥ 3.9 | pre-render script | no third-party packages needed |
| Pillow | placeholder asset generation only | `pip install pillow` |
| `pdftocairo` / `pdftoppm` | converts PDF pages to SVG/PNG | ships with poppler; part of most TeX installs |

## What to edit

Everything you routinely change lives in `config/` and the chapter folders. You should not need
to touch `_extensions/`.

```
config/deck.yml           title, your name, committee, logos (`title_logos` + `banner_logos`), theme colors, fonts, strings
config/chapters.yml       the spine: chapter titles, nav labels, papers, enable/disable
config/contributions.yml  bullet points per paper for the backup contributions slides
config/macros.tex         your \newcommand math macros
bib/references.bib        citations
defense.qmd              top-level include list
chapters/NN-name/
  main.qmd                the chapter's slides
  backup.qmd              the chapter's backup slides
  media/                  that chapter's figures, PDFs, videos
extras/media/             title background, logos, collage photos
```

### Turning a chapter off

Set `enabled: false` on that chapter in `config/chapters.yml`. It disappears from the nav bar,
the outline, and the page count; the remaining chapters keep their own numbers.

## Media paths

Media is referenced with an `@` alias so you only ever point at the top-level file and never
write a relative path that breaks when a slide moves:

| Alias | Resolves to |
|---|---|
| `@2/pipeline.pdf` | `chapters/02-chapter02/media/pipeline.pdf` (by chapter number) |
| `@chapter02/pipeline.pdf` | the same, by chapter `id` |
| `@extras/logo-next.png` | `extras/media/logo-next.png` |

Plain relative paths still work. `verify_deck.py` fails if any referenced file is missing, so a
typo never silently ships as a blank slide.

## Shortcode reference

### Citations — `{{< cite >}}`

```markdown
Our earlier result {{< cite buckner2023alpha >}} showed this.
{{< cite buckner2024beta venue="RA-L" note="best paper" >}}
```

Renders as `Chen, **Buckner** et al., *ICRA* 2023 — best paper`. The rules:

- Authors are truncated **at your name**: every author up to and including you, then `et al.`
  If you are not on the paper, only the first author is shown. Your name is bolded.
- `venue` is the short tag you want on the slide (`ICRA`), not the bib entry's full
  `booktitle`. Set it once as `shortvenue` in the bib entry, or per-citation here.
- `note` is free text for `submitted`, `in preparation`, `best paper`, and so on. Set it once as
  `status` in the bib entry, or per-citation here.
- Papers listed in `chapters.yml` also get a stable label — `[2.1]` is the first paper of
  chapter 2, `[NC.1]` the first not-covered paper — so you can point the committee at a specific
  line of the outline. Defaults come from `citations:` in `deck.yml`.

### The chapter outline — `{{< outline >}}` and `{{< chapter N >}}`

Both render the same outline from `chapters.yml`, so the two never drift.

```markdown
{{< outline reveal=sequential >}}   in the introduction: uncovers one chapter per press
{{< chapter 3 >}}                   at the top of a chapter's main.qmd
```

`{{< chapter N >}}` emits the transition slide with chapter N active and the rest grayed, and
binds every following slide to chapter N for the nav bar. Put it once at the top of each
`main.qmd`. `{{< closing >}}` ends the run, so the slides after it (next chapter,
acknowledgements) highlight no segment.

The outline is the tightest layout in the deck. It is tuned for **5 blocks × (1 title line + 2
citation lines)**; past that it scales itself down to fit rather than running off the slide. Keep
`short:` labels to about two words so the nav bar stays on one line.

**Chapter icons.** Drop a file named `chpt_icon.{svg,png,jpg,webp,pdf}` in each technical
chapter's `media/` folder (chapters 2–5). On the introduction outline they form a brick stagger
on the right and uncover in lockstep with each chapter row. On each chapter's opening outline
slide, that chapter's icon alone sits on the right. Configure in `config/deck.yml` under
`layout:`:

```yaml
outline_icon_stagger: "160px"       # icon size
outline_icon_stagger_x: "24px"      # horizontal gap (left column ↔ right column)
outline_icon_stagger_y: "0px"       # vertical gap between left-column pairs
outline_icon_hero: "400px"          # chapter-opener single icon
```

With `stagger_y: 0`, icon 2 starts halfway down icon 1 (on the right), icon 3 starts at the
bottom of icon 1 (on the left), icon 4 halfway down icon 3 (on the right). If the pack is
larger than the column, it scales down uniformly to fit. Icons are assumed square and shown
with `object-fit: contain` (no cropping). PDF icons use page 1 via the usual conversion path.

### Figures — `{{< fig >}}`

```markdown
{{< fig @2/results.png >}}                          centered, 80% wide
{{< fig @2/master.pdf page=3 width=60% >}}          one page out of a master PDF
{{< fig @2/plot.pdf width=70% pad-top=2rem pad-bottom=1rem >}}
```

A figure alone on a slide is centered in the space left over by the nav bar, title, and footer.
Mixed with text, it is horizontally centered with `pad-top`/`pad-bottom` of clear space (default
`media.default_pad`). PDF pages default to a **single-page PDF painted onto a canvas** via pdf.js
(`media.pdf_format: pdf`) so the page stays sharp under reveal.js’s CSS scale, keeps PowerPoint
gradients intact, and fills the media box. Override per shortcode with `format="svg"` or
`format="png"`. Prefer SVG for clean vector figures; PNG is a last resort (bitmaps go soft under
reveal’s transform even at high `pdf_dpi`). `media.pdf_trim` (default `false`) can crop near-white
page margins when you explicitly want that; leave it off to preserve the full PDF page size.

### Sequential PDF walkthrough — `{{< pdfseq >}}`

```markdown
{{< pdfseq @2/pipeline.pdf >}}              one slide per page, all pages
{{< pdfseq @2/pipeline.pdf pages="2-5" >}}  a range
{{< pdfseq @2/pipeline.pdf pages="1,4,7" >}} an explicit list
```

Point at the PDF once; you get one slide per page, each inheriting the enclosing slide's title,
and the whole run shares a **single footer page number** so a five-page build does not inflate
the count. Use `{{< fig ... page=N >}}` when you want just one page of that same master PDF.

**Final pages only.** Set `final_pages_only: true` in `config/deck.yml` to show only the last page
of each sequence (and the full outline at once). Backup slides keep every page; add `keep=all` to a
`pdfseq` to exempt it too. The GitHub Pages deploy always turns this on. For a one-off render, set
`DEFENSE_FINAL_PAGES_ONLY=true` (or `false`), which overrides the config.

### Video — `{{< vid >}}`

```markdown
{{< vid @4/rollout.mp4 width=70% controls=true >}}
{{< vid @4/rollout.mp4 width=70% play=auto loop=true >}}
{{< vid @5/tile-a.mp4 width=70% play=click loop=true >}}
```

Same placement, width, and padding arguments as `{{< fig >}}`. Playback modes:

| `play=` | Behavior |
|---|---|
| `manual` (default) | You press play on the controls |
| `auto` | Starts when you navigate to the slide (`data-autoplay=true` is an alias) |
| `click` | Right-arrow / space plays videos on the slide in document order; after the last one, the next advance leaves the slide |

Click/auto videos default to muted (browser autoplay policy) and hide controls unless you set `controls=true`.

### Video grid — `{{< vidgrid >}}`

```markdown
{{< vidgrid
  cols=2
  srcs="@5/tile-a.mp4,@5/tile-b.mp4,@5/tile-c.mp4,@5/tile-d.mp4"
  titles="Mode A|Mode B|Mode C|Mode D"
  play=click
  loop=true
>}}
```

A CSS grid of videos. Prefer `|` in `titles` if a title contains a comma. `play=click` walks the cells in `srcs` order.

### Collage — `{{< collage >}}`

```markdown
{{< collage @extras/collage cols=4 >}}
```

Every image in the folder, in filename order, as a grid. Also accepts a comma-separated list.

### Extras and backup

```markdown
{{< next-chapter >}}          reads next_chapter: from deck.yml
{{< backup >}}                everything after this is backup: excluded from the page count
{{< backup-divider 3 >}}      "Chapter 3" divider inside the backup section
{{< contributions 3 >}}       one slide per paper in chapter 3, from contributions.yml
```

`{{< contributions N >}}` generates a slide per paper with the full title, full author list,
venue, year, pages, your role, and your bullet points from `config/contributions.yml`, each
tagged with the same `[3.1]` label used on the outline. That label is the fastest way to jump to
the right slide during questions.

The entry point is `defense.qmd`. It `{{< include >}}`s each chapter's `main.qmd` (and,
after `{{< backup >}}`, each `backup.qmd`).

**Do not put Quarto shortcode syntax (`{{< ... >}}`) inside HTML comments.** Two separate problems:

1. Quarto still expands shortcodes inside `<!-- ... -->` — including in file-header
   comments — so example `{{< collage >}}` / `{{< next-chapter >}}` lines become real slides.
2. HTML comments cannot contain `--`. A nested `<!--` or a markdown `====` underline will
   break the comment and leak junk slides into the deck (setext headings, empty slides).

To skip a chapter: set `enabled: false` in `config/chapters.yml`, or delete/omit the
`{{< include ... >}}` line from `defense.qmd` (keep a note in `PROJECT.md` if you want).
Do not comment the include out.
## Math macros

Put `\newcommand` definitions in `config/macros.tex`; they are injected into MathJax and
available on every slide.

```tex
\newcommand{\Prob}{\mathbb{P}}
\newcommand{\bx}{\boldsymbol{x}}
```

## Page numbering

The footer counts **main slides only**. The title slide is excluded, backup slides are excluded
(they show `Backup · Ch. N` instead), and each `pdfseq` run counts once. So `y` in `x/y` is the
number of slides the committee will actually be walked through.

## Fonts

The deck uses CMU Sans Serif. `python scripts/install_fonts.py` finds the faces on your machine
and copies them into `assets/fonts/`, and `fonts.embed: true` in `deck.yml` inlines them as
base64 so the deck looks identical on the presentation machine. Set `embed: false` for a much
smaller HTML file if you will only ever present locally.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/prepare.py` | Pre-render step, run automatically by Quarto. Parses the bib and config into `_generated/deck.json`, converts PDF pages, builds the font CSS. |
| `scripts/verify_deck.py` | Structural checks on `defense.html`: leaked shortcode syntax, chapter binding, page numbering, missing media, and a slide-by-slide inventory. Run it after every render. A citation whose bib key does not resolve is a hard failure, unless the key is listed in `PENDING_CITES` at the top of the script, in which case it is reported as `[todo]` — that is how a deliberate placeholder stays visible without masking a citation that broke by accident. |
| `scripts/screenshot_slides.py` | Renders slides to PNG for visual review: `python scripts/screenshot_slides.py 5 12` or `--all`. Add `--probe` to overlay the computed geometry of the slide shell (box heights, flex properties, overflow) which is how the layout was tuned. |
| `scripts/install_fonts.py` | Copies CMU Sans Serif into `assets/fonts/`. |
| `scripts/make_placeholders.py` | Regenerates the placeholder logos, title background, multi-page PDF, and video. Delete once your real assets are in. |

## Replacing the placeholders

Everything currently in the deck is placeholder content. The checklist lives in
`PROJECT.md` § "Open items"; the short version is the `TODO` comments in `config/deck.yml` and
`config/chapters.yml`, your real `bib/references.bib`, and the files in `extras/media/`.

© 2026 Samuel Buckner. All rights reserved.