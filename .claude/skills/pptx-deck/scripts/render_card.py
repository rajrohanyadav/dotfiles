"""Render a screenshot-like PNG card for an `image` slide.

    $PY -I render_card.py out.json -o card.png [--title "curl .../health"] [--lang json] [--light]
    $PY -I render_card.py issue.md -o card.png --md [--title "Issue #12"]   # needs Google Chrome

Code mode (default) draws a terminal-style window with Pillow: title bar, syntax colours for
json/yaml/shell, optional --highlight lines. Markdown mode renders a GitHub-style comment card
(headings, lists, tables, code, PASS/FAIL cells) with headless Chrome and crops it. Use a native
`code` slide instead when the text should stay editable; use a card when it should look like a
screenshot.
"""

from __future__ import annotations

import argparse
import contextlib
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from deckkit import code_palette, pil_font, tokenize
from PIL import Image, ImageChops, ImageDraw

CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
]


# ---------- code / terminal card (Pillow only) ----------


def code_card(
    source: str, lang: str | None, title: str | None, light: bool, highlight: set[int], size: int = 26
) -> Image.Image:
    lines = source.expandtabs(4).rstrip("\n").split("\n")
    font = pil_font(True, False, size)
    bold = pil_font(True, True, size)
    cw, lh = font.getlength("M"), int(size * 1.4)
    pad, bar = 28, 52 if title is not None else 0
    w = int(max(len(s) for s in lines) * cw) + 2 * pad
    h = bar + len(lines) * lh + 2 * pad
    bg, fg = ((255, 255, 255), (15, 23, 42)) if light else ((15, 23, 42), (226, 232, 240))
    im = Image.new("RGB", (max(w, 480), h), bg)
    d = ImageDraw.Draw(im)
    if title is not None:
        d.rectangle((0, 0, im.width, bar), fill=(241, 245, 249) if light else (30, 41, 59))
        for i, c in enumerate([(239, 68, 68), (245, 158, 11), (34, 197, 94)]):
            d.ellipse((20 + i * 26, 18, 36 + i * 26, 34), fill=c)
        d.text((110, 13), title, font=pil_font(False, False, 22), fill=(100, 116, 139))
    palette = code_palette(not light)
    for n, line in enumerate(lines, 1):
        y = bar + pad + (n - 1) * lh
        if n in highlight:
            d.rectangle((8, y - 4, im.width - 8, y + lh - 4), fill=(219, 234, 254) if light else (30, 58, 95))
        x = pad
        for text, kind in tokenize(line, lang):
            color = palette.get(kind) if kind else None
            f = bold if kind in ("key", "prompt", "cmd") else font
            rgb = tuple(int(color[k : k + 2], 16) for k in (0, 2, 4)) if color else fg
            d.text((x, y), text, font=f, fill=rgb)
            x += f.getlength(text)
    border = Image.new("RGB", (im.width + 2, im.height + 2), (203, 213, 225))
    border.paste(im, (1, 1))
    return border


# ---------- markdown card (headless Chrome) ----------


def inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<a>\1</a>", s)


def block(lines: list[str], i: int) -> tuple[str, int]:
    """Convert the markdown block starting at line i; returns (html, next index)."""
    ln = lines[i]
    if ln.startswith("```"):
        j = i + 1
        while j < len(lines) and not lines[j].startswith("```"):
            j += 1
        return "<pre>" + html.escape("\n".join(lines[i + 1 : j])) + "</pre>", j + 1
    if ln.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            rows.append([c.strip() for c in lines[i].strip("|").split("|")])
            i += 1
        cls = {"PASS": ' class="pass"', "FAIL": ' class="fail"'}
        body = "".join("<tr>" + "".join(f"<td{cls.get(c, '')}>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[2:])
        return "<table><tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr>" + body + "</table>", i
    if m := re.match(r"^(#{1,3}) (.*)", ln):
        n = len(m[1]) + 1
        return f"<h{n}>{inline(m[2])}</h{n}>", i + 1
    if re.match(r"^\s*(- |\d+\. )", ln):
        tag = "ol" if re.match(r"^\d+\. ", ln) else "ul"
        items = []
        while i < len(lines) and re.match(r"^\s*(- |\d+\. )", lines[i]):
            item = re.sub(r"^\s*(- |\d+\. )", "", lines[i])
            items.append(f"<li>{inline(item)}</li>")
            i += 1
        return f"<{tag}>{''.join(items)}</{tag}>", i
    para = []
    while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||- |\d+\. |```)", lines[i]):
        para.append(lines[i])
        i += 1
    return "<p>" + inline(" ".join(para)) + "</p>", max(i, i + (not para))


def markdown(text: str) -> str:
    """A small markdown subset: headings, lists, tables, fenced code, paragraphs."""
    lines = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip().split("\n")
    out, i = [], 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        h, i = block(lines, i)
        out.append(h)
    return "\n".join(out)


CSS = """
body{margin:0;padding:24px;background:#fff;font:15px/1.5 -apple-system,"Segoe UI",Helvetica,Arial,sans-serif;
color:#1f2328;width:960px}
.card{border:1px solid #d0d7de;border-radius:8px;overflow:hidden}
.head{background:#f6f8fa;border-bottom:1px solid #d0d7de;padding:10px 16px;font-size:14px;color:#59636e}
.head b{color:#1f2328} .body{padding:8px 20px 14px}
h2{font-size:18px;border-bottom:1px solid #d8dee4;padding-bottom:4px;margin:16px 0 8px} h3{font-size:16px}
code{font:13px ui-monospace,Menlo,monospace;background:#eff1f3;padding:2px 5px;border-radius:5px}
pre{font:13px ui-monospace,Menlo,monospace;background:#f6f8fa;padding:12px;border-radius:6px}
ul,ol{padding-left:26px} a{color:#0969da}
table{border-collapse:collapse;margin:8px 0} th,td{border:1px solid #d0d7de;padding:6px 14px;text-align:left}
th{background:#f6f8fa} td.pass{color:#1a7f37;font-weight:600} td.fail{color:#d1242f;font-weight:600}
"""


def chrome() -> str:
    for path in CHROME:
        if Path(path).exists():
            return path
    raise SystemExit("--md needs Google Chrome or Chromium; use code mode or a native slide instead")


def md_card(text: str, title: str | None, out: Path) -> None:
    head = f'<div class="head"><b>{html.escape(title)}</b></div>' if title else ""
    page = (
        f'<!doctype html><meta charset=utf-8><style>{CSS}</style><div class="card">{head}'
        f'<div class="body">{markdown(text)}</div></div>'
    )
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "card.html"
        src.write_text(page)
        subprocess.run(
            [
                chrome(),
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=2",
                f"--screenshot={out}",
                "--window-size=1010,2400",
                src.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
    im = Image.open(out).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox() or (0, 0, *im.size)
    pad = 24
    im.crop(
        (max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width), min(box[3] + pad, im.height))
    ).save(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path, help="text, code, JSON or markdown file ('-' for stdin)")
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--title", help="window or card title")
    ap.add_argument("--lang", help="json, yaml or shell (default: from the file extension)")
    ap.add_argument("--md", action="store_true", help="render markdown as a GitHub-style card (Chrome)")
    ap.add_argument("--light", action="store_true", help="light code window")
    ap.add_argument("--highlight", type=int, nargs="*", default=[], help="1-based lines to highlight")
    args = ap.parse_args(argv)
    text = sys.stdin.read() if str(args.src) == "-" else args.src.read_text()
    if args.md:
        md_card(text, args.title, args.out)
    else:
        lang = args.lang or {".json": "json", ".yaml": "yaml", ".yml": "yaml", ".sh": "shell"}.get(args.src.suffix)
        if lang == "json":
            with contextlib.suppress(json.JSONDecodeError):
                text = json.dumps(json.loads(text), indent=2)
        code_card(text, lang, args.title, args.light, set(args.highlight)).save(args.out)
    print(f"{args.out}: {Image.open(args.out).size[0]}x{Image.open(args.out).size[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
