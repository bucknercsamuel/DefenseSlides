--[[
filters/deck.lua — the whole structural layer of the defense deck.

Runs after shortcode expansion, so it sees the markers left behind by
shortcodes/defense.lua together with the full document. Responsibilities:

  * load _generated/deck.json (written by scripts/prepare.py)
  * inject theme variables, fonts, math macros, chrome JS, and the JS config
  * build the title slide
  * expand markers: chapter, outline, backup, backup-divider, contributions,
    fig, vid, pdfseq, collage
  * resolve inline {{< cite >}} spans
  * segment the document into slides, wrap each slide's content in
    div.slide-body, and stamp data attributes the chrome JS relies on
    (data-chapter, data-backup, data-nopage, data-page-group)
--]]

local CFG = nil
local EXT_DIR = nil
local ROOT = nil
local page_group_seq = 0
local warned = {}

-- ---------------------------------------------------------------------------
-- Small helpers
-- ---------------------------------------------------------------------------

local function warn(msg)
  if warned[msg] then return end
  warned[msg] = true
  quarto.log.warning("[defense] " .. msg)
end

local function trim(s)
  return (s or ""):gsub("^%s+", ""):gsub("%s+$", "")
end

local function is_falsey(v)
  if v == nil then return false end
  v = tostring(v):lower()
  return v == "false" or v == "no" or v == "0" or v == "none"
end

local function is_truthy(v)
  if v == nil then return false end
  v = tostring(v):lower()
  return v == "true" or v == "yes" or v == "1" or v == ""
end

local function read_file(path)
  local fh = io.open(path, "rb")
  if not fh then return nil end
  local data = fh:read("*a")
  fh:close()
  return data
end

local function file_exists(path)
  local fh = io.open(path, "rb")
  if fh then fh:close() return true end
  return false
end

local function dirname(path)
  return (path or ""):match("^(.*)[/\\][^/\\]*$") or "."
end

--- Extension directory, derived from this script's own location.
local function ext_dir()
  if EXT_DIR then return EXT_DIR end
  local candidates = {}
  if PANDOC_SCRIPT_FILE then
    table.insert(candidates, dirname(dirname(PANDOC_SCRIPT_FILE)))
  end
  if quarto and quarto.utils and quarto.utils.resolve_path then
    local ok, p = pcall(quarto.utils.resolve_path, ".")
    if ok and p then table.insert(candidates, p) end
  end
  table.insert(candidates, "_extensions/defense")
  for _, c in ipairs(candidates) do
    if file_exists(c .. "/_extension.yml") then
      EXT_DIR = c
      return EXT_DIR
    end
  end
  EXT_DIR = candidates[1] or "."
  return EXT_DIR
end

--- Project root (holds config/, _generated/, chapters/).
local function root_dir()
  if ROOT then return ROOT end
  local candidates = {
    os.getenv("QUARTO_PROJECT_DIR"),
    ".",
    dirname(dirname(ext_dir())),
  }
  for _, c in ipairs(candidates) do
    if c and file_exists(c .. "/_generated/deck.json") then
      ROOT = c
      return ROOT
    end
  end
  ROOT = "."
  return ROOT
end

local function load_config()
  if CFG then return CFG end
  local path = root_dir() .. "/_generated/deck.json"
  local text = read_file(path)
  if not text then
    warn("could not read " .. path .. "; run: python scripts/prepare.py")
    CFG = { deck = {}, chapters = {}, chapters_all = {}, refs = {}, outline = {}, nav = {},
            media = { pages = {}, collages = {} }, aliases = {}, macros = "" }
    return CFG
  end
  CFG = quarto.json.decode(text)
  CFG.deck = CFG.deck or {}
  CFG.refs = CFG.refs or {}
  CFG.media = CFG.media or {}
  CFG.media.pages = CFG.media.pages or {}
  CFG.media.collages = CFG.media.collages or {}
  return CFG
end

local function deck_get(path, fallback)
  local node = load_config().deck
  for key in tostring(path):gmatch("[^%.]+") do
    if type(node) ~= "table" then return fallback end
    node = node[key]
    if node == nil then return fallback end
  end
  return node
end

local function esc(s)
  s = tostring(s or "")
  return s:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"):gsub('"', "&quot;")
end

--- True when each build should be collapsed to its finished slide.
-- DEFENSE_FINAL_PAGES_ONLY (true/false) overrides final_pages_only in deck.yml.
local function final_pages_only()
  local env = os.getenv("DEFENSE_FINAL_PAGES_ONLY")
  if env and env ~= "" then return not is_falsey(env) end
  return not is_falsey(deck_get("final_pages_only", false))
end

--- Expand the @2/ and @extras/ media path shorthands.
local function expand_path(raw)
  local p = trim(raw):gsub("\\", "/")
  local head, rest = p:match("^(@[^/]+)/(.*)$")
  if head then
    local base = load_config().aliases and load_config().aliases[head]
    if base then return base .. "/" .. rest end
    warn("unknown media alias '" .. head .. "' in '" .. raw .. "'")
  elseif p:match("^@") then
    local base = load_config().aliases and load_config().aliases[p]
    if base then return base end
  end
  return p
end

-- ---------------------------------------------------------------------------
-- Citations
-- ---------------------------------------------------------------------------

--- Compose the display form of a reference, honoring per-call overrides.
local function cite_core(ref, attrs)
  attrs = attrs or {}
  local venue = ref.venue or ""
  if attrs.venue ~= nil then
    venue = is_falsey(attrs.venue) and "" or esc(attrs.venue)
  end
  local note = ref.note or ""
  if attrs.note ~= nil then
    note = is_falsey(attrs.note) and "" or esc(attrs.note)
  end
  local year = ref.year or ""
  if is_falsey(deck_get("citations.show_venue", true)) then venue = "" end

  local tail = {}
  if venue ~= "" then table.insert(tail, '<em class="cite-venue">' .. venue .. "</em>") end
  if year ~= "" then table.insert(tail, '<span class="cite-year">' .. year .. "</span>") end

  local out = ref.authors_short or "Anonymous"
  if #tail > 0 then out = out .. ", " .. table.concat(tail, " ") end
  if note ~= "" then
    local sep = deck_get("citations.note_separator", " — ")
    out = out .. '<span class="cite-note">' .. esc(sep) .. note .. "</span>"
  end
  return out
end

local function label_html(ref)
  if not ref.label then return "" end
  return '<span class="cite-label">[' .. esc(ref.label) .. "]</span>"
end

local function missing_ref_html(key)
  warn("unknown bib key '" .. tostring(key) .. "'")
  return '<span class="cite cite-missing">[?? ' .. esc(key) .. "]</span>"
end

--- Inline citation: replaces the span emitted by {{< cite >}}.
local function resolve_cite(span)
  if not span.classes:includes("d-cite") then return nil end
  local attrs = span.attributes
  local key = attrs.key
  if not key or key == "" then
    warn("{{< cite >}} called without a key")
    return pandoc.RawInline("html", missing_ref_html("no key"))
  end
  local ref = load_config().refs[key]
  if not ref then return pandoc.RawInline("html", missing_ref_html(key)) end

  local show_label = is_truthy(tostring(deck_get("citations.show_label_inline", true)))
  if attrs.label ~= nil then show_label = not is_falsey(attrs.label) end

  local html = '<span class="cite cite-inline">' .. cite_core(ref, attrs)
  if show_label then html = html .. label_html(ref) end
  return pandoc.RawInline("html", html .. "</span>")
end

-- ---------------------------------------------------------------------------
-- Media
-- ---------------------------------------------------------------------------

local function is_full_width(width)
  if not width then return false end
  local w = tostring(width):gsub("%s+", ""):lower()
  return w == "100%" or w == "100" or w == "1"
end

local function media_style(attrs, extra)
  local width = attrs.width or deck_get("media.default_width", "80%")
  local default_pad = deck_get("media.default_pad", "0.75rem")
  local pad = attrs.pad
  -- Full-bleed (100%) drops the default pad so the figure meets the chrome;
  -- any other default_width keeps a little breathing room.
  local zero = is_full_width(width) and "0" or default_pad
  local pad_top = attrs["pad-top"] or pad or zero
  local pad_bottom = attrs["pad-bottom"] or pad or zero
  local style = "--d-media-width:" .. esc(width)
    .. ";--d-pad-top:" .. esc(pad_top)
    .. ";--d-pad-bottom:" .. esc(pad_bottom)
  return style .. (extra or "")
end

local function media_class_list(attrs)
  local classes = { "d-media" }
  -- Fill the content band (flex height) unless fill=false. Width still sets
  -- --d-media-width inside that band, so default_width: 95% actually works.
  -- Previously fill only armed at 100%, which made every other default look broken.
  local fill
  if attrs.fill ~= nil then
    fill = not is_falsey(attrs.fill)
  else
    fill = true
  end
  if fill then table.insert(classes, "d-media-fill") end
  if attrs.class then table.insert(classes, attrs.class) end
  return classes
end

local function media_class_str(attrs)
  return table.concat(media_class_list(attrs), " ")
end

local function caption_block(attrs)
  if not attrs.caption or attrs.caption == "" then return nil end
  return pandoc.RawBlock("html", '<div class="d-media-caption">' .. attrs.caption .. "</div>")
end

local function media_error(message)
  warn(message)
  return '<div class="d-media"><div class="d-media-missing">' .. esc(message) .. "</div></div>"
end

local function media_error_block(message)
  return pandoc.RawBlock("html", media_error(message))
end

--- Resolve one page of a master PDF to the pre-rendered media path.
local function pdf_page_path(rel, page, fmt)
  local media = load_config().media.pages or {}
  local key = rel .. "|" .. tostring(page) .. "|" .. fmt
  local hit = media[key]
  if hit then return hit.path, (hit.format or fmt) end
  -- Fallbacks: prefer PNG over PDF. pdf.js paints some PowerPoint pages
  -- upside-down even when the file's /Rotate is 0; pdftocairo PNG does not.
  local order = {
    png = { "png" },
    svg = { "svg", "png" },
    pdf = { "png", "svg", "pdf" },
  }
  for _, alt_fmt in ipairs(order[fmt] or { "png", "svg", "pdf" }) do
    local alt = media[rel .. "|" .. tostring(page) .. "|" .. alt_fmt]
    if alt then return alt.path, (alt.format or alt_fmt) end
  end
  return nil, nil
end

--- Figures are real pandoc Images (not raw HTML) so Quarto tracks them as
--- resources; the wrapper carries the placement styling. PDF pages are
--- pre-rasterized to PNG (default) so orientation matches Acrobat.
local function figure_block(attrs)
  local raw = attrs.src
  if not raw or raw == "" then return media_error_block("{{< fig >}} without a src") end
  local rel = expand_path(raw)
  local ext = (rel:match("%.([%a%d]+)$") or ""):lower()
  local src = rel
  local rendered_fmt = nil

  if ext == "pdf" then
    local page = tonumber(attrs.page or attrs.pages or "1") or 1
    local fmt = (attrs.format or deck_get("media.pdf_format", "png")):lower()
    src, rendered_fmt = pdf_page_path(rel, page, fmt)
    if not src then
      return media_error_block("no rendered page " .. page .. " for " .. rel
        .. " (re-run the render)")
    end
  end

  local classes = media_class_list(attrs)
  local style = media_style(attrs)

  -- Optional escape hatch: format=pdf still uses pdf.js. Prefer PNG.
  local src_ext = (src:match("%.([%a%d]+)$") or ""):lower()
  if (rendered_fmt == "pdf" or src_ext == "pdf") and (attrs.format or ""):lower() == "pdf" then
    local alt = esc(attrs.alt or "")
    local html = '<div class="' .. table.concat(classes, " ") .. '" style="' .. style .. '">'
      .. '<div class="d-pdf-frame">'
      .. '<canvas class="d-pdf-canvas" data-pdf-src="' .. esc(src) .. '" '
      .. 'role="img" aria-label="' .. alt .. '"></canvas></div>'
    if attrs.caption and attrs.caption ~= "" then
      html = html .. '<div class="d-media-caption">' .. attrs.caption .. "</div>"
    end
    return pandoc.RawBlock("html", html .. "</div>")
  end

  -- If prepare fell back to a PDF path without an explicit format=pdf request,
  -- do not hand it to pdf.js (orientation bugs). Show a clear error instead.
  if rendered_fmt == "pdf" or src_ext == "pdf" then
    return media_error_block("PDF page render produced a .pdf but png was required for "
      .. rel .. " — delete _generated/media and re-render")
  end

  local image = pandoc.Image({}, src, "", pandoc.Attr("", {}, { alt = attrs.alt or "" }))
  local content = { pandoc.Plain({ image }) }
  local caption = caption_block(attrs)
  if caption then table.insert(content, caption) end

  return pandoc.Div(content, pandoc.Attr("", classes, {
    style = style,
  }))
end

local function video_block(attrs)
  local raw = attrs.src
  if not raw or raw == "" then return media_error_block("{{< vid >}} without a src") end
  local src = expand_path(raw)

  -- play=click | auto | manual (default). data-autoplay=true is an alias for auto.
  local play = (attrs.play or ""):lower()
  if play == "" and not is_falsey(attrs["data-autoplay"]) and attrs["data-autoplay"] ~= nil then
    play = "auto"
  end
  if play == "" then play = "manual" end
  if play == "fragment" then play = "click" end

  local flags = ""
  -- Native HTML autoplay is unreliable under reveal; prefer play=auto + JS.
  if not is_falsey(attrs.autoplay) and attrs.autoplay ~= nil then flags = flags .. " autoplay" end
  if not is_falsey(attrs.loop) and attrs.loop ~= nil then flags = flags .. " loop" end

  -- Historical default: muted. Browsers also require muted for gesture-free play.
  local muted = true
  if attrs.muted ~= nil then muted = not is_falsey(attrs.muted) end
  if muted then flags = flags .. " muted" end

  local controls
  if attrs.controls ~= nil then
    controls = not is_falsey(attrs.controls)
  else
    controls = (play == "manual")
  end
  if controls then flags = flags .. " controls" end

  if play == "auto" then
    flags = flags .. ' data-play-on="auto" data-autoplay'
  elseif play == "click" then
    flags = flags .. ' data-play-on="click"'
  end

  flags = flags .. ' playsinline preload="auto"'
  if attrs.poster then flags = flags .. ' poster="' .. esc(attrs.poster) .. '"' end

  local html = '<div class="' .. media_class_str(attrs) .. '" style="' .. media_style(attrs) .. '">'
    .. "<video" .. flags .. '><source src="' .. esc(src) .. '"></video>'
  if attrs.caption and attrs.caption ~= "" then
    html = html .. '<div class="d-media-caption">' .. attrs.caption .. "</div>"
  end
  return pandoc.RawBlock("html", html .. "</div>")
end

--- Split a comma- or pipe-separated list; pipes preferred when items may contain commas.
local function split_list(raw)
  if not raw or raw == "" then return {} end
  local sep = raw:find("|", 1, true) and "|" or ","
  local out = {}
  local pattern = sep == "|" and "([^|]+)" or "([^,]+)"
  for item in raw:gmatch(pattern) do
    local t = trim(item)
    if t ~= "" then table.insert(out, t) end
  end
  return out
end

local function vidgrid_html(attrs)
  local srcs = split_list(attrs.srcs or attrs.src or "")
  if #srcs == 0 then return media_error("{{< vidgrid >}} needs srcs=\"a.mp4,b.mp4,...\"") end
  local titles = split_list(attrs.titles or "")
  local cols = tonumber(attrs.cols or "2") or 2
  local gap = attrs.gap or "14px"

  local play = (attrs.play or ""):lower()
  if play == "" then play = "manual" end
  if play == "fragment" then play = "click" end

  local loop = not is_falsey(attrs.loop) and attrs.loop ~= nil
  local muted = true
  if attrs.muted ~= nil then muted = not is_falsey(attrs.muted) end
  local controls = false
  if attrs.controls ~= nil then
    controls = not is_falsey(attrs.controls)
  elseif play == "manual" then
    controls = true
  end

  -- Default width for a grid is the full content band; do not use d-media-fill
  -- absolute layout (it is for a single media child).
  if attrs.width == nil then attrs.width = "100%" end
  attrs.fill = "false"

  local parts = {
    '<div class="' .. media_class_str(attrs) .. ' d-vidgrid" style="' .. media_style(attrs)
      .. ';--d-vidgrid-cols:' .. esc(tostring(cols))
      .. ';--d-vidgrid-gap:' .. esc(gap) .. '">',
  }
  for i, item in ipairs(srcs) do
    local src = expand_path(item)
    local title = titles[i] or ""
    local flags = ' playsinline preload="auto"'
    if loop then flags = flags .. " loop" end
    if muted then flags = flags .. " muted" end
    if controls then flags = flags .. " controls" end
    if play == "auto" then
      flags = flags .. ' data-play-on="auto" data-autoplay'
    elseif play == "click" then
      flags = flags .. ' data-play-on="click"'
    end
    table.insert(parts, '<div class="d-vidgrid-cell">')
    if title ~= "" then
      table.insert(parts, '<div class="d-vidgrid-title">' .. esc(title) .. "</div>")
    end
    table.insert(parts, '<div class="d-vidgrid-frame"><video' .. flags
      .. '><source src="' .. esc(src) .. '"></video></div></div>')
  end
  table.insert(parts, "</div>")
  return table.concat(parts, "")
end

local function collage_html(attrs)
  local raw = attrs.src
  if not raw or raw == "" then return media_error("{{< collage >}} without a src") end
  local files = {}
  if raw:find(",") then
    for item in raw:gmatch("[^,]+") do table.insert(files, expand_path(item)) end
  else
    local rel = expand_path(raw)
    local listed = load_config().media.collages[rel]
    if listed then
      for _, f in ipairs(listed) do table.insert(files, f) end
    else
      table.insert(files, rel)
    end
  end
  if #files == 0 then return media_error("no images found for collage " .. raw) end

  local cols = attrs.cols or math.max(2, math.ceil(math.sqrt(#files)))
  local style = "--d-collage-cols:" .. esc(cols) .. ";--d-collage-gap:" .. esc(attrs.gap or "12px")
  local parts = { '<div class="d-collage" style="' .. style .. '">' }
  for _, f in ipairs(files) do
    table.insert(parts, '<img src="' .. esc(f) .. '" alt="">')
  end
  table.insert(parts, "</div>")
  return table.concat(parts, "")
end

-- ---------------------------------------------------------------------------
-- Outline
-- ---------------------------------------------------------------------------

local function outline_html(focus, sequential)
  -- Two-column layout: chapter list on the left, chapter icons on the right.
  -- Sequential (intro): icons stagger in with the same fragment indices as the
  -- chapter blocks. Focused (chapter opener): a single hero icon for that chapter.
  local cfg = load_config()
  local mode = (focus and focus ~= "") and "hero" or "stagger"
  local parts = { '<div class="d-outline-layout is-' .. mode .. '">' }
  table.insert(parts, '<div class="d-outline">')

  -- Chapter icons only (skip not_covered); index among those drives stagger order.
  local icon_blocks = {}
  for _, block in ipairs(cfg.outline or {}) do
    if block.kind == "chapter" then
      table.insert(icon_blocks, block)
    end
  end

  for i, block in ipairs(cfg.outline or {}) do
    local classes = { "d-outline-block" }
    if block.kind == "not_covered" then table.insert(classes, "is-not-covered") end
    if focus and focus ~= "" then
      if tostring(block.number) == tostring(focus) then
        table.insert(classes, "active")
      else
        table.insert(classes, "dim")
      end
    end
    -- First block visible on arrival; the rest share data-fragment-index with
    -- their icons so text and image uncover together.
    if sequential and i > 1 then
      table.insert(classes, "fragment")
      table.insert(parts, '<div class="' .. table.concat(classes, " ")
        .. '" data-fragment-index="' .. tostring(i - 1) .. '">')
    else
      table.insert(parts, '<div class="' .. table.concat(classes, " ") .. '">')
    end

    table.insert(parts, '<div class="d-outline-heading">' .. esc(block.heading) .. "</div>")
    if block.papers and #block.papers > 0 then
      table.insert(parts, '<ul class="d-outline-papers">')
      for _, key in ipairs(block.papers) do
        local ref = cfg.refs[key]
        if ref then
          table.insert(parts, "<li>" .. label_html(ref)
            .. '<span class="cite">' .. cite_core(ref, {}) .. "</span></li>")
        else
          table.insert(parts, "<li>" .. missing_ref_html(key) .. "</li>")
        end
      end
      table.insert(parts, "</ul>")
    end
    table.insert(parts, "</div>")
  end
  table.insert(parts, "</div>") -- .d-outline

  table.insert(parts, '<div class="d-outline-icons is-' .. mode .. '">')
  if mode == "hero" then
    local hero = nil
    for _, block in ipairs(icon_blocks) do
      if tostring(block.number) == tostring(focus) then hero = block; break end
    end
    if hero and hero.icon and hero.icon ~= "" then
      -- Square icons: plain <img>, no crop/zoom layer.
      table.insert(parts, '<div class="d-outline-icon-hero" aria-hidden="true">'
        .. '<img src="' .. esc(hero.icon) .. '" alt=""></div>')
    end
  else
    -- Pack wraps the absolutely-positioned brick stagger so defense.js can
    -- scale the whole group to fit the column when the configured size is large.
    table.insert(parts, '<div class="d-outline-icons-pack">')
    for i, block in ipairs(icon_blocks) do
      if block.icon and block.icon ~= "" then
        local classes = { "d-outline-icon" }
        local attrs = ' data-chapter="' .. esc(tostring(block.number)) .. '"'
        if sequential and i > 1 then
          table.insert(classes, "fragment")
          attrs = attrs .. ' data-fragment-index="' .. tostring(i - 1) .. '"'
        end
        table.insert(parts, '<div class="' .. table.concat(classes, " ") .. '"'
          .. attrs .. ' aria-hidden="true">'
          .. '<img src="' .. esc(block.icon) .. '" alt=""></div>')
      end
    end
    table.insert(parts, "</div>")
  end
  table.insert(parts, "</div></div>") -- icons + layout
  return table.concat(parts, "")
end

-- ---------------------------------------------------------------------------
-- "Next chapter" slide
-- ---------------------------------------------------------------------------

local function next_chapter_html(attrs)
  local cfg = deck_get("next_chapter", {}) or {}
  local eyebrow = attrs.eyebrow or cfg.eyebrow or "Next Chapter"
  local company = attrs.company or cfg.company or ""
  local role = attrs.role or cfg.role or ""
  local note = attrs.note or cfg.note or ""
  local logo = attrs.logo or cfg.logo
  local height = attrs.logo_height or cfg.logo_height or 5.5

  local parts = { '<div class="d-next">' }
  table.insert(parts, '<div class="d-next-eyebrow">' .. esc(eyebrow) .. "</div>")
  table.insert(parts, '<div class="d-next-company">' .. company .. "</div>")
  if role ~= "" then
    table.insert(parts, '<div class="d-next-role">' .. role .. "</div>")
  end
  if logo and logo ~= "" then
    table.insert(parts, '<div class="d-next-logo"><img src="' .. esc(logo)
      .. '" alt="" style="height:' .. esc(height) .. 'rem"></div>')
  end
  if note ~= "" then
    table.insert(parts, '<div class="d-next-note">' .. note .. "</div>")
  end
  table.insert(parts, "</div>")
  return table.concat(parts, "")
end

-- ---------------------------------------------------------------------------
-- Title slide
-- ---------------------------------------------------------------------------

local function title_slide_blocks()
  local talk = deck_get("talk", {}) or {}
  local parts = { '<div class="d-title-wrap"><div>' }
  table.insert(parts, '<h1 class="d-title-main">' .. (talk.title or "Untitled") .. "</h1>")
  if talk.subtitle and talk.subtitle ~= "" then
    table.insert(parts, '<div class="d-title-kicker">' .. talk.subtitle .. "</div>")
  end
  table.insert(parts, "</div>")

  table.insert(parts, '<div class="d-title-card">')
  table.insert(parts, '<div class="d-candidate">' .. (deck_get("candidate.name", "") or "") .. "</div>")
  local affil = deck_get("affiliation", "")
  if affil and affil ~= "" then
    table.insert(parts, '<div class="d-affiliation">' .. affil .. "</div>")
  end
  if talk.date and talk.date ~= "" then
    table.insert(parts, '<div class="d-date">' .. talk.date .. "</div>")
  end
  local committee = deck_get("committee", {}) or {}
  if #committee > 0 then
    table.insert(parts, '<div class="d-committee-label">'
      .. esc(deck_get("strings.committee_label", "Doctoral Committee")) .. "</div>")
    table.insert(parts, '<div class="d-committee">')
    for _, member in ipairs(committee) do
      local name = type(member) == "table" and member.name or tostring(member)
      local role = type(member) == "table" and member.role or nil
      local entry = "<span>" .. (name or "")
      if role and role ~= "" then
        entry = entry .. ' <span class="d-committee-role">(' .. role .. ")</span>"
      end
      table.insert(parts, entry .. "</span>")
    end
    table.insert(parts, "</div>")
  end
  table.insert(parts, "</div>")

  local logos = deck_get("title_logos", {}) or {}
  table.insert(parts, '<div class="d-title-logos">')
  for _, logo in ipairs(logos) do
    local src = type(logo) == "table" and logo.src or tostring(logo)
    local height = type(logo) == "table" and logo.height or nil
    local style = height and (' style="height:' .. esc(height) .. 'rem"') or ""
    table.insert(parts, '<img src="' .. esc(src) .. '" alt=""' .. style .. ">")
  end
  table.insert(parts, "</div></div>")

  local attr = pandoc.Attr("title-slide", { "d-title-slide" }, {
    ["data-title-slide"] = "1",
    ["data-slide-kind"] = "title",
    ["data-nopage"] = "1",
  })
  local bg = deck_get("title_background", "")
  if bg and bg ~= "" then
    attr.attributes["data-background-image"] = bg
    attr.attributes["data-background-size"] = deck_get("title_background_size", "cover")
    attr.attributes["data-background-position"] = "center"
  end

  return {
    pandoc.Header(2, {}, attr),
    pandoc.RawBlock("html", table.concat(parts, "")),
  }
end

-- ---------------------------------------------------------------------------
-- Divider slides
-- ---------------------------------------------------------------------------

local function divider_html(eyebrow, title)
  local parts = { '<div class="d-divider">' }
  if eyebrow and eyebrow ~= "" then
    table.insert(parts, '<div class="d-divider-eyebrow">' .. esc(eyebrow) .. "</div>")
  end
  table.insert(parts, '<div class="d-divider-title">' .. esc(title or "") .. "</div>")
  table.insert(parts, '<div class="d-divider-rule"></div></div>')
  return table.concat(parts, "")
end

--- Full-bleed interstitial matching the title slide: large centered word(s) on
--- title_background, chrome hidden via .d-title-slide.
local function billboard_slide(title)
  local attr = pandoc.Attr("", { "d-title-slide", "d-billboard" }, {
    ["data-slide-kind"] = "billboard",
    ["data-title-slide"] = "1",
  })
  local bg = deck_get("title_background", "")
  if bg and bg ~= "" then
    attr.attributes["data-background-image"] = bg
    attr.attributes["data-background-size"] = deck_get("title_background_size", "cover")
    attr.attributes["data-background-position"] = "center"
  end
  local html = '<div class="d-billboard-wrap"><div class="d-billboard-title">'
    .. esc(title or "") .. "</div></div>"
  return pandoc.Header(2, {}, attr), { pandoc.RawBlock("html", html) }
end

local function find_chapter(n)
  for _, ch in ipairs(load_config().chapters_all or {}) do
    if tostring(ch.number) == tostring(n) then return ch end
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Contributions slides
-- ---------------------------------------------------------------------------

--- Returns a list of {header, body} pairs; the caller emits them so that they go
--- through the same slide-body wrapping and attribute stamping as every other slide.
local function contributions_slides(n)
  local cfg = load_config()
  local chapter = find_chapter(n)
  local slides = {}
  if not chapter then
    warn("{{< contributions " .. tostring(n) .. " >}} refers to an unknown chapter")
    return slides
  end

  local papers = {}
  if tostring(n):lower() == "nc" then
    for _, p in ipairs((cfg.not_covered or {}).papers or {}) do table.insert(papers, p) end
  else
    for _, p in ipairs(chapter.papers or {}) do table.insert(papers, p) end
  end

  for _, paper in ipairs(papers) do
    local key = type(paper) == "table" and paper.key or tostring(paper)
    local ref = cfg.refs[key]
    if not ref then
      table.insert(slides, {
        header = pandoc.Header(2, { pandoc.Str("Missing reference") }, pandoc.Attr()),
        body = { pandoc.RawBlock("html", missing_ref_html(key)) },
      })
    else
      local parts = { '<div class="d-contrib-head">' }
      if ref.label then
        table.insert(parts, '<span class="d-contrib-label">' .. esc(ref.label) .. "</span>")
      end
      table.insert(parts, '<div class="d-contrib-title">' .. (ref.title or "") .. "</div>")
      table.insert(parts, '<div class="d-contrib-authors">' .. (ref.authors_full or "") .. "</div>")

      local meta = {}
      if ref.venue and ref.venue ~= "" then table.insert(meta, ref.venue) end
      if ref.venue_long and ref.venue_long ~= "" then table.insert(meta, ref.venue_long) end
      if ref.year and ref.year ~= "" then table.insert(meta, ref.year) end
      if ref.pages and ref.pages ~= "" then table.insert(meta, "pp. " .. ref.pages) end
      if ref.note and ref.note ~= "" then table.insert(meta, ref.note) end
      if #meta > 0 then
        table.insert(parts, '<div class="d-contrib-meta">' .. table.concat(meta, " · ") .. "</div>")
      end
      if ref.role and ref.role ~= "" then
        table.insert(parts, '<div class="d-contrib-role">' .. ref.role .. "</div>")
      end
      table.insert(parts, "</div>")

      if ref.contributions and #ref.contributions > 0 then
        table.insert(parts, '<ul class="d-contrib-list">')
        for _, item in ipairs(ref.contributions) do
          table.insert(parts, "<li>" .. item .. "</li>")
        end
        table.insert(parts, "</ul>")
      else
        table.insert(parts, '<div class="muted small">No contributions listed yet '
          .. "(add them under this key in config/contributions.yml).</div>")
      end

      table.insert(slides, {
        header = pandoc.Header(2,
          { pandoc.Str(deck_get("strings.contributions_title", "Contributions")) },
          pandoc.Attr("", { "d-contrib" }, { ["data-slide-kind"] = "contributions" })),
        body = { pandoc.RawBlock("html", table.concat(parts, "")) },
      })
    end
  end
  return slides
end

-- ---------------------------------------------------------------------------
-- Slide assembly
-- ---------------------------------------------------------------------------

local function is_marker(block)
  return block.t == "Div" and block.classes and block.classes:includes("d-marker")
end

--- The documentation comments at the top of each content file would otherwise
--- become the body of a phantom, titleless slide.
local function is_comment_block(block)
  return block.t == "RawBlock"
    and (block.format == "html" or block.format == "html4" or block.format == "html5")
    and block.text:match("^%s*<!%-%-") ~= nil
end

local STRUCTURAL = {
  chapter = true, backup = true, ["backup-divider"] = true, contributions = true,
  closing = true, billboard = true,
}

--- Turn one content marker into its rendered block. Returns nil for markers that
--- have to be handled at slide level (pdfseq) or are not content markers.
local function expand_marker_div(div)
  if not is_marker(div) then return nil end
  local attrs = div.attributes
  local kind = attrs.kind
  if kind == "fig" then
    return figure_block(attrs)
  elseif kind == "vid" then
    return video_block(attrs)
  elseif kind == "vidgrid" then
    return pandoc.RawBlock("html", vidgrid_html(attrs))
  elseif kind == "collage" then
    return pandoc.RawBlock("html", collage_html(attrs))
  elseif kind == "next-chapter" then
    return pandoc.RawBlock("html", next_chapter_html(attrs))
  elseif kind == "outline" then
    local focus = attrs.focus
    if focus and is_falsey(focus) then focus = nil end
    local sequential = (attrs.reveal or ""):lower() == "sequential"
      and not final_pages_only()
    return pandoc.RawBlock("html", outline_html(focus, sequential))
  elseif kind == "pdfseq" then
    return nil
  end
  warn("unhandled marker '" .. tostring(kind) .. "'")
  return nil
end

--- Replace content markers anywhere in a slide body, including markers nested
--- inside column layouts and other divs.
local function expand_content_markers(body)
  local out = {}
  for _, block in ipairs(body) do
    if is_marker(block) then
      table.insert(out, expand_marker_div(block) or block)
    else
      table.insert(out, block:walk({ Div = expand_marker_div }))
    end
  end
  return out
end

local function find_pdfseq(body)
  for i, block in ipairs(body) do
    if is_marker(block) and block.attributes.kind == "pdfseq" then return i, block.attributes end
  end
  return nil, nil
end

--- "1", "2-5", "1,3,7-9" -> list of page numbers.
local function parse_pages(spec)
  local pages = {}
  local seen = {}
  for chunk in tostring(spec or ""):gsub("%s", ""):gmatch("[^,]+") do
    local lo, hi = chunk:match("^(%d+)%-(%d+)$")
    if lo then
      for p = tonumber(lo), tonumber(hi) do
        if not seen[p] then seen[p] = true; table.insert(pages, p) end
      end
    else
      local p = tonumber(chunk)
      if p and not seen[p] then seen[p] = true; table.insert(pages, p) end
    end
  end
  return pages
end

local function pdfseq_pages(attrs)
  local rel = expand_path(attrs.src or "")
  local spec = attrs.pages
  if not spec or spec == "" or tostring(spec):lower() == "all" then
    local counts = (load_config().media.page_counts or {})
    local n = counts[rel]
    if not n or n == 0 then
      warn("unknown page count for " .. rel .. "; specify pages=\"1-N\"")
      return {}, rel
    end
    local pages = {}
    for p = 1, n do table.insert(pages, p) end
    return pages, rel
  end
  return parse_pages(spec), rel
end

local Deck = {}

function Deck.new()
  return setmetatable({
    out = {},
    state = { chapter = nil, backup = false, dropping = false },
    slide = nil,
  }, { __index = Deck })
end

function Deck:stamp(header, extra)
  local a = header.attr.attributes
  if self.state.chapter then a["data-chapter"] = tostring(self.state.chapter) end
  if self.state.backup then
    a["data-backup"] = "1"
    a["data-nopage"] = "1"
  end
  for k, v in pairs(extra or {}) do a[k] = v end
  return header
end

function Deck:emit_slide(header, body)
  header = self:stamp(header)
  table.insert(self.out, header)
  if #body > 0 then
    table.insert(self.out, pandoc.Div(body, pandoc.Attr("", { "slide-body" })))
  end
end

function Deck:flush()
  local slide = self.slide
  self.slide = nil
  if not slide then return end
  if self.state.dropping then return end

  local header = slide.header
  if not header then
    if #slide.body == 0 then return end
    header = pandoc.Header(2, {}, pandoc.Attr("", { "d-untitled" }))
  end

  local body = expand_content_markers(slide.body)
  local idx, attrs = find_pdfseq(body)

  if not idx then
    self:emit_slide(header, body)
    return
  end

  -- A sequential PDF walk-through: repeat the whole slide once per page and give
  -- every copy the same page-group so the footer counter holds still.
  local pages, rel = pdfseq_pages(attrs)
  if #pages == 0 then
    body[idx] = media_error_block("no pages resolved for " .. rel)
    self:emit_slide(header, body)
    return
  end

  -- Backup sequences are separate slides rather than builds, so they stay whole,
  -- as does any sequence marked keep=all.
  if final_pages_only() and not self.state.backup
      and (attrs.keep or ""):lower() ~= "all" then
    pages = { pages[#pages] }
  end

  page_group_seq = page_group_seq + 1
  local group = "pg" .. page_group_seq
  local fmt = (attrs.format or deck_get("media.pdf_format", "png")):lower()

  for i, page in ipairs(pages) do
    local page_attrs = {}
    for k, v in pairs(attrs) do page_attrs[k] = v end
    page_attrs.page = tostring(page)
    page_attrs.pages = nil
    page_attrs.format = fmt

    local copy = {}
    for j, block in ipairs(body) do
      if j == idx then
        table.insert(copy, figure_block(page_attrs))
      else
        table.insert(copy, block:clone())
      end
    end

    local h = header:clone()
    h.attr.attributes["data-page-group"] = group
    h.attr.attributes["data-transition"] = "none"
    if i > 1 then h.attr.identifier = "" end
    self:emit_slide(h, copy)
  end
end

function Deck:structural(attrs)
  local kind = attrs.kind

  if kind == "chapter" then
    local n = attrs.n
    local chapter = find_chapter(n)
    if not chapter then
      warn("{{< chapter " .. tostring(n) .. " >}} is not defined in config/chapters.yml")
      self.state.dropping = true
      return
    end
    if chapter.enabled == false then
      self.state.dropping = true
      self.state.chapter = nil
      return
    end
    self.state.dropping = false
    self.state.backup = false
    self.state.chapter = n

    local divider = attrs.divider
    local want = chapter.divider
    if divider ~= nil then want = not is_falsey(divider) end
    if want == nil then want = true end
    if want then
      local header = pandoc.Header(2,
        { pandoc.Str(deck_get("strings.outline_title", "Outline")) },
        pandoc.Attr("", { "d-outline-slide" }, { ["data-slide-kind"] = "outline" }))
      self:emit_slide(header, { pandoc.RawBlock("html", outline_html(n, false)) })
    end
    return
  end

  if kind == "closing" then
    self.state.chapter = nil
    self.state.dropping = false
    return
  end

  if kind == "billboard" then
    if self.state.dropping then return end
    local title = attrs.title or attrs.n or ""
    if title == "" then
      warn("{{< billboard >}} needs a title, e.g. {{< billboard title=\"Conclusions\" >}}")
      return
    end
    -- Optional nav binding / clear, so we do not need a separate {{< chapter >}}
    -- or {{< closing >}} beside the billboard (consecutive markers get lost).
    if attrs.clear ~= nil and not is_falsey(attrs.clear) then
      self.state.chapter = nil
    end
    if attrs.chapter and attrs.chapter ~= "" then
      local chapter = find_chapter(attrs.chapter)
      if not chapter then
        warn("{{< billboard chapter=\"" .. tostring(attrs.chapter)
          .. "\" >}} is not defined in config/chapters.yml")
      elseif chapter.enabled == false then
        self.state.dropping = true
        self.state.chapter = nil
        return
      else
        self.state.dropping = false
        self.state.backup = false
        self.state.chapter = attrs.chapter
      end
    end
    local header, body = billboard_slide(title)
    self:emit_slide(header, body)
    return
  end

  if kind == "backup" then
    self.state.backup = true
    self.state.dropping = false
    self.state.chapter = nil
    local title = attrs.title or deck_get("strings.backup_title", "Backup slides")
    local header = pandoc.Header(2, {},
      pandoc.Attr("", { "d-divider" }, { ["data-slide-kind"] = "divider" }))
    self:emit_slide(header, { pandoc.RawBlock("html", divider_html(nil, title)) })
    return
  end

  if kind == "backup-divider" then
    local n = attrs.n
    local chapter = find_chapter(n)
    self.state.backup = true
    if not chapter or chapter.enabled == false then
      self.state.dropping = true
      self.state.chapter = nil
      return
    end
    self.state.dropping = false
    self.state.chapter = n
    local eyebrow = deck_get("strings.backup", "Backup") .. " · "
      .. deck_get("strings.chapter_word", "Chapter") .. " " .. tostring(n)
    local header = pandoc.Header(2, {},
      pandoc.Attr("", { "d-divider" }, { ["data-slide-kind"] = "divider" }))
    self:emit_slide(header, {
      pandoc.RawBlock("html", divider_html(eyebrow, chapter.title or "")),
    })
    return
  end

  if kind == "contributions" then
    if self.state.dropping then return end
    for _, slide in ipairs(contributions_slides(attrs.n or self.state.chapter)) do
      self:emit_slide(slide.header, slide.body)
    end
    return
  end

  warn("unhandled structural marker '" .. tostring(kind) .. "'")
end

function Deck:add_body(block)
  if not self.slide then self.slide = { header = nil, body = {} } end
  table.insert(self.slide.body, block)
end

function Deck:run(blocks)
  for _, block in ipairs(blocks) do
    if is_comment_block(block) then
      -- dropped
    elseif is_marker(block) and STRUCTURAL[block.attributes.kind] then
      self:flush()
      self:structural(block.attributes)
    elseif block.t == "Header" and block.level <= 2 then
      self:flush()
      local header = block
      if header.level == 1 then header.level = 2 end
      self.slide = { header = header, body = {} }
    else
      self:add_body(block)
    end
  end
  self:flush()
  return self.out
end

-- ---------------------------------------------------------------------------
-- Head injection
-- ---------------------------------------------------------------------------

local function theme_vars_css()
  local theme = deck_get("theme", {}) or {}
  local map = {
    accent = "--d-accent",
    accent_light = "--d-accent-light",
    accent_pale = "--d-accent-pale",
    ink = "--d-ink",
    muted = "--d-muted",
    rule = "--d-rule",
    background = "--d-bg",
  }
  local parts = {}
  for key, var in pairs(map) do
    if theme[key] then table.insert(parts, var .. ":" .. theme[key] .. ";") end
  end
  local layout = deck_get("layout", {}) or {}
  for key, value in pairs(layout) do
    table.insert(parts, "--d-" .. tostring(key):gsub("_", "-") .. ":" .. tostring(value) .. ";")
  end
  if #parts == 0 then return "" end
  return ":root{" .. table.concat(parts, "") .. "}"
end

local function js_config()
  local cfg = load_config()
  return quarto.json.encode({
    deck = {
      talk = deck_get("talk", {}),
      banner_logos = deck_get("banner_logos", {}),
      banner_logo = deck_get("banner_logo", {}),
    },
    nav = cfg.nav or {},
    strings = deck_get("strings", {}) or {},
  })
end

local function inject_head()
  local vars = theme_vars_css()
  if vars ~= "" then
    quarto.doc.include_text("in-header", "<style>" .. vars .. "</style>")
  end

  local fonts = read_file(root_dir() .. "/_generated/fonts.css")
  if fonts and fonts ~= "" then
    quarto.doc.include_text("in-header", "<style>" .. fonts .. "</style>")
  end

  quarto.doc.include_text("in-header",
    "<script>window.DEFENSE_DECK = " .. js_config() .. ";</script>")

  -- Math macros must be typeset before any equation that uses them, so they go
  -- at the very top of the body.
  local macros = load_config().macros
  if macros and macros ~= "" then
    quarto.doc.include_text("before-body",
      '<div class="d-math-macros" style="display:none">\\(' .. macros .. "\\)</div>")
  end

  local js = read_file(ext_dir() .. "/resources/defense.js")
  if js then
    local pdfjs = read_file(ext_dir() .. "/resources/pdfjs/pdf.min.js")
    if pdfjs and pdfjs ~= "" then
      -- Worker file is copied to _generated/pdfjs/ by prepare.py.
      quarto.doc.include_text("after-body", "<script>" .. pdfjs .. "</script>")
    else
      warn("could not read resources/pdfjs/pdf.min.js; PDF pages will not paint")
    end
    quarto.doc.include_text("after-body", "<script>" .. js .. "</script>")
  else
    warn("could not read resources/defense.js; the deck will render without chrome")
  end
end

-- ---------------------------------------------------------------------------
-- Entry point
-- ---------------------------------------------------------------------------

function Pandoc(doc)
  load_config()
  inject_head()

  doc = doc:walk({ Span = resolve_cite })

  local blocks = Deck.new():run(doc.blocks)

  local title = title_slide_blocks()
  for i = #title, 1, -1 do
    table.insert(blocks, 1, title[i])
  end

  doc.blocks = pandoc.Blocks(blocks)
  if not doc.meta.pagetitle then
    local talk = deck_get("talk", {}) or {}
    doc.meta.pagetitle = pandoc.MetaString(
      pandoc.utils.stringify(talk.footer or talk.title or "Defense"))
  end
  return doc
end
