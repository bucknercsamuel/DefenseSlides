--[[
Shortcode front-end for the defense deck.

Every handler here is intentionally dumb: it validates nothing and looks nothing
up. It just records the call as a marker element that filters/deck.lua expands
later, once it has the whole document (and therefore knows the enclosing slide
title, the chapter in progress, and the generated config).
--]]

local function str(x)
  if x == nil then return nil end
  local s = pandoc.utils.stringify(x)
  if s == "" then return nil end
  return s
end

--- Collect kwargs plus the first positional argument into a plain string map.
local function collect(args, kwargs, keys)
  local attrs = {}
  for k, v in pairs(kwargs) do
    local s = str(v)
    if s ~= nil then attrs[k] = s end
  end
  for i, key in ipairs(keys) do
    if attrs[key] == nil and args[i] ~= nil then
      local s = str(args[i])
      if s ~= nil then attrs[key] = s end
    end
  end
  return attrs
end

--- A block-level marker. deck.lua replaces it with real content.
local function marker(kind, attrs)
  attrs.kind = kind
  return pandoc.Div({}, pandoc.Attr("", { "d-marker" }, attrs))
end

return {
  -- Inline citation: {{< cite key venue="ICRA" note="submitted" >}}
  ["cite"] = function(args, kwargs)
    local attrs = collect(args, kwargs, { "key" })
    return pandoc.Span({}, pandoc.Attr("", { "d-cite" }, attrs))
  end,

  -- Centered figure; `src` may be an image or a page of a master PDF.
  -- {{< fig @2/results.pdf page=3 width=80% pad-top=1rem >}}
  ["fig"] = function(args, kwargs)
    return marker("fig", collect(args, kwargs, { "src" }))
  end,

  -- Centered video, same placement arguments as fig.
  -- play=click → right-arrow plays videos in document order on this slide
  -- play=auto  → start when the slide is shown
  -- {{< vid @3/rollout.mp4 width=70% play=auto loop=true >}}
  ["vid"] = function(args, kwargs)
    return marker("vid", collect(args, kwargs, { "src" }))
  end,

  -- 2×N (or MxN) video grid with optional per-cell titles.
  -- {{< vidgrid cols=2 srcs="@5/a.mp4,@5/b.mp4,@5/c.mp4,@5/d.mp4"
  --             titles="A|B|C|D" play=click loop=true >}}
  ["vidgrid"] = function(args, kwargs)
    return marker("vidgrid", collect(args, kwargs, { "srcs" }))
  end,

  -- One slide per PDF page, sharing a single footer page number.
  -- {{< pdfseq @2/pipeline.pdf pages="1-5" width=85% >}}
  ["pdfseq"] = function(args, kwargs)
    return marker("pdfseq", collect(args, kwargs, { "src", "pages" }))
  end,

  -- Photo grid from a folder or a comma-separated list.
  -- {{< collage @extras/collage cols=5 >}}
  ["collage"] = function(args, kwargs)
    return marker("collage", collect(args, kwargs, { "src" }))
  end,

  -- Where you are headed next, from config/deck.yml -> next_chapter.
  ["next-chapter"] = function(args, kwargs)
    return marker("next-chapter", collect(args, kwargs, { "company" }))
  end,

  -- Chapter transition slide + binds the slides that follow to this chapter.
  -- {{< chapter 3 >}}
  ["chapter"] = function(args, kwargs)
    return marker("chapter", collect(args, kwargs, { "n" }))
  end,

  -- The outline itself, as slide content. {{< outline reveal=sequential >}}
  ["outline"] = function(args, kwargs)
    return marker("outline", collect(args, kwargs, { "focus" }))
  end,

  -- Ends the chapter run: the slides that follow belong to no chapter, so no nav
  -- bar segment is highlighted. Use it before the next-chapter/acknowledgements
  -- slides.
  ["closing"] = function(args, kwargs)
    return marker("closing", collect(args, kwargs, {}))
  end,

  -- Full-bleed interstitial: large centered title on the title-slide background
  -- (chrome hidden). Optional chapter=N binds the nav segment; clear=true
  -- clears the chapter highlight. Avoid stacking other structural shortcodes
  -- immediately before/after — consecutive empty marker Divs get folded into
  -- the previous slide by Pandoc.
  -- {{< billboard title="Conclusions" chapter="6" >}}
  -- {{< billboard title="Questions" clear="true" >}}
  ["billboard"] = function(args, kwargs)
    return marker("billboard", collect(args, kwargs, { "title" }))
  end,

  -- Everything after this is backup: excluded from the page count.
  ["backup"] = function(args, kwargs)
    return marker("backup", collect(args, kwargs, {}))
  end,

  -- Divider slide inside the backup section. {{< backup-divider 3 >}}
  ["backup-divider"] = function(args, kwargs)
    return marker("backup-divider", collect(args, kwargs, { "n" }))
  end,

  -- One contributions slide per paper in a chapter. {{< contributions 3 >}}
  ["contributions"] = function(args, kwargs)
    return marker("contributions", collect(args, kwargs, { "n" }))
  end,
}
