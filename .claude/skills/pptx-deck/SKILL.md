---
name: pptx-deck
description: Build a PowerPoint (.pptx) slide deck from a short YAML spec, with architecture diagrams, code/JSON output, tables, decision cards and speaker notes, then preview it as PNGs and fix overflow. Use when asked to make slides, a deck, a PowerPoint or a presentation for a demo, review or talk.
---

# pptx-deck

Scripts are in `~/.claude/skills/pptx-deck/scripts/`: `deckkit.py` (drawing library), `build.py` (YAML spec to
.pptx), `preview.py` (PNG per slide, overflow and collision report, contact sheet), `render_card.py`
(screenshot-like PNG of code, a terminal or markdown), `setup.sh` (venv). `examples/example.yaml` uses every type.

## Workflow

1. **Gather content**: the audience, length, and the sources (docs, design docs, diagrams, command output). Reuse what
   exists; don't invent numbers.
2. **Write a spec** next to the output, e.g. `demo/deck.yaml`. Save command output (JSON etc.) as files beside it
   and use `include_file`.
3. **Build and preview**:
   ```bash
   PY=$(~/.claude/skills/pptx-deck/scripts/setup.sh)     # creates ~/.cache/pptx-deck/venv once
   $PY -I ~/.claude/skills/pptx-deck/scripts/build.py demo/deck.yaml -o demo/deck.pptx
   $PY -I ~/.claude/skills/pptx-deck/scripts/preview.py demo/deck.pptx -o demo/preview --sheet
   ```
4. **Look at the PNGs** (Read `preview/sheet.png`, then any slide that looks off). Fix every build warning and
   preview issue (overflow, text collision, shape off the slide) by shortening text, splitting a slide, or changing
   `gap`/`span`/`size`. Rebuild until clean.
5. **Hand over** the .pptx path, the slide list and a note that speaker notes are on every slide.

## Rules

- 5-10 slides unless asked otherwise. One idea per slide; a title that says the point.
- Speaker notes on every slide (`notes:`): what to say, not a copy of the slide.
- No secrets in decks: no license keys, API keys, tokens, internal hostnames or customer data. Redact command output.
- Always preview and look before handing over.

## Spec

```yaml
theme: {accents: {agent: "#059669"}, font: Arial}  # optional; any Theme field (bg, ink, muted, code_bg, ...)
accent: blue          # optional default slide accent (else cycles blue, green, purple, amber)
slides:
  - type: ...         # every slide: title, kicker (small line above), notes, accent
```

Colours anywhere: an accent name (`blue green purple amber red teal pink grey`, plus your own from `theme.accents`),
`ink`/`muted`/`line`, or hex. Inline text markup: `**bold**`, `` `code` ``, `[text](url)`, `[text]{red}`
(bold, coloured). In bullet lists a nested list is sub-bullets of the item before it.

| type | keys |
|---|---|
| `title` | `title`, `subtitle`, `kicker`, `chips: [{label, color}]`, `footer` |
| `section` | `title`, `subtitle`, `kicker` |
| `closing` | `title` (default "Questions"), `subtitle`, `bullets`, `chips` |
| `bullets` | `bullets: [...]` or `columns: [{heading, color, bullets}]` (2-3), `size`, `footer` (bold line at bottom) |
| `diagram` | `nodes`, `edges`, `groups`, `cols`, `rows`, `gap` (`0.9` or `[x, y]`), `legend: [{label, color}]`, `caption` |
| `code` | `code` or `include_file`, `lang` (json/yaml/shell, from extension), `pretty` (JSON, default true), `lines: ["1-20"]`, `highlight: [3, "7-9"]`, `highlight_match: ["\"healthy\": false"]`, `header` (e.g. the command), `caption` (str or list) + `caption_title`, `max_size`, `min_size`, `footer` |
| `table` | `columns: [...]`, `rows: [[...]]`, `widths: [2, 1, 3]`, `size` (auto), `footer` |
| `decisions` | `items: [{decision, why, rejected, tradeoff, color}]` (1-6 cards) |
| `cards` | `items: [{title, body, color}]` |
| `stats` | `items: [{value, label, color}]` |
| `image` | `path`, `caption`, `facts: [{value, label}]` or `side: [bullets]`, `border` |

Diagram: a grid of `cols` x `rows` cells over the content area.

```yaml
groups: [{id: agent, label: "acme-agent", cells: [col, row, colspan, rowspan], color: green, dashed: false}]
nodes:  [{id: api, label: "Status API", sub: ":8003" , at: [col, row], span: [1, 1], color: green,
          style: solid|soft|outline, shape: rounded|rect|pill|cylinder|ellipse|hexagon|diamond, h: 0.9, w: 2, mono: false}]
edges:  [{from: user, to: api, label: "GET", both: false, dashed: false, color: muted,
          route: straight|hv|vh, label_pos: above|below|left|right|mid, offset: 0}]
```

Arrows run border to border: straight when the boxes share a row or column band, else diagonal, or an elbow with
`route: hv|vh`. Opposite edges (a->b, b->a) are offset automatically. Groups can nest one level; edges may target a
group id. Keep 6-10 nodes; give labels room by leaving a column empty or raising `gap`.

## Custom slides in Python

```python
import os, sys; sys.path.insert(0, os.path.expanduser("~/.claude/skills/pptx-deck/scripts"))
from deckkit import Deck, Theme
deck = Deck(Theme.from_dict({"accents": {"agent": "059669"}}))
s = deck.slide("Title", notes="...", kicker="Demo", accent="agent")   # Canvas; s.raw is the pptx slide
a = s.box(0.7, 2, 3, 1.2, ["Agent", "sub line"], "agent"); b = s.box(6, 2, 3, 1.2, "Backend", "blue")
s.connect(a, b, label="HTTPS"); s.text(0.7, 4, 12, 2, ["point", ["sub"]], 22, bullets=True, fit=True)
s.code(0.7, 4, 8, 3, source, "json", highlight={2}); s.table(...); s.image(path, x, y, w, h); s.panel(...)
deck.save("out.pptx"); print(deck.warnings)
```

Units are inches on a 13.333 x 7.5 slide; content area x 0.7-12.9, y 1.7-7.0. Run with the venv python and `-I`.

`render_card.py` makes screenshot-style PNGs for `image` slides:
`$PY -I render_card.py out.json -o card.png --title "curl .../health" [--highlight 3 4] [--light]`, or
`--md issue.md` for a GitHub-style card (needs Chrome).

## Limitations

- The preview is approximate (Pillow, not PowerPoint); wrapping can differ by a word. Check the real deck once.
- Diagram arrows are straight or one elbow; no automatic routing around boxes.
- Browser-viewable (HTML) output is planned, not built yet.
