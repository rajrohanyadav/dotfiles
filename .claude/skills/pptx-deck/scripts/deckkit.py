"""Drawing layer for 16:9 python-pptx decks.

Light background, ink text, a left accent bar per slide, one accent colour per role or idea,
Arial and Courier New. Every position and size is in inches; font sizes are in points.

    from deckkit import Deck
    deck = Deck()
    s = deck.slide("Title", notes="What I say here.", kicker="Section", accent="blue")
    a = s.box(0.7, 2, 3, 1.2, ["Agent", "acme-agent"], "green")
    b = s.box(5, 2, 3, 1.2, "Backend", "blue")
    s.connect(a, b, label="HTTPS")
    deck.save("out.pptx")
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, fields
from functools import lru_cache
from pathlib import Path
from typing import Any

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

try:
    from PIL import Image, ImageFont
except ImportError:  # measurement falls back to a character-width heuristic
    Image = None
    ImageFont = None

SLIDE_W, SLIDE_H = 13.333, 7.5
LEFT = 0.7  # content left edge, right of the accent bar
RIGHT = SLIDE_W - 0.45
CONTENT_TOP = 1.7
CONTENT_BOTTOM = 7.0
LINE_HEIGHT = 1.2  # paragraph line height as a multiple of the font size

DEFAULT_ACCENTS = {
    "blue": "2563EB",
    "green": "059669",
    "purple": "7C3AED",
    "amber": "D97706",
    "red": "DC2626",
    "teal": "0D9488",
    "pink": "DB2777",
    "grey": "475569",
    "gray": "475569",
}

ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
SHAPES = {
    "rounded": MSO_SHAPE.ROUNDED_RECTANGLE,
    "rect": MSO_SHAPE.RECTANGLE,
    "pill": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "cylinder": MSO_SHAPE.CAN,
    "hexagon": MSO_SHAPE.HEXAGON,
    "diamond": MSO_SHAPE.DIAMOND,
}


# ---------- theme ----------


@dataclass
class Theme:
    """Colours (hex, no '#'), fonts and base sizes. Override any field from a dict with from_dict."""

    bg: str = "F8FAFC"
    ink: str = "0F172A"
    muted: str = "475569"
    line: str = "CBD5E1"
    panel: str = "FFFFFF"
    on_accent: str = "FFFFFF"
    code_bg: str = "0F172A"
    code_fg: str = "E2E8F0"
    font: str = "Arial"
    mono: str = "Courier New"
    title_size: int = 34
    body_size: int = 22
    slide_numbers: bool = True
    accents: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ACCENTS))

    @classmethod
    def from_dict(cls, overrides: dict[str, Any] | None) -> Theme:
        """Build a theme from the defaults plus overrides; `accents` entries are merged, not replaced."""
        theme = cls()
        names = {f.name for f in fields(cls)}
        for key, value in (overrides or {}).items():
            if key not in names:
                raise ValueError(f"unknown theme key {key!r}; known: {sorted(names)}")
            if key == "accents":
                theme.accents.update({k: str(v).lstrip("#") for k, v in value.items()})
            elif isinstance(getattr(theme, key), str) and key not in ("font", "mono"):
                setattr(theme, key, str(value).lstrip("#"))
            else:
                setattr(theme, key, value)
        return theme

    def rgb(self, color: str | RGBColor | None) -> RGBColor:
        """Resolve a theme field name ('ink'), an accent name ('blue') or a hex string to a colour."""
        if isinstance(color, RGBColor):
            return color
        name = str(color or "ink").strip()
        if name in self.accents:
            return RGBColor.from_string(self.accents[name].lstrip("#").upper())
        if name in {"bg", "ink", "muted", "line", "panel", "on_accent", "code_bg", "code_fg"}:
            return RGBColor.from_string(getattr(self, name).upper())
        hexpart = name.lstrip("#")
        if re.fullmatch(r"[0-9a-fA-F]{6}", hexpart):
            return RGBColor.from_string(hexpart.upper())
        raise ValueError(f"unknown colour {color!r}: use a theme name, an accent ({sorted(self.accents)}) or hex")


def tint(color: RGBColor, k: float = 0.85) -> RGBColor:
    """Mix a colour towards white by k (0 = unchanged, 1 = white)."""
    return RGBColor(*(int(v + (255 - v) * k) for v in color))


def blend(a: RGBColor, b: RGBColor, k: float) -> RGBColor:
    """Mix colour a towards colour b by k."""
    return RGBColor(*(int(x + (y - x) * k) for x, y in zip(a, b, strict=True)))


def luminance(c: RGBColor) -> float:
    """Perceived brightness, 0-255."""
    return (c[0] * 299 + c[1] * 587 + c[2] * 114) / 1000


# ---------- text measurement (shared with preview.py) ----------

FONT_CANDIDATES = {
    ("sans", False): [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    ("sans", True): [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    ("mono", False): [
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
        "/Library/Fonts/Courier New.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
    ("mono", True): [
        "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
        "/Library/Fonts/Courier New Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ],
}
MONO_NAMES = ("courier", "mono", "menlo", "consolas", "code")


def is_mono(font: str | None) -> bool:
    """True for monospace font names."""
    return any(m in (font or "").lower() for m in MONO_NAMES)


@lru_cache(maxsize=8)
def font_file(mono: bool, bold: bool) -> str | None:
    """First installed TrueType file for the family, or None."""
    for path in FONT_CANDIDATES[("mono" if mono else "sans", bold)]:
        if Path(path).exists():
            return path
    return None


@lru_cache(maxsize=256)
def pil_font(mono: bool, bold: bool, size_px: int) -> Any:
    """A PIL font for drawing and measuring; PIL's built-in font when no TrueType file is installed."""
    path = font_file(mono, bold)
    if ImageFont is None:
        return None
    if path:
        return ImageFont.truetype(path, max(size_px, 4))
    return ImageFont.load_default(max(size_px, 4))


def text_width(text: str, size: float, font: str | None = None, bold: bool = False) -> float:
    """Rendered width of one line of text, in inches."""
    if is_mono(font):
        return len(text) * 0.6 * size / 72  # Courier New advance is exactly 0.6 em
    f = pil_font(False, bold, 200)
    if f is not None and font_file(False, bold):
        return f.getlength(text) / 200 * size / 72
    return len(text) * (0.56 if bold else 0.52) * size / 72


@dataclass
class Run:
    """A styled piece of text; colour may be any value Theme.rgb accepts."""

    text: str
    size: float = 18
    bold: bool = False
    font: str = "Arial"
    color: Any = None
    link: str | None = None


def wrap_runs(runs: Sequence[Run], width: float) -> list[list[tuple[float, Run]]]:
    """Greedy word wrap of runs into lines of (x offset in inches, word run)."""
    lines: list[list[tuple[float, Run]]] = [[]]
    x = 0.0
    for run in runs:
        for word in re.split(r"( +)", run.text.replace("\n", " ")):
            if not word:
                continue
            w = text_width(word, run.size, run.font, run.bold)
            if word.strip() and x + w > width and x > 0:
                lines.append([])
                x = 0.0
            if not word.strip() and x == 0 and len(lines) > 1:
                continue  # a wrapped line doesn't start with a space
            lines[-1].append((x, Run(word, run.size, run.bold, run.font, run.color, run.link)))
            x += w
    return lines


def paragraph_height(runs: Sequence[Run], width: float, line_height: float = LINE_HEIGHT) -> float:
    """Height in inches of one wrapped paragraph."""
    size = max((r.size for r in runs), default=18)
    return len(wrap_runs(runs, width)) * size * line_height / 72


# ---------- inline markup ----------

MARKUP = re.compile(
    r"\[(?P<ltext>[^\]]+)\]\((?P<url>[^)\s]+)\)"  # [text](https://link)
    r"|\[(?P<ctext>[^\]]+)\]\{(?P<color>#?\w+)\}"  # [text]{blue}: bold, coloured
    r"|\*\*(?P<bold>.+?)\*\*"  # **bold**
    r"|`(?P<code>[^`]+)`"  # `code`
)


def parse_markup(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Split a string with **bold**, `code`, [text](url) and [text]{color} into styled parts."""
    parts: list[tuple[str, dict[str, Any]]] = []
    pos = 0
    for m in MARKUP.finditer(text):
        if m.start() > pos:
            parts.append((text[pos : m.start()], {}))
        if m["ltext"]:
            parts.append((m["ltext"], {"link": m["url"]}))
        elif m["ctext"]:
            parts.append((m["ctext"], {"color": m["color"], "bold": True}))
        elif m["bold"]:
            parts.append((m["bold"], {"bold": True}))
        else:
            parts.append((m["code"], {"mono": True}))
        pos = m.end()
    if pos < len(text):
        parts.append((text[pos:], {}))
    return parts or [("", {})]


# ---------- geometry ----------


@dataclass
class Rect:
    """An axis-aligned box in inches."""

    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def inset(self, dx: float, dy: float | None = None) -> Rect:
        dy = dx if dy is None else dy
        return Rect(self.x + dx, self.y + dy, self.w - 2 * dx, self.h - 2 * dy)


def _clip_to_border(r: Rect, tx: float, ty: float) -> tuple[float, float]:
    """Point where the ray from r's centre towards (tx, ty) leaves r."""
    dx, dy = tx - r.cx, ty - r.cy
    if dx == 0 and dy == 0:
        return r.cx, r.cy
    scale = min(r.w / 2 / abs(dx) if dx else float("inf"), r.h / 2 / abs(dy) if dy else float("inf"))
    return r.cx + dx * scale, r.cy + dy * scale


def endpoints(a: Rect, b: Rect, offset: float = 0.0) -> tuple[float, float, float, float]:
    """Start and end of an arrow from a's border to b's border.

    Straight horizontal or vertical when the boxes overlap on the other axis, otherwise along the
    line between centres. `offset` shifts the line sideways (for a pair of opposite arrows).
    """
    ox0, ox1 = max(a.x, b.x), min(a.right, b.right)
    oy0, oy1 = max(a.y, b.y), min(a.bottom, b.bottom)
    if oy1 - oy0 > 0.15 and (b.x >= a.right or a.x >= b.right):
        y = (oy0 + oy1) / 2 + offset
        return (a.right, y, b.x, y) if b.x >= a.right else (a.x, y, b.right, y)
    if ox1 - ox0 > 0.15 and (b.y >= a.bottom or a.y >= b.bottom):
        x = (ox0 + ox1) / 2 + offset
        return (x, a.bottom, x, b.y) if b.y >= a.bottom else (x, a.y, x, b.bottom)
    x1, y1 = _clip_to_border(a, b.cx, b.cy)
    x2, y2 = _clip_to_border(b, a.cx, a.cy)
    return x1, y1, x2, y2


# ---------- deck and slide canvas ----------


class Deck:
    """A 16:9 presentation with a theme; collects layout warnings while slides are drawn."""

    def __init__(self, theme: Theme | None = None) -> None:
        self.theme = theme or Theme()
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
        self.warnings: list[str] = []
        self.count = 0

    def slide(
        self,
        title: str | None = None,
        notes: str = "",
        kicker: str | None = None,
        accent: str = "ink",
        number: bool = True,
    ) -> Canvas:
        """Add a blank slide with background, accent bar, optional kicker and title, notes and fade."""
        self.count += 1
        raw = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        canvas = Canvas(self, raw, self.theme.rgb(accent), self.count)
        raw.background.fill.solid()
        raw.background.fill.fore_color.rgb = self.theme.rgb("bg")
        canvas.rect(0, 0, 0.18, SLIDE_H, canvas.accent)
        if kicker:
            canvas.text(LEFT - 0.1, 0.3, 11, 0.4, kicker, 14, "muted", bold=True)
        if title:
            size = canvas.fit_size(
                [[Run(title, self.theme.title_size, True)]], RIGHT - LEFT, 0.9, 24, self.theme.title_size
            )
            canvas.text(LEFT - 0.1, 0.55 if kicker else 0.4, RIGHT - LEFT + 0.1, 0.9, title, size, "ink", bold=True)
        if not notes.strip():
            canvas.warn("no speaker notes")
        raw.notes_slide.notes_text_frame.text = notes.strip()
        if number and self.theme.slide_numbers:
            canvas.text(RIGHT - 1.0, 7.05, 1.0, 0.3, str(self.count), 11, "muted", align="right")
        fade(raw)
        return canvas

    def save(self, path: str | Path) -> None:
        self.prs.save(str(path))


class Canvas:
    """Drawing helpers bound to one slide. `raw` is the python-pptx slide for anything not covered."""

    def __init__(self, deck: Deck, raw: Any, accent: RGBColor, index: int) -> None:
        self.deck = deck
        self.raw = raw
        self.theme = deck.theme
        self.accent = accent
        self.index = index

    def warn(self, message: str) -> None:
        self.deck.warnings.append(f"slide {self.index}: {message}")

    def c(self, color: Any) -> RGBColor:
        """Resolve a colour; 'accent' means this slide's accent."""
        return self.accent if color == "accent" else self.theme.rgb(color)

    # ----- text -----

    def runs(self, part: Any, size: float, color: Any, bold: bool, font: str | None) -> list[Run]:
        """Turn a str (with markup), a (text, style) tuple or a tuple of those into Runs."""
        font = font or self.theme.font
        if isinstance(part, str):
            pieces = parse_markup(part)
        elif isinstance(part, tuple) and len(part) == 2 and isinstance(part[1], dict):
            pieces = [part]
        else:
            return [r for p in part for r in self.runs(p, size, color, bold, font)]
        out = []
        for text, st in pieces:
            run_font = self.theme.mono if st.get("mono") else st.get("font", font)
            out.append(
                Run(
                    text,
                    st.get("size", size * (0.92 if st.get("mono") and not is_mono(font) else 1)),
                    st.get("bold", bold),
                    run_font,
                    st.get("color", "accent" if st.get("link") else color),
                    st.get("link"),
                )
            )
        return out

    def paragraphs(
        self, content: Any, size: float, color: Any, bold: bool, font: str | None, bullets: bool
    ) -> list[tuple[list[Run], int]]:
        """Normalise content to (runs, level). A list nested in a list is sub-items of the line before."""
        items = content if isinstance(content, list) else [content]
        out: list[tuple[list[Run], int]] = []
        for item in items:
            if isinstance(item, list):
                sub = self.paragraphs(item, size * 0.85, color, bold, font, bullets)
                out.extend((r, lvl + 1) for r, lvl in sub)
            else:
                out.append((self.runs(item, size, color, bold, font), 0))
        return out

    def fit_size(
        self, paras: Iterable[Sequence[Run]], w: float, h: float, min_size: float, max_size: float, spacing: float = 6
    ) -> float:
        """Largest size <= max_size at which the paragraphs fit w x h (sizes scale proportionally)."""
        paras = [list(p) for p in paras]
        base = max((r.size for p in paras for r in p), default=max_size) or max_size
        size = max_size
        while size > min_size:
            k = size / base
            scaled = [[Run(r.text, r.size * k, r.bold, r.font) for r in p] for p in paras]
            total = sum(paragraph_height(p, w) for p in scaled) + spacing * k / 72 * (len(paras) - 1)
            if total <= h:
                return size
            size -= 1
        return min_size

    def text(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        content: Any,
        size: float | None = None,
        color: Any = "ink",
        bold: bool = False,
        align: str = "left",
        anchor: str = "top",
        font: str | None = None,
        bullets: bool = False,
        spacing: float = 6,
        fit: bool = False,
        min_size: float = 11,
        fill: Any = None,
    ) -> Any:
        """A text box. content: str with markup, or a list of lines (nested list = sub-bullets).

        fit=True shrinks the font until the text fits the box, down to min_size, then warns.
        """
        size = size or self.theme.body_size
        paras = self.paragraphs(content, size, color, bold, font, bullets)
        inner_w = w - 0.1 - (0.35 if bullets else 0)
        if fit:
            new = self.fit_size([p for p, _ in paras], inner_w, h - 0.1, min_size, size, spacing)
            if new != size:
                paras = self.paragraphs(content, new, color, bold, font, bullets)
                size = new
        height = sum(paragraph_height(p, inner_w - 0.35 * lvl) for p, lvl in paras)
        height += spacing / 72 * (len(paras) - 1)
        if height > h + 0.05:
            snippet = paras[0][0][0].text[:40] if paras and paras[0][0] else ""
            self.warn(f"text may overflow its box ({height:.2f}in > {h:.2f}in): {snippet!r}")
        tb = self.raw.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if fill is not None:
            tb.fill.solid()
            tb.fill.fore_color.rgb = self.c(fill)
        self._fill_frame(tb.text_frame, paras, align, anchor, bullets, spacing, margin=0.05)
        return tb

    def _fill_frame(
        self,
        tf: Any,
        paras: list[tuple[list[Run], int]],
        align: str,
        anchor: str,
        bullets: bool,
        spacing: float,
        margin: float,
    ) -> None:
        tf.word_wrap = True
        tf.vertical_anchor = ANCHOR[anchor]
        tf.margin_left = tf.margin_right = Inches(margin)
        tf.margin_top = tf.margin_bottom = Inches(0.05)
        for i, (runs, level) in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = ALIGN[align]
            p.space_after = Pt(spacing if i < len(paras) - 1 else 0)
            if bullets:
                self._bullet(p, level, runs[0].size if runs else 18)
            for run in runs:
                r = p.add_run()
                r.text = run.text
                r.font.size = Pt(run.size)
                r.font.bold = run.bold
                r.font.name = run.font
                r.font.color.rgb = self.c(run.color)
                if run.link:
                    r.hyperlink.address = run.link

    def _bullet(self, p: Any, level: int, size: float) -> None:
        """Real hanging-indent bullet: marL/indent plus buClr and buChar, in schema order."""
        indent = 0.3 + 0.05 * (size > 20)
        ppr = p._p.get_or_add_pPr()
        ppr.set("marL", str(int(Inches(indent + 0.35 * level))))
        ppr.set("indent", str(int(-Inches(indent))))
        clr = etree.SubElement(ppr, qn("a:buClr"))
        etree.SubElement(clr, qn("a:srgbClr"), val=str(self.accent))
        etree.SubElement(ppr, qn("a:buFont"), typeface="Arial")
        etree.SubElement(ppr, qn("a:buChar"), char="•" if level == 0 else "\u2013")

    # ----- shapes -----

    def rect(self, x: float, y: float, w: float, h: float, color: Any, line: Any = None, shape: str = "rect") -> Any:
        """A filled shape with no text."""
        sh = self.raw.shapes.add_shape(SHAPES[shape], Inches(x), Inches(y), Inches(w), Inches(h))
        self.style(sh, color, line)
        return sh

    def style(self, sh: Any, color: Any, line: Any = None, line_width: float = 1.5, dash: bool = False) -> None:
        """Solid fill (or none when color is None), optional outline, no shadow."""
        if color is None:
            sh.fill.background()
        else:
            sh.fill.solid()
            sh.fill.fore_color.rgb = self.c(color)
        if line is None:
            sh.line.fill.background()
        else:
            sh.line.color.rgb = self.c(line)
            sh.line.width = Pt(line_width)
            if dash:
                sh.line.dash_style = MSO_LINE.DASH
        sh.shadow.inherit = False

    def panel(self, x: float, y: float, w: float, h: float, fill: Any = "panel", line: Any = "line", **kw: Any) -> Rect:
        """A white rounded card behind other content. Returns its Rect."""
        sh = self.raw.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        self.style(sh, fill, line, dash=kw.get("dash", False))
        sh.adjustments[0] = min(0.08, 0.12 / max(min(w, h), 0.1))
        return Rect(x, y, w, h)

    def box(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        content: Any,
        fill: Any = "ink",
        fg: Any = None,
        line: Any = None,
        size: float = 16,
        bold: bool = True,
        shape: str = "rounded",
        align: str = "center",
        anchor: str = "middle",
        font: str | None = None,
        min_size: float = 10,
    ) -> Rect:
        """A filled shape with centred text: first line bold, the rest smaller. Text shrinks to fit."""
        sh = self.raw.shapes.add_shape(SHAPES[shape], Inches(x), Inches(y), Inches(w), Inches(h))
        self.style(sh, fill, line)
        if shape in ("rounded", "pill"):
            sh.adjustments[0] = 0.5 if shape == "pill" else min(0.12, 0.15 / max(min(w, h), 0.1))
        if fg is None:
            fg = "on_accent" if fill is not None and luminance(self.c(fill)) < 160 else "ink"
        lines = content if isinstance(content, list) else [content]
        lines = [ln for ln in lines if ln is not None]

        def build(sz: float) -> list[tuple[list[Run], int]]:
            out = []
            for i, ln in enumerate(lines):
                head = i == 0
                out.append((self.runs(ln, sz if head else sz * 0.8, fg, bold and head, font), 0))
            return out

        inner_w, inner_h = w - 0.2, h - 0.12
        if shape in ("ellipse", "diamond", "hexagon"):
            inner_w *= 0.72
        fitted = self.fit_size([p for p, _ in build(size)], inner_w, inner_h, min_size, size, spacing=2)
        if (
            fitted == min_size
            and self.fit_size([p for p, _ in build(size)], inner_w, inner_h, 1, min_size, 2) < min_size
        ):
            self.warn(f"box text does not fit at {min_size}pt: {str(lines[0])[:40]!r}")
        if lines:
            self._fill_frame(sh.text_frame, build(fitted), align, anchor, False, 2, margin=0.1)
        return Rect(x, y, w, h)

    def chip(self, x: float, y: float, label: str, color: Any, size: float = 14, w: float | None = None) -> Rect:
        """A small monospace pill, e.g. a label name or status."""
        w = w or text_width(label, size, self.theme.mono) + 0.45
        return self.box(x, y, w, size / 72 * 2.1, label, color, size=size, shape="pill", font=self.theme.mono)

    # ----- lines -----

    def arrow(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: Any = "muted",
        width: float = 2.25,
        head: str = "end",
        dash: bool = False,
        label: str | None = None,
        label_pos: str | None = None,
        label_size: float = 12,
    ) -> Any:
        """A straight connector with arrowheads ('end', 'start', 'both' or 'none') and an optional label."""
        c = self.raw.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        c.line.color.rgb = self.c(color)
        c.line.width = Pt(width)
        if dash:
            c.line.dash_style = MSO_LINE.DASH
        ln = c.line._get_or_add_ln()
        if head in ("start", "both"):
            etree.SubElement(ln, qn("a:headEnd"), type="triangle", w="med", len="med")
        if head in ("end", "both"):
            etree.SubElement(ln, qn("a:tailEnd"), type="triangle", w="med", len="med")
        if label:
            self.edge_label(x1, y1, x2, y2, label, color, label_pos, label_size)
        return c

    def edge_label(
        self, x1: float, y1: float, x2: float, y2: float, label: str, color: Any, pos: str | None, size: float
    ) -> None:
        """Label an edge: above a horizontal line, beside a vertical one, on the middle of a diagonal."""
        lines = label.split("\n")
        lw = max(text_width(s, size, bold=True) for s in lines) + 0.2
        lh = size / 72 * LINE_HEIGHT * len(lines) + 0.1
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        horizontal, vertical = abs(y2 - y1) < 0.05, abs(x2 - x1) < 0.05
        pos = pos or ("above" if horizontal else "right" if vertical else "mid")
        fill = "bg" if pos == "mid" else None
        if horizontal and lw > abs(x2 - x1) + 0.4 and pos in ("above", "below"):
            self.warn(f"edge label {label!r} is wider than its arrow; shorten it or use label_pos")
        x, y = {
            "above": (mx - lw / 2, my - lh - 0.02),
            "below": (mx - lw / 2, my + 0.04),
            "right": (mx + 0.06, my - lh / 2),
            "left": (mx - lw - 0.06, my - lh / 2),
            "mid": (mx - lw / 2, my - lh / 2),
        }[pos]
        align = {"right": "left", "left": "right"}.get(pos, "center")
        self.text(x, y, lw, lh, lines, size, color, bold=True, align=align, spacing=0, fill=fill)

    def connect(self, a: Rect, b: Rect, offset: float = 0.0, **kw: Any) -> Any:
        """An arrow from box a's border to box b's border; kw as for arrow()."""
        return self.arrow(*endpoints(a, b, offset), **kw)

    def elbow(self, a: Rect, b: Rect, first: str = "h", **kw: Any) -> None:
        """Two-segment arrow: leave a horizontally ('h') or vertically ('v'), then turn into b."""
        label, pos = kw.pop("label", None), kw.pop("label_pos", None)
        head = kw.pop("head", "end")
        if first == "h":
            sx = a.right if b.cx > a.cx else a.x
            cx, cy = b.cx, a.cy
            ey = b.y if b.cy > a.cy else b.bottom
            self.arrow(sx, a.cy, cx, cy, head="start" if head in ("start", "both") else "none", **kw)
            self.arrow(cx, cy, cx, ey, head="end" if head in ("end", "both") else "none", **kw)
            if label:
                self.edge_label(sx, a.cy, cx, cy, label, kw.get("color", "muted"), pos, kw.get("label_size", 12))
        else:
            sy = a.bottom if b.cy > a.cy else a.y
            cx, cy = a.cx, b.cy
            ex = b.x if b.cx > a.cx else b.right
            self.arrow(a.cx, sy, cx, cy, head="start" if head in ("start", "both") else "none", **kw)
            self.arrow(cx, cy, ex, cy, head="end" if head in ("end", "both") else "none", **kw)
            if label:
                self.edge_label(cx, cy, ex, cy, label, kw.get("color", "muted"), pos, kw.get("label_size", 12))

    # ----- tables, images, code -----

    def table(
        self,
        x: float,
        y: float,
        w: float,
        rows: Sequence[Sequence[Any]],
        col_widths: Sequence[float] | None = None,
        size: float = 16,
        header: bool = True,
        row_h: float | None = None,
    ) -> Any:
        """A table with an ink header row, banded body and a muted bold first column."""
        ncols = max(len(r) for r in rows)
        widths, heights = self.table_layout(rows, w, col_widths, size, row_h)
        shape = self.raw.shapes.add_table(len(rows), ncols, Inches(x), Inches(y), Inches(w), Inches(sum(heights)))
        tbl = shape.table
        for i, cw in enumerate(widths):
            tbl.columns[i].width = Inches(cw)
        for r, row in enumerate(rows):
            tbl.rows[r].height = Inches(heights[r])
            for ci in range(ncols):
                self._cell(tbl.cell(r, ci), row[ci] if ci < len(row) else "", r, ci, size, header)
        if y + sum(heights) > CONTENT_BOTTOM + 0.1:
            self.warn(f"table runs off the slide ({y + sum(heights):.2f}in); fewer rows or smaller size")
        return shape

    def table_layout(
        self,
        rows: Sequence[Sequence[Any]],
        w: float,
        col_widths: Sequence[float] | None,
        size: float,
        row_h: float | None = None,
    ) -> tuple[list[float], list[float]]:
        """Column widths and row heights (inches) for a table of total width w at a font size."""
        ncols = max(len(r) for r in rows)
        rel = list(col_widths or [1] * ncols)
        if len(rel) != ncols:
            raise ValueError(f"table has {ncols} columns but {len(rel)} widths")
        widths = [w * v / sum(rel) for v in rel]
        row_h = row_h or size / 72 * 2.0
        heights = []
        for r in rows:
            cells = [self.runs(str(v), size, "ink", True, None) for v in r]
            heights.append(max(row_h, *(paragraph_height(c, widths[i] - 0.3) + 0.2 for i, c in enumerate(cells))))
        return widths, heights

    def _cell(self, cell: Any, value: Any, r: int, ci: int, size: float, header: bool) -> None:
        is_head = header and r == 0
        cell.fill.solid()
        cell.fill.fore_color.rgb = self.c("ink" if is_head else ("panel" if r % 2 else "bg"))
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = cell.margin_right = Inches(0.12)
        color = "on_accent" if is_head else ("muted" if ci == 0 else "ink")
        runs = self.runs(str(value), size, color, is_head or ci == 0, None)
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        for run in runs:
            rr = p.add_run()
            rr.text = run.text
            rr.font.size = Pt(run.size)
            rr.font.bold = run.bold
            rr.font.name = run.font
            rr.font.color.rgb = self.c(run.color)
            if run.link:
                rr.hyperlink.address = run.link

    def image(self, path: str | Path, x: float, y: float, w: float, h: float, border: bool = True) -> Rect:
        """A picture scaled to fit w x h, centred horizontally, top-aligned."""
        path = Path(path)
        if not path.exists():
            self.warn(f"image not found: {path}")
            return self.box(x, y, w, h, ["image missing", path.name], "line", fg="muted")
        if Image is None:
            raise RuntimeError("Pillow is required for images")
        with Image.open(path) as im:
            iw, ih = im.size
        scale = min(w / iw, h / ih)
        pw, ph = iw * scale, ih * scale
        pic = self.raw.shapes.add_picture(str(path), Inches(x + (w - pw) / 2), Inches(y), Inches(pw), Inches(ph))
        if border:
            pic.line.color.rgb = self.c("line")
            pic.line.width = Pt(0.75)
        return Rect(x + (w - pw) / 2, y, pw, ph)

    def code(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        source: str,
        lang: str | None = None,
        highlight: Iterable[int] = (),
        header: str | None = None,
        max_size: float = 16,
        min_size: float = 9,
        shrink: bool = True,
    ) -> float:
        """A monospace panel (dark by default) with syntax colours for json/shell and highlighted lines.

        highlight: 1-based line numbers. Shrinks the font to fit; below min_size it truncates long
        lines and drops trailing lines, and warns. shrink=True fits the panel height to short code.
        Returns the font size used.
        """
        lines = source.expandtabs(4).rstrip("\n").split("\n")
        bg = self.c("code_bg")
        dark = luminance(bg) < 128
        top = y + (0.5 if header else 0.15)
        inner_w, inner_h = w - 0.4, y + h - top - 0.15
        longest = max((len(s) for s in lines), default=1) or 1
        size = min(max_size, inner_w * 72 / (0.6 * longest), inner_h * 72 / (LINE_HEIGHT * len(lines)))
        size = float(int(size * 2) / 2)
        if shrink and size >= max_size:  # short snippet: shrink the panel to the code
            inner_h = len(lines) * max_size * LINE_HEIGHT / 72 + 0.1
            h = top - y + inner_h + 0.15
        self.panel(x, y, w, h, bg, None if dark else "line")
        if header:
            self.text(x + 0.2, y + 0.1, w - 0.4, 0.4, header, 13, "muted" if not dark else "line", font=self.theme.mono)
            sep = self.rect(x, top - 0.04, w, 0.015, blend(bg, self.c("line"), 0.25 if dark else 1))
            sep.line.fill.background()
        if size < min_size:
            size = min_size
            max_chars = int(inner_w * 72 / (0.6 * size))
            max_lines = int(inner_h * 72 / (LINE_HEIGHT * size))
            if longest > max_chars:
                self.warn(f"code lines cut at {max_chars} chars; reformat or narrow the snippet")
                lines = [s if len(s) <= max_chars else s[: max_chars - 1] + "…" for s in lines]
            if len(lines) > max_lines:
                self.warn(f"code cut from {len(lines)} to {max_lines} lines; use `lines:` to pick a range")
                lines = [*lines[: max_lines - 1], "…"]
        lh = size * LINE_HEIGHT / 72
        hl_color = blend(bg, self.accent, 0.35) if dark else tint(self.accent, 0.82)
        for n in sorted(set(highlight)):
            if 1 <= n <= len(lines):
                band = self.rect(x + 0.06, top + 0.05 + (n - 1) * lh, w - 0.12, lh, hl_color)
                band.line.fill.background()
        tb = self.raw.shapes.add_textbox(Inches(x + 0.2), Inches(top), Inches(inner_w), Inches(inner_h + 0.1))
        tf = tb.text_frame
        tf.word_wrap = False
        tf.margin_left = tf.margin_right = 0
        tf.margin_top = Inches(0.05)
        tf.margin_bottom = 0
        palette = code_palette(dark)
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.line_spacing = Pt(size * LINE_HEIGHT)
            for text, kind in tokenize(line, lang):
                r = p.add_run()
                r.text = text
                r.font.size = Pt(size)
                r.font.name = self.theme.mono
                r.font.bold = kind in ("prompt", "key", "cmd")
                default = self.theme.code_fg if dark else palette["text"]
                r.font.color.rgb = RGBColor.from_string((palette.get(kind) or default).upper())
        return size


def code_palette(dark: bool) -> dict[str, str]:
    """Token colours for dark or light code panels."""
    if dark:
        return {
            "key": "93C5FD",
            "str": "86EFAC",
            "num": "FCD34D",
            "kw": "C4B5FD",
            "prompt": "FBBF24",
            "comment": "94A3B8",
            "cmd": "FFFFFF",
        }
    return {
        "key": "1D4ED8",
        "str": "047857",
        "num": "B45309",
        "kw": "6D28D9",
        "prompt": "B45309",
        "comment": "64748B",
        "text": "0F172A",
        "cmd": "0F172A",
    }


JSON_TOKENS = re.compile(
    r'(?P<key>"(?:[^"\\]|\\.)*"(?=\s*:))|(?P<str>"(?:[^"\\]|\\.)*")|(?P<num>-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)'
    r"|(?P<kw>\b(?:true|false|null)\b)"
)
YAML_TOKENS = re.compile(r"^(?P<key>\s*-?\s*[\w./-]+:)|(?P<comment>#.*$)|(?P<kw>\b(?:true|false|null)\b)")


def tokenize(line: str, lang: str | None) -> list[tuple[str, str | None]]:
    """Split a code line into (text, kind) for colouring. Kinds: key, str, num, kw, prompt, comment."""
    if not line:
        return [(" ", None)]
    lang = (lang or "").lower()
    if lang in ("shell", "bash", "sh", "console", "terminal"):
        m = re.match(r"^(\s*[$>] )(.*)$", line)
        if m:
            return [(m[1], "prompt"), (m[2], "cmd")]
        return [(line, "comment" if line.lstrip().startswith("#") else None)]
    pattern = JSON_TOKENS if lang == "json" else YAML_TOKENS if lang in ("yaml", "yml") else None
    if pattern is None:
        return [(line, None)]
    out: list[tuple[str, str | None]] = []
    pos = 0
    for m in pattern.finditer(line):
        if m.start() > pos:
            out.append((line[pos : m.start()], None))
        out.append((m.group(), m.lastgroup))
        pos = m.end()
    if pos < len(line):
        out.append((line[pos:], None))
    return out


def fade(slide: Any) -> None:
    """Fade slide transition: <p:transition spd="med"><p:fade/></p:transition> after clrMapOvr."""
    tr = etree.SubElement(slide._element, qn("p:transition"), spd="med")
    etree.SubElement(tr, qn("p:fade"))
