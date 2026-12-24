"""Build a .pptx from a YAML deck spec.

    PY=$(~/.claude/skills/pptx-deck/scripts/setup.sh)
    $PY -I ~/.claude/skills/pptx-deck/scripts/build.py deck.yaml -o deck.pptx

Spec: top-level `theme` (Theme overrides), `accent` (default slide accent) and `slides` (a list).
Every slide has `type`, and may have `title`, `kicker`, `notes` and `accent`. See SKILL.md.
Paths (image `path`, code `include_file`) are relative to the spec file.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml
from deckkit import (
    CONTENT_BOTTOM,
    CONTENT_TOP,
    LEFT,
    RIGHT,
    Canvas,
    Deck,
    Rect,
    Theme,
    endpoints,
    paragraph_height,
    text_width,
    tint,
)

CYCLE = ("blue", "green", "purple", "amber")
WIDTH = RIGHT - LEFT


@dataclass
class Ctx:
    """Per-build state handed to every slide renderer."""

    deck: Deck
    base: Path
    default_accent: str | None

    def path(self, p: str) -> Path:
        q = Path(p).expanduser()
        return q if q.is_absolute() else self.base / q


def start(ctx: Ctx, spec: dict[str, Any], number: bool = True, title: bool = True) -> Canvas:
    """New slide with the common keys: title, kicker, notes, accent."""
    accent = spec.get("accent") or ctx.default_accent or CYCLE[ctx.deck.count % len(CYCLE)]
    return ctx.deck.slide(
        spec.get("title") if title else None,
        str(spec.get("notes", "")),
        spec.get("kicker") if title else None,
        accent,
        number,
    )


def color_of(item: dict[str, Any], i: int, fallback: str | None = None) -> str:
    return item.get("color") or fallback or CYCLE[i % len(CYCLE)]


def chips(s: Canvas, items: list[Any], y: float) -> None:
    x = LEFT + 0.2
    for i, item in enumerate(items):
        item = item if isinstance(item, dict) else {"label": str(item)}
        w = max(text_width(item["label"], 18, bold=True) + 0.6, 1.6)
        s.box(x, y, w, 0.6, item["label"], color_of(item, i), size=18)
        x += w + 0.25


# ---------- slide types ----------


def slide_title(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec, number=False, title=False)
    if spec.get("kicker"):
        s.text(LEFT + 0.2, 1.55, 11, 0.5, spec["kicker"], 18, "accent", bold=True)
    s.text(LEFT + 0.2, 2.1, WIDTH - 0.2, 1.3, spec.get("title", ""), 56, "ink", bold=True, fit=True, min_size=36)
    if spec.get("subtitle"):
        s.text(LEFT + 0.2, 3.45, WIDTH - 0.2, 0.9, spec["subtitle"], 26, "muted", fit=True)
    if spec.get("chips"):
        chips(s, spec["chips"], 4.65)
    if spec.get("footer"):
        s.text(LEFT + 0.2, 6.3, WIDTH - 0.2, 0.5, spec["footer"], 16, "muted")


def slide_section(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec, title=False)
    s.rect(LEFT + 0.2, 2.55, 1.2, 0.08, "accent")
    if spec.get("kicker"):
        s.text(LEFT + 0.2, 1.95, 11, 0.5, spec["kicker"], 18, "accent", bold=True)
    s.text(LEFT + 0.2, 2.85, WIDTH - 0.2, 1.3, spec.get("title", ""), 48, "ink", bold=True, fit=True, min_size=30)
    if spec.get("subtitle"):
        s.text(LEFT + 0.2, 4.2, WIDTH - 0.2, 1.4, spec["subtitle"], 24, "muted", fit=True)


def slide_closing(ctx: Ctx, spec: dict[str, Any]) -> None:
    spec = {"title": "Questions", **spec}
    s = start(ctx, spec)
    y = CONTENT_TOP + 0.3
    if spec.get("subtitle"):
        s.text(LEFT, y, WIDTH, 0.8, spec["subtitle"], 26, "muted", fit=True)
        y += 1.0
    if spec.get("bullets"):
        s.text(LEFT, y, WIDTH, 5.4 - y, spec["bullets"], 24, bullets=True, spacing=14, fit=True)
    if spec.get("chips"):
        chips(s, spec["chips"], 5.75)


def slide_bullets(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec)
    bottom = CONTENT_BOTTOM - (0.7 if spec.get("footer") else 0)
    size = spec.get("size", 24)
    if spec.get("columns"):
        columns(s, spec["columns"], CONTENT_TOP + 0.05, bottom - CONTENT_TOP - 0.05, size)
    else:
        s.text(
            LEFT,
            CONTENT_TOP + 0.1,
            WIDTH,
            bottom - CONTENT_TOP - 0.1,
            spec.get("bullets", []),
            size,
            bullets=spec.get("bulleted", True),
            spacing=12,
            fit=True,
            min_size=14,
        )
    footer(s, spec)


def columns(s: Canvas, cols: list[dict[str, Any]], y: float, h: float, size: float) -> None:
    gap = 0.35
    w = (WIDTH - gap * (len(cols) - 1)) / len(cols)
    for i, col in enumerate(cols):
        x = LEFT + i * (w + gap)
        color = color_of(col, i)
        need = 0.95 + sum(
            paragraph_height(r, w - 0.85) + 8 / 72
            for r, _ in s.paragraphs(col.get("bullets", []), min(size, 20), "ink", False, None, True)
        )
        h = min(h, max(need + 0.4, 2.4))
        s.panel(x, y, w, h)
        s.rect(x, y + 0.2, 0.1, h - 0.4, color)
        top = y + 0.2
        if col.get("heading"):
            s.text(x + 0.3, top, w - 0.5, 0.6, col["heading"], 22, color, bold=True, fit=True, min_size=14)
            top += 0.7
        s.text(
            x + 0.3,
            top,
            w - 0.5,
            y + h - top - 0.15,
            col.get("bullets", []),
            min(size, 20),
            bullets=True,
            spacing=8,
            fit=True,
            min_size=12,
        )


def footer(s: Canvas, spec: dict[str, Any]) -> None:
    if spec.get("footer"):
        s.text(LEFT, CONTENT_BOTTOM - 0.6, WIDTH, 0.6, spec["footer"], 18, "accent", bold=True, fit=True, min_size=12)


def slide_image(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec)
    bottom = CONTENT_BOTTOM - (0.55 if spec.get("caption") else 0)
    side = spec.get("side") or spec.get("facts")
    w = WIDTH - (4.0 if side else 0)
    s.image(
        ctx.path(spec["path"]), LEFT, CONTENT_TOP - 0.1, w, bottom - CONTENT_TOP + 0.05, border=spec.get("border", True)
    )
    if spec.get("facts"):
        facts(s, spec["facts"], LEFT + w + 0.3, CONTENT_TOP - 0.1, 3.7, bottom - CONTENT_TOP + 0.05)
    elif side:
        s.panel(LEFT + w + 0.3, CONTENT_TOP - 0.1, 3.7, bottom - CONTENT_TOP + 0.05)
        s.text(
            LEFT + w + 0.5,
            CONTENT_TOP + 0.1,
            3.3,
            bottom - CONTENT_TOP - 0.3,
            side,
            18,
            bullets=True,
            spacing=10,
            fit=True,
            min_size=11,
        )
    if spec.get("caption"):
        s.text(LEFT, CONTENT_BOTTOM - 0.5, WIDTH, 0.5, spec["caption"], 16, "muted", fit=True, min_size=11)


def facts(s: Canvas, items: list[Any], x: float, y: float, w: float, h: float) -> None:
    """Side panel of big value + small label pairs."""
    step = min(1.05, (h - 0.3) / max(len(items), 1))
    s.panel(x, y, w, min(h, step * len(items) + 0.35))
    for i, item in enumerate(items):
        value, label = (item["value"], item.get("label", "")) if isinstance(item, dict) else item
        yy = y + 0.2 + i * step
        s.text(x + 0.25, yy, w - 0.4, 0.5, str(value), 22, "accent", bold=True, fit=True, min_size=13)
        s.text(x + 0.25, yy + 0.45, w - 0.4, step - 0.45, str(label), 12, "muted", fit=True, min_size=9)


def parse_lines(sel: Any, total: int) -> set[int]:
    """1-based line numbers from ints and 'a-b' strings."""
    out: set[int] = set()
    for item in sel if isinstance(sel, list) else [sel]:
        if isinstance(item, int):
            out.add(item)
            continue
        m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d*)\s*)?", str(item))
        if not m:
            raise ValueError(f"bad line selector {item!r}: use 7 or '3-9'")
        a = int(m[1])
        b = int(m[2]) if m[2] else (total if m[2] == "" else a)
        out.update(range(a, b + 1))
    return out


def code_source(ctx: Ctx, spec: dict[str, Any]) -> tuple[str, str | None]:
    lang = spec.get("lang")
    if spec.get("include_file"):
        path = ctx.path(spec["include_file"])
        src = path.read_text()
        lang = lang or {".json": "json", ".yaml": "yaml", ".yml": "yaml", ".sh": "shell"}.get(path.suffix)
    else:
        src = str(spec.get("code", ""))
    if lang == "json" and spec.get("pretty", True):
        with contextlib.suppress(json.JSONDecodeError):  # JSON lines or a fragment: show as written
            src = json.dumps(json.loads(src), indent=spec.get("indent", 2), ensure_ascii=False)
    if spec.get("lines"):
        lines = src.rstrip("\n").split("\n")
        keep = sorted(parse_lines(spec["lines"], len(lines)))
        src = "\n".join(lines[n - 1] for n in keep if n <= len(lines))
    return src, lang


def slide_code(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec)
    src, lang = code_source(ctx, spec)
    lines = src.rstrip("\n").split("\n")
    marks = parse_lines(spec["highlight"], len(lines)) if spec.get("highlight") else set()
    for needle in spec.get("highlight_match", []):
        marks.update(i for i, ln in enumerate(lines, 1) if needle in ln)
    caption = spec.get("caption")
    bottom = CONTENT_BOTTOM - (0.6 if spec.get("footer") else 0)
    w = WIDTH - (4.3 if caption else 0)
    s.code(
        LEFT,
        CONTENT_TOP - 0.05,
        w,
        bottom - CONTENT_TOP + 0.05,
        src,
        lang,
        marks,
        spec.get("header"),
        spec.get("max_size", 18),
        spec.get("min_size", 9),
    )
    if caption:
        x = LEFT + w + 0.3
        s.panel(x, CONTENT_TOP - 0.05, 4.0, bottom - CONTENT_TOP + 0.05)
        top = CONTENT_TOP + 0.15
        if spec.get("caption_title"):
            s.text(x + 0.25, top, 3.5, 0.5, spec["caption_title"], 20, "accent", bold=True, fit=True, min_size=13)
            top += 0.6
        s.text(
            x + 0.25,
            top,
            3.55,
            bottom - top - 0.2,
            caption,
            18,
            bullets=isinstance(caption, list),
            spacing=10,
            fit=True,
            min_size=11,
        )
    footer(s, spec)


def slide_table(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec)
    rows = ([spec["columns"]] if spec.get("columns") else []) + [list(r) for r in spec.get("rows", [])]
    if not rows:
        s.warn("table has no rows")
        return
    bottom = CONTENT_BOTTOM - (0.6 if spec.get("footer") else 0)
    avail = bottom - CONTENT_TOP - 0.1
    size = spec.get("size")
    if size is None:
        size = 18
        while size > 11 and sum(s.table_layout(rows, WIDTH, spec.get("widths"), size)[1]) > avail:
            size -= 1
    s.table(LEFT, CONTENT_TOP, WIDTH, rows, spec.get("widths"), size, header=bool(spec.get("columns")))
    footer(s, spec)


CARD_SECTIONS = {
    "decisions": [("why", "WHY"), ("rejected", "NOT CHOSEN"), ("tradeoff", "TRADE-OFF")],
    "cards": [("body", None)],
}


def card_grid(n: int) -> tuple[int, int]:
    cols = {1: 1, 2: 2, 3: 3, 4: 2}.get(n, 3)
    return cols, -(-n // cols)


def slide_cards(ctx: Ctx, spec: dict[str, Any], kind: str) -> None:
    s = start(ctx, spec)
    items = spec.get("items", [])
    cols, rows = card_grid(len(items))
    bottom = CONTENT_BOTTOM - (0.6 if spec.get("footer") else 0)
    gap = 0.3
    w = (WIDTH - gap * (cols - 1)) / cols
    h = (bottom - CONTENT_TOP - gap * (rows - 1)) / rows
    h = min(h, 4.3 if kind == "decisions" else 3.0)
    for i, item in enumerate(items):
        x, y = LEFT + (i % cols) * (w + gap), CONTENT_TOP + (i // cols) * (h + gap)
        card(s, item, Rect(x, y, w, h), color_of(item, i), CARD_SECTIONS[kind], rows)
    footer(s, spec)


def card(
    s: Canvas, item: dict[str, Any], r: Rect, color: str, sections: list[tuple[str, str | None]], rows: int
) -> None:
    s.panel(r.x, r.y, r.w, r.h)
    s.rect(r.x, r.y + 0.18, 0.1, r.h - 0.36, color)
    title = item.get("decision") or item.get("title", "")
    head_h = 0.95 if rows == 1 else 0.75
    s.text(
        r.x + 0.3,
        r.y + 0.15,
        r.w - 0.45,
        head_h,
        title,
        22 if rows == 1 else 20,
        color,
        bold=True,
        fit=True,
        min_size=13,
    )
    body: list[Any] = []
    for key, label in sections:
        value = item.get(key) or (item.get("trade_off") if key == "tradeoff" else None)
        if not value:
            continue
        if label:
            body.append((label, {"size": 11, "bold": True, "color": "muted"}))
        body.append(value)
    s.text(
        r.x + 0.3,
        r.y + 0.2 + head_h,
        r.w - 0.45,
        r.h - head_h - 0.35,
        body,
        17 if rows == 1 else 15,
        spacing=5,
        fit=True,
        min_size=10,
    )


def slide_stats(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec)
    items = spec.get("items", [])
    cols = 3 if len(items) != 4 else 2
    rows = -(-len(items) // cols)
    bottom = CONTENT_BOTTOM - (0.6 if spec.get("footer") else 0)
    gap = 0.3
    w = (WIDTH - gap * (cols - 1)) / cols
    h = min(2.4, (bottom - CONTENT_TOP - gap * (rows - 1)) / rows)
    for i, item in enumerate(items):
        x, y = LEFT + (i % cols) * (w + gap), CONTENT_TOP + (i // cols) * (h + gap)
        s.panel(x, y, w, h)
        s.text(
            x + 0.3,
            y + 0.25,
            w - 0.5,
            h * 0.48,
            str(item["value"]),
            46,
            color_of(item, i),
            bold=True,
            fit=True,
            min_size=24,
        )
        s.text(
            x + 0.3,
            y + 0.25 + h * 0.5,
            w - 0.5,
            h * 0.5 - 0.35,
            item.get("label", ""),
            16,
            "muted",
            fit=True,
            min_size=11,
        )
    footer(s, spec)


# ---------- diagram ----------


@dataclass
class Grid:
    x: float
    y: float
    cw: float
    ch: float

    def cells(self, col: float, row: float, cs: float = 1, rs: float = 1) -> Rect:
        return Rect(self.x + col * self.cw, self.y + row * self.ch, cs * self.cw, rs * self.ch)


def as_cells(v: Any, what: str) -> list[float]:
    if not isinstance(v, list) or len(v) not in (2, 4):
        raise ValueError(f"{what}: expected [col, row] or [col, row, colspan, rowspan], got {v!r}")
    return [float(n) for n in v]


def depth_of(group: dict[str, Any], groups: list[dict[str, Any]]) -> int:
    """How many other groups enclose this one."""
    c0, r0, cs, rs = group["_cells"]
    return sum(
        1
        for g in groups
        if g is not group
        and g["_cells"][0] <= c0
        and g["_cells"][1] <= r0
        and g["_cells"][0] + g["_cells"][2] >= c0 + cs
        and g["_cells"][1] + g["_cells"][3] >= r0 + rs
        and g["_cells"] != group["_cells"]
    )


def slide_diagram(ctx: Ctx, spec: dict[str, Any]) -> None:
    s = start(ctx, spec)
    nodes, groups = spec.get("nodes", []), spec.get("groups", [])
    for n in nodes:
        at = as_cells(n.get("at", [0, 0]), f"node {n.get('id')}")
        span = n.get("span", [1, 1])
        n["_cells"] = at if len(at) == 4 else [*at, float(span[0]), float(span[1])]
    for g in groups:
        g["_cells"] = as_cells(g.get("cells"), f"group {g.get('id')}")
    extent = [n["_cells"] for n in nodes] + [g["_cells"] for g in groups]
    cols = spec.get("cols") or max(c[0] + c[2] for c in extent)
    rows = spec.get("rows") or max(c[1] + c[3] for c in extent)
    has_foot = spec.get("caption") or spec.get("legend")
    area = Rect(LEFT - 0.1, CONTENT_TOP - 0.05, WIDTH + 0.2, CONTENT_BOTTOM - CONTENT_TOP - (0.5 if has_foot else 0))
    grid = Grid(area.x, area.y, area.w / cols, area.h / rows)
    gap = spec.get("gap", [0.9, 0.6])
    gx, gy = gap if isinstance(gap, list) else [gap, gap]

    rects: dict[str, Rect] = {}
    for g in groups:
        g["_depth"] = depth_of(g, groups)
        inset = 0.06 + 0.16 * g["_depth"]
        rects[g["id"]] = grid.cells(*g["_cells"]).inset(inset)
    for g in sorted(groups, key=lambda g: g["_depth"]):
        draw_group(s, g, rects[g["id"]])
    for n in nodes:
        rects[n["id"]] = node_rect(grid, n, groups, gx, gy)
        draw_node(s, n, rects[n["id"]])
    draw_edges(s, spec.get("edges", []), rects)
    diagram_footer(s, spec)


def node_rect(grid: Grid, n: dict[str, Any], groups: list[dict[str, Any]], gx: float, gy: float) -> Rect:
    """Cell rect minus the gap, pushed inside any enclosing group, then sized by optional w/h."""
    cell = grid.cells(*n["_cells"])
    depth = max((g["_depth"] + 1 for g in groups if contains(g["_cells"], n["_cells"])), default=0)
    dx = max(gx / 2, 0.06 + 0.16 * (depth - 1) + 0.2) if depth else gx / 2
    dy = max(gy / 2, 0.06 + 0.16 * (depth - 1) + 0.24) if depth else gy / 2
    r = cell.inset(dx, dy)
    w, h = min(n.get("w", r.w), r.w), min(n.get("h", r.h), r.h)
    return Rect(r.cx - w / 2, r.cy - h / 2, w, h)


def contains(outer: list[float], inner: list[float]) -> bool:
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and outer[0] + outer[2] >= inner[0] + inner[2]
        and outer[1] + outer[3] >= inner[1] + inner[3]
    )


def draw_group(s: Canvas, g: dict[str, Any], r: Rect) -> None:
    color = s.c(g.get("color", "grey"))
    fill = None if g.get("fill") is False else tint(color, 0.94 if g["_depth"] == 0 else 0.88)
    s.panel(r.x, r.y, r.w, r.h, fill, tint(color, 0.35), dash=g.get("dashed", False))
    if g.get("label"):
        label = g["label"]
        w = min(text_width(label, 13, bold=True) + 0.4, r.w - 0.3)
        s.box(r.x + 0.2, r.y - 0.16, w, 0.32, label, color, size=13, shape="pill", min_size=8)


def draw_node(s: Canvas, n: dict[str, Any], r: Rect) -> None:
    color = n.get("color", "ink")
    style = n.get("style", "solid")
    sub = n.get("sub", [])
    content = [n.get("label", n["id"]), *(sub if isinstance(sub, list) else [sub])]
    fill, line, fg = {
        "solid": (color, None, None),
        "soft": (tint(s.c(color), 0.85), color, "ink"),
        "outline": ("panel", color, "ink"),
    }[style]
    font = s.theme.mono if n.get("mono") else None
    s.box(
        r.x,
        r.y,
        r.w,
        r.h,
        content,
        fill,
        fg=fg,
        line=line,
        size=n.get("size", 17),
        shape=n.get("shape", "rounded"),
        font=font,
    )


def draw_edges(s: Canvas, edges: list[dict[str, Any]], rects: dict[str, Rect]) -> None:
    pairs = {(e["from"], e["to"]) for e in edges}
    for e in edges:
        a, b = rects.get(e["from"]), rects.get(e["to"])
        if a is None or b is None:
            s.warn(f"edge {e['from']} -> {e['to']}: unknown id")
            continue
        kw: dict[str, Any] = {
            "color": e.get("color", "muted"),
            "width": e.get("width", 2.0),
            "head": "both" if e.get("both") else e.get("head", "end"),
            "dash": e.get("dashed", False),
            "label": e.get("label"),
            "label_pos": e.get("label_pos"),
            "label_size": e.get("label_size", 12),
        }
        route = e.get("route", "straight")
        if route in ("hv", "vh"):
            s.elbow(a, b, route[0], **kw)
            continue
        offset = e.get("offset", 0.0)
        if not offset and (e["to"], e["from"]) in pairs and e["from"] != e["to"]:
            offset = 0.12 if e["from"] < e["to"] else -0.12
            if not kw["label_pos"]:  # keep the two labels apart: outside each line
                _, y1, _, y2 = endpoints(a, b)
                horizontal = abs(y2 - y1) < 0.05
                kw["label_pos"] = (
                    ("below" if offset > 0 else "above") if horizontal else ("right" if offset > 0 else "left")
                )
        s.connect(a, b, offset, **kw)


def diagram_footer(s: Canvas, spec: dict[str, Any]) -> None:
    y = CONTENT_BOTTOM - 0.42
    x = RIGHT
    for i, item in enumerate(reversed(spec.get("legend", []))):
        item = item if isinstance(item, dict) else {"label": str(item)}
        w = text_width(item["label"], 12, bold=True) + 0.4
        x -= w
        s.box(x, y, w, 0.34, item["label"], color_of(item, len(spec["legend"]) - 1 - i), size=12, shape="pill")
        x -= 0.15
    if spec.get("caption"):
        s.text(LEFT, y - 0.04, x - LEFT - 0.2, 0.45, spec["caption"], 15, "muted", fit=True, min_size=10)


# ---------- driver ----------

RENDERERS: dict[str, Callable[[Ctx, dict[str, Any]], None]] = {
    "title": slide_title,
    "section": slide_section,
    "closing": slide_closing,
    "bullets": slide_bullets,
    "diagram": slide_diagram,
    "code": slide_code,
    "table": slide_table,
    "decisions": lambda c, s: slide_cards(c, s, "decisions"),
    "cards": lambda c, s: slide_cards(c, s, "cards"),
    "stats": slide_stats,
    "image": slide_image,
}


def build(spec_path: Path, out: Path) -> Deck:
    spec = yaml.safe_load(spec_path.read_text()) or {}
    deck = Deck(Theme.from_dict(spec.get("theme")))
    ctx = Ctx(deck, spec_path.resolve().parent, spec.get("accent"))
    for i, slide in enumerate(spec.get("slides", []), 1):
        kind = slide.get("type", "bullets")
        if kind not in RENDERERS:
            raise SystemExit(f"slide {i}: unknown type {kind!r}; known: {', '.join(RENDERERS)}")
        try:
            RENDERERS[kind](ctx, slide)
        except (KeyError, ValueError, OSError) as err:
            raise SystemExit(f"slide {i} ({kind}): {err}") from err
    if deck.count > 10:
        deck.warnings.append(f"deck has {deck.count} slides; the default target is 5-10")
    out.parent.mkdir(parents=True, exist_ok=True)
    deck.save(out)
    return deck


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path, help="deck spec (YAML)")
    ap.add_argument("-o", "--out", type=Path, help="output .pptx (default: next to the spec)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when there are layout warnings")
    args = ap.parse_args(argv)
    out = args.out or args.spec.with_suffix(".pptx")
    deck = build(args.spec, out)
    print(f"{out}: {deck.count} slides")
    for w in deck.warnings:
        print(f"  warning: {w}")
    return 1 if args.strict and deck.warnings else 0


if __name__ == "__main__":
    sys.exit(main())
