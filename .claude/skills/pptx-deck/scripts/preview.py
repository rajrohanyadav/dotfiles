"""Rough PNG preview of a .pptx, to catch overflow and collisions without PowerPoint.

    $PY -I preview.py deck.pptx [-o preview/] [--sheet] [--dpi 100] [--strict]

Draws fills, outlines, lines with arrowheads, pictures, tables and wrapped text (alignment,
anchors, bullets, exact line spacing). Not a faithful renderer: fonts and wrapping are close to
PowerPoint's, not identical. Reports text that overflows its frame, text that collides with other
text, and shapes that leave the slide. --sheet also writes sheet.png with every slide.
"""

from __future__ import annotations

import argparse
import io
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from deckkit import LINE_HEIGHT, Run, is_mono, pil_font, text_width, wrap_runs
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn

EMU_PER_IN = 914400


def inch(v: int | None) -> float:
    return (v or 0) / EMU_PER_IN


@dataclass
class Report:
    issues: list[str] = field(default_factory=list)

    def add(self, slide: int, msg: str) -> None:
        self.issues.append(f"slide {slide}: {msg}")


class Painter:
    """Draws one slide at a DPI and tracks the ink box of every text frame."""

    def __init__(self, size: tuple[int, int], dpi: int, bg: tuple[int, int, int]) -> None:
        self.dpi = dpi
        self.im = Image.new("RGB", size, bg)
        self.d = ImageDraw.Draw(self.im)
        self.text_boxes: list[tuple[tuple[float, float, float, float], str]] = []

    def px(self, inches: float) -> int:
        return round(inches * self.dpi)

    def box_px(self, b: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        return self.px(b[0]), self.px(b[1]), self.px(b[2]), self.px(b[3])


def solid(fmt: Any) -> tuple[int, int, int] | None:
    """Fill or line colour when it is an explicit solid RGB, else None."""
    try:
        if fmt.type == 1 and fmt.fore_color.type is not None:
            return tuple(fmt.fore_color.rgb)
    except (AttributeError, TypeError):
        pass
    return None


def line_color(shape: Any) -> tuple[int, int, int] | None:
    try:
        return solid(shape.line.fill)
    except (AttributeError, TypeError):
        return None


def frame_runs(p: Any) -> list[Run]:
    runs = []
    for r in p.runs:
        size = r.font.size.pt if r.font.size else 18
        try:
            col = tuple(r.font.color.rgb) if r.font.color and r.font.color.type is not None else (0, 0, 0)
        except AttributeError:
            col = (0, 0, 0)
        runs.append(Run(r.text, size, bool(r.font.bold), r.font.name or "Arial", col))
    return runs


def para_props(p: Any, size: float) -> tuple[float, float, float, str | None]:
    """Left margin, first-line indent, line height (inches) and bullet char of a paragraph."""
    ppr = p._p.pPr
    mar = inch(int(ppr.get("marL", 0))) if ppr is not None else 0.0
    ind = inch(int(ppr.get("indent", 0))) if ppr is not None else 0.0
    bu = ppr.find(qn("a:buChar")) if ppr is not None else None
    lh = size * LINE_HEIGHT / 72
    if isinstance(p.line_spacing, float):
        lh *= p.line_spacing
    elif p.line_spacing is not None:  # a Length: exact spacing
        lh = inch(int(p.line_spacing))
    return mar, ind, lh, bu.get("char") if bu is not None else None


def layout_frame(tf: Any, x0: float, y0: float, x1: float, y1: float) -> tuple[list[Any], float]:
    """Positioned words [(x, y, Run)] and total text height for a text frame in a box (inches)."""
    ml, mr = inch(tf.margin_left), inch(tf.margin_right)
    mt, mb = inch(tf.margin_top), inch(tf.margin_bottom)
    width = x1 - x0 - ml - mr
    placed, y = [], 0.0
    paras = list(tf.paragraphs)
    for i, p in enumerate(paras):
        runs = frame_runs(p)
        if not runs or not "".join(r.text for r in runs).strip():
            y += (runs[0].size if runs else 12) * LINE_HEIGHT / 72
            continue
        size = max(r.size for r in runs)
        mar, ind, lh, bullet = para_props(p, size)
        lines = wrap_runs(runs, width - mar if tf.word_wrap is not False else 1e9)
        align = p.alignment
        for li, line in enumerate(lines):
            if not line:
                continue
            last_x, last = line[-1]
            lw = last_x + text_width(last.text.rstrip(), last.size, last.font, last.bold)
            free = width - mar - lw
            dx = free / 2 if align == PP_ALIGN.CENTER else free if align == PP_ALIGN.RIGHT else 0.0
            if li == 0 and bullet:
                placed.append((mar + ind, y, Run(bullet, size, False, "Arial", runs[0].color)))
            placed.extend((mar + dx + wx, y, w) for wx, w in line)
            y += lh
        if i < len(paras) - 1 and p.space_after is not None:
            y += inch(int(p.space_after))
    anchor = tf.vertical_anchor
    if anchor is None:
        anchor = MSO_ANCHOR.TOP
    avail = y1 - y0 - mt - mb
    oy = (avail - y) / 2 if anchor == MSO_ANCHOR.MIDDLE else (avail - y) if anchor == MSO_ANCHOR.BOTTOM else 0.0
    return [(x0 + ml + x, y0 + mt + oy + yy, r) for x, yy, r in placed], y + mt + mb


def merge_words(words: list[Any]) -> list[Any]:
    """Join same-style words on a line into one string, so small-size hinting doesn't widen gaps."""
    out: list[Any] = []
    for x, y, r in words:
        if out:
            px_, py, pr = out[-1]
            same = (pr.size, pr.bold, pr.font, tuple(pr.color)) == (r.size, r.bold, r.font, tuple(r.color))
            adjacent = abs(px_ + text_width(pr.text, pr.size, pr.font, pr.bold) - x) < 0.01
            if same and adjacent and abs(py - y) < 1e-6:
                out[-1] = (px_, py, Run(pr.text + r.text, r.size, r.bold, r.font, r.color))
                continue
        out.append((x, y, r))
    return out


def draw_text(pt: Painter, tf: Any, box: tuple[float, float, float, float]) -> tuple[bool, tuple | None]:
    """Draw a frame's text; returns (overflows, ink box in inches)."""
    words, height = layout_frame(tf, *box)
    ink = None
    for x, y, r in merge_words(words):
        f = pil_font(is_mono(r.font), r.bold, max(int(r.size * pt.dpi / 72), 4))
        # PowerPoint puts the glyphs roughly 0.1 em below the line top
        pt.d.text((pt.px(x), pt.px(y + r.size * 0.1 / 72)), r.text, font=f, fill=tuple(r.color))
        if r.text.strip():
            w = text_width(r.text.rstrip(), r.size, r.font, r.bold)
            b = (x, y, x + w, y + r.size * LINE_HEIGHT / 72)
            ink = b if ink is None else (min(ink[0], b[0]), min(ink[1], b[1]), max(ink[2], b[2]), max(ink[3], b[3]))
    return height > box[3] - box[1] + 0.06, ink


def arrowhead(pt: Painter, x1: float, y1: float, x2: float, y2: float, color: tuple, width: float) -> None:
    """Triangle at (x2, y2) pointing away from (x1, y1)."""
    ang = math.atan2(y2 - y1, x2 - x1)
    size = 0.06 + width / 72 * 2.2
    pts = [(x2, y2)]
    for da in (2.7, -2.7):
        pts.append((x2 + size * math.cos(ang + da), y2 + size * math.sin(ang + da)))
    pt.d.polygon([(pt.px(a), pt.px(b)) for a, b in pts], fill=color)


def draw_connector(pt: Painter, sh: Any) -> None:
    x1, y1, x2, y2 = inch(sh.begin_x), inch(sh.begin_y), inch(sh.end_x), inch(sh.end_y)
    color = line_color(sh) or (80, 80, 80)
    width = sh.line.width.pt if sh.line.width else 1.0
    ln = sh._element.spPr.find(qn("a:ln"))
    dashed = ln is not None and ln.find(qn("a:prstDash")) is not None
    w = max(int(width * pt.dpi / 72), 1)
    if dashed:
        n = max(int(math.hypot(x2 - x1, y2 - y1) / 0.08), 1)
        for k in range(0, n, 2):
            a, b = k / n, min((k + 1) / n, 1)
            pt.d.line(
                (
                    pt.px(x1 + (x2 - x1) * a),
                    pt.px(y1 + (y2 - y1) * a),
                    pt.px(x1 + (x2 - x1) * b),
                    pt.px(y1 + (y2 - y1) * b),
                ),
                fill=color,
                width=w,
            )
    else:
        pt.d.line((pt.px(x1), pt.px(y1), pt.px(x2), pt.px(y2)), fill=color, width=w)
    if ln is not None and ln.find(qn("a:tailEnd")) is not None:
        arrowhead(pt, x1, y1, x2, y2, color, width)
    if ln is not None and ln.find(qn("a:headEnd")) is not None:
        arrowhead(pt, x2, y2, x1, y1, color, width)


def draw_table(pt: Painter, sh: Any, box: tuple[float, float, float, float]) -> list[Any]:
    t = sh.table
    inks, yy = [], box[1]
    for row in t.rows:
        xx = box[0]
        rh = inch(row.height)
        for ci, cell in enumerate(row.cells):
            cw = inch(t.columns[ci].width)
            cb = (xx, yy, xx + cw, yy + rh)
            pt.d.rectangle(pt.box_px(cb), fill=solid(cell.fill) or (255, 255, 255), outline=(210, 214, 220))
            over, _ = draw_text(pt, cell.text_frame, cb)
            if over:
                inks.append(("table cell", cell.text_frame.text[:40]))
            xx += cw
        yy += rh
    return inks


def draw_shape(pt: Painter, sh: Any, box: tuple[float, float, float, float]) -> None:
    fill = solid(sh.fill)
    outline = line_color(sh)
    name = sh.auto_shape_type if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE else None
    b = pt.box_px(box)
    lw = max(int((sh.line.width.pt if sh.line.width else 1.5) * pt.dpi / 72), 1) if outline else 0
    kind = str(name or "")
    if "OVAL" in kind:
        pt.d.ellipse(b, fill=fill, outline=outline, width=lw)
    elif "ROUNDED" in kind:
        adj = sh.adjustments[0] if len(sh.adjustments) else 0.16
        r = int(min(b[2] - b[0], b[3] - b[1]) * adj)
        pt.d.rounded_rectangle(b, radius=max(r, 0), fill=fill, outline=outline, width=lw)
    elif "DIAMOND" in kind:
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        pt.d.polygon([(cx, b[1]), (b[2], cy), (cx, b[3]), (b[0], cy)], fill=fill, outline=outline)
    else:
        pt.d.rectangle(b, fill=fill, outline=outline, width=lw)


def overlaps(a: tuple, b: tuple, pad: float = 0.02) -> bool:
    return a[0] < b[2] - pad and b[0] < a[2] - pad and a[1] < b[3] - pad and b[1] < a[3] - pad


def render_slide(slide: Any, n: int, size: tuple[float, float], dpi: int, report: Report) -> Image.Image:
    bg = solid(slide.background.fill) or (255, 255, 255)
    pt = Painter((round(size[0] * dpi), round(size[1] * dpi)), dpi, bg)
    for sh in slide.shapes:
        box = (inch(sh.left), inch(sh.top), inch(sh.left) + inch(sh.width), inch(sh.top) + inch(sh.height))
        if sh.shape_type != MSO_SHAPE_TYPE.LINE and (
            box[2] > size[0] + 0.02 or box[3] > size[1] + 0.02 or box[0] < -0.02 or box[1] < -0.02
        ):
            report.add(n, f"shape leaves the slide: {getattr(sh, 'name', '')} at {tuple(round(v, 2) for v in box)}")
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            pic = Image.open(io.BytesIO(sh.image.blob)).convert("RGB")
            b = pt.box_px(box)
            pt.im.paste(pic.resize((max(b[2] - b[0], 1), max(b[3] - b[1], 1))), b[:2])
            continue
        if sh.__class__.__name__ == "Connector":
            draw_connector(pt, sh)
            continue
        if getattr(sh, "has_table", False):
            for _, text in draw_table(pt, sh, box):
                report.add(n, f"table cell overflows: {text!r}")
            continue
        if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE or solid(sh.fill):
            draw_shape(pt, sh, box)
        if sh.has_text_frame and sh.text_frame.text.strip():
            over, ink = draw_text(pt, sh.text_frame, box)
            label = sh.text_frame.text.strip().replace("\n", " / ")[:50]
            if over:
                report.add(n, f"text overflows its frame: {label!r}")
                pt.d.rectangle(pt.box_px(box), outline=(255, 0, 0), width=3)
            if ink:
                pt.text_boxes.append((ink, label))
    collisions(pt, n, report)
    return pt.im


def collisions(pt: Painter, n: int, report: Report) -> None:
    boxes = pt.text_boxes
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if overlaps(boxes[i][0], boxes[j][0]):
                report.add(n, f"text collides: {boxes[i][1]!r} and {boxes[j][1]!r}")
                for b, _ in (boxes[i], boxes[j]):
                    pt.d.rectangle(pt.box_px(b), outline=(255, 0, 255), width=2)


def contact_sheet(images: list[Image.Image], out: Path, cols: int = 3, thumb_w: int = 640) -> None:
    th = round(thumb_w * images[0].height / images[0].width)
    rows = -(-len(images) // cols)
    gap = 16
    sheet = Image.new("RGB", (cols * (thumb_w + gap) + gap, rows * (th + gap + 22) + gap), (226, 232, 240))
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(images):
        x, y = gap + (i % cols) * (thumb_w + gap), gap + (i // cols) * (th + gap + 22)
        d.text((x, y), f"{i + 1}", font=pil_font(False, True, 16), fill=(15, 23, 42))
        sheet.paste(im.resize((thumb_w, th)), (x, y + 22))
    sheet.save(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pptx", type=Path)
    ap.add_argument("-o", "--out", type=Path, help="output directory (default: preview/ next to the deck)")
    ap.add_argument("--dpi", type=int, default=100)
    ap.add_argument("--sheet", action="store_true", help="also write sheet.png with all slides")
    ap.add_argument("--only", type=int, nargs="*", help="slide numbers to render")
    ap.add_argument("--strict", action="store_true", help="exit 1 when issues are found")
    args = ap.parse_args(argv)
    out = args.out or args.pptx.parent / "preview"
    out.mkdir(parents=True, exist_ok=True)
    prs = Presentation(str(args.pptx))
    size = (inch(prs.slide_width), inch(prs.slide_height))
    report, images = Report(), []
    for n, slide in enumerate(prs.slides, 1):
        if args.only and n not in args.only:
            continue
        im = render_slide(slide, n, size, args.dpi, report)
        im.save(out / f"slide-{n:02d}.png")
        images.append(im)
        if not slide.has_notes_slide or not slide.notes_slide.notes_text_frame.text.strip():
            report.add(n, "no speaker notes")
    if args.sheet and images:
        contact_sheet(images, out / "sheet.png")
    print(f"{len(images)} slides previewed in {out}" + (f" (+ {out / 'sheet.png'})" if args.sheet else ""))
    for issue in report.issues:
        print(f"  {issue}")
    return 1 if args.strict and report.issues else 0


if __name__ == "__main__":
    sys.exit(main())
