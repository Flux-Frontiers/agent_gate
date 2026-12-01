#!/usr/bin/env python3
"""Draw the agent-gate logo in Art Techno and write every size the repo uses.

The mark is the checkpoint: a tool call's trace enters the gate die and leaves
by one of three exits. The top exit ends in a copper bar (deny), the bottom in
a mint diamond (ask), and the middle runs on to a pad (no answer, so Claude
Code's own permission flow decides). No exit means allow, because the hook
never answers allow. The palette, drawing helpers and outlined lettering come
from the Art Techno brand build, so the SVGs render the same everywhere.

Usage::

    python scripts/build_logo.py

Needs ``fonttools`` and Pillow, Google Chrome for the PNG renders, and a clone
of https://github.com/Flux-Frontiers/art_techno beside this repo. Set ``CHROME``
to the browser binary if it is not at the default macOS path.

Writes:

- ``assets/agent_gate_logo.svg`` and ``assets/agent_gate_logo.png``: the
  square mark (1024 px PNG)
- ``assets/agent_gate_icon.svg``: the mark reduced for 64 px and below
- ``assets/agent_gate_banner.svg`` and ``assets/agent_gate_banner.png``
- ``assets/agent_gate_logo_paper.{svg,png}`` and
  ``assets/agent_gate_banner_paper.{svg,png}``: the mark and banner in the
  paper inks, for light-mode pages
- ``docs/assets/logo.png`` and ``docs/assets/favicon.png``: the docs site's
  header logo and favicon, from the icon
"""

import importlib.util
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
AT_BUILD = ROOT.parent / "art_techno" / "docs" / "brand" / "build.py"

_spec = importlib.util.spec_from_file_location("at_build", AT_BUILD)
at = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(at)

f, line, pad, diamond, clipped_rect = at.f, at.line, at.pad, at.diamond, at.clipped_rect
OBSIDIAN, PANEL, COPPER, GOLD, GREEN, MINT, SILK = (
    at.OBSIDIAN,
    at.PANEL,
    at.COPPER,
    at.GOLD,
    at.GREEN,
    at.MINT,
    at.SILK,
)

NAME = "AGENT GATE"
PART = "DENY . ASK . NEVER ALLOW"


def rect(
    x: float, y: float, w: float, h: float, fill: str, stroke: str = "", width: float = 0
) -> str:
    s = f' stroke="{stroke}" stroke-width="{f(width)}"' if stroke else ""
    return f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" fill="{fill}"{s}/>'


def die(x: float, y: float, s: float, core: str) -> str:
    """A square green die in a gold line, centered on ``x, y``.

    :param x: Center x.
    :param y: Center y.
    :param s: Side length.
    :param core: Color of the square at its center.
    """
    return rect(x - s / 2, y - s / 2, s, s, GREEN, GOLD, s / 9) + rect(
        x - s / 6, y - s / 6, s / 3, s / 3, core
    )


def node(x: float, y: float, r: float) -> str:
    """A trace end: a gold pad with a green core."""
    return pad(x, y, r, GOLD) + pad(x, y, r * 0.44, GREEN)


def bar(x: float, y: float, h: float, width: float) -> str:
    """A copper bar across a trace: the call ends here (deny)."""
    return line([(x, y - h / 2), (x, y + h / 2)], COPPER, width)


def checkpoint() -> str:
    """The checkpoint on a 512 field: one call in, three exits out of the gate die."""
    gx, gy = 236, 214
    out = [line([(60, gy), (gx - 40, gy)], GOLD, 6), node(60, gy, 12)]
    out.append(line([(gx, gy), (440, gy)], GOLD, 5) + node(446, gy, 11))
    for dy in (-80, 80):
        pts = [
            (gx, gy + dy / 4),
            (300, gy + dy / 4),
            (300 + abs(dy) * 0.6, gy + dy),
            (430, gy + dy),
        ]
        out.append(line(pts, GOLD, 5))
    out.append(bar(434, gy - 80, 40, 8))
    out.append(diamond(442, gy + 80, 16, MINT))
    out.append(die(gx, gy, 80, COPPER))
    return "".join(out)


def checkpoint_small() -> str:
    """The checkpoint reduced for 64 px and below: the die and its three exits."""
    out = [line([(4, 32), (16, 32)], GOLD, 2.4)]
    out.append(line([(24, 32), (56, 32)], GOLD, 2.2) + pad(56, 32, 2.6, GOLD))
    for dy in (-14, 14):
        out.append(
            line([(24, 32 + dy / 4), (32, 32 + dy / 4), (38, 32 + dy), (52, 32 + dy)], GOLD, 2.2)
        )
    out.append(line([(54, 13), (54, 23)], COPPER, 3))
    out.append(diamond(55, 46, 4, MINT))
    out.append(die(22, 32, 15, COPPER))
    return "".join(out)


def border(w: float, h: float, inset: float, c: float, heavy: float) -> str:
    """Double frame with 45-degree corners and a green diamond at each corner.

    :param w: Canvas width.
    :param h: Canvas height.
    :param inset: Distance of the heavy line from the canvas edge.
    :param c: Corner cut of the heavy line.
    :param heavy: Stroke width of the heavy line.
    """
    out = [
        f'<path d="{clipped_rect(inset, inset, w - 2 * inset, h - 2 * inset, c)}" fill="none" stroke="{GOLD}" stroke-width="{f(heavy)}"/>',
        f'<path d="{clipped_rect(inset * 1.9, inset * 1.9, w - 3.8 * inset, h - 3.8 * inset, c * 0.75)}" fill="none" stroke="{GOLD}" stroke-width="{f(heavy * 0.4)}" stroke-opacity=".6"/>',
    ]
    d = inset * 1.45 + c * 0.4375
    for cx, cy in ((d, d), (w - d, d), (d, h - d), (w - d, h - d)):
        out.append(diamond(cx, cy, inset * 0.5, GREEN))
    return "".join(out)


def role(name: str, body: str, on: bool) -> str:
    """Mark ``body`` as the frame, name or part line for ``at.paper``.

    :param name: ``frame``, ``name`` or ``part``.
    :param body: The SVG elements of that role.
    :param on: Wrap only when drawing for paper, so the obsidian files keep
        their bytes.
    """
    return f'<g data-role="{name}">{body}</g>' if on else body


def svg(w: int, h: int, title: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f"<title>{title}</title>"
        f'<rect width="{w}" height="{h}" fill="{OBSIDIAN}"/>{body}</svg>\n'
    )


def mark(display, mono, paper: bool = False) -> str:
    """512 square mark: the checkpoint, the name and the part line beneath.

    :param paper: Draw it in the paper inks.
    """
    body = role("frame", border(512, 512, 10, 26, 5), paper) + checkpoint()
    size = min(40, 40 * 400 / display.width(NAME, 40, 0.2))
    body += role("name", display.path(NAME, 256, 430, size, 0.2, "middle", GOLD), paper)
    body += role("part", mono.path(PART, 256, 462, 13.5, 0.3, "middle", MINT), paper)
    out = svg(512, 512, "agent-gate mark, Art Techno", body)
    return at.paper(out) if paper else out


def icon() -> str:
    """64 icon: the reduced checkpoint in one heavy frame, no lettering."""
    body = f'<path d="{clipped_rect(2.5, 2.5, 59, 59, 7.5)}" fill="none" stroke="{GOLD}" stroke-width="3"/>'
    return svg(64, 64, "agent-gate icon, Art Techno", body + checkpoint_small())


def banner(display, mono, paper: bool = False) -> str:
    """1280 x 320 banner: the checkpoint left, the name and part line right.

    The name is set as large as the room right of the checkpoint allows, and
    the pair is centered on the banner's height.

    :param paper: Draw it in the paper inks.
    """
    s = 0.78
    body = role("frame", border(1280, 320, 10, 18, 3), paper)
    body += f'<g transform="translate({f(230 - 256 * s)} {f(160 - 214 * s)}) scale({s})">{checkpoint()}</g>'
    cx, room, gap = 820, 760, 34
    size = min(120, 120 * room / display.width(NAME, 120, 0.2))
    part = min(26, 26 * room / mono.width(PART, 26, 0.3))
    cap = display.cap * size / display.upm
    pcap = mono.cap * part / mono.upm
    base = (320 - (cap + gap + pcap)) / 2 + cap
    body += role("name", display.path(NAME, cx, base, size, 0.2, "middle", GOLD), paper)
    body += role("part", mono.path(PART, cx, base + gap + pcap, part, 0.3, "middle", MINT), paper)
    out = svg(1280, 320, "agent-gate banner, Art Techno", body)
    return at.paper(out) if paper else out


def render(src: Path, out: Path, w: int, h: int) -> None:
    """Render the SVG ``src`` to ``out`` at ``w`` x ``h`` px with headless Chrome.

    :param src: SVG file; its ``width`` attribute sets the CSS width.
    :param out: PNG to write.
    :param w: Output width in px.
    :param h: Output height in px.
    """
    svg_w = int(src.read_text().split('width="', 1)[1].split('"', 1)[0])
    subprocess.run(
        [
            at.CHROME,
            "--headless",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={svg_w},{svg_w * h // w}",
            f"--force-device-scale-factor={w / svg_w}",
            f"--screenshot={out}",
            src.as_uri(),
        ],
        check=True,
        capture_output=True,
    )


def resized(master: Path, dest: Path, px: int) -> None:
    Image.open(master).convert("RGB").resize((px, px), Image.LANCZOS).save(dest, optimize=True)


def main() -> None:
    at.fetch_fonts()
    display = at.Face(at.CACHE / "JosefinSans.ttf", weight=600)
    mono = at.Face(at.CACHE / "IBMPlexMono-Medium.ttf")

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    mark_svg = assets / "agent_gate_logo.svg"
    icon_svg = assets / "agent_gate_icon.svg"
    banner_svg = assets / "agent_gate_banner.svg"
    mark_svg.write_text(mark(display, mono))
    icon_svg.write_text(icon())
    banner_svg.write_text(banner(display, mono))
    mark_paper = assets / "agent_gate_logo_paper.svg"
    banner_paper = assets / "agent_gate_banner_paper.svg"
    mark_paper.write_text(mark(display, mono, paper=True))
    banner_paper.write_text(banner(display, mono, paper=True))

    render(mark_svg, mark_svg.with_suffix(".png"), 1024, 1024)
    render(banner_svg, banner_svg.with_suffix(".png"), 2560, 640)
    render(mark_paper, mark_paper.with_suffix(".png"), 1024, 1024)
    render(banner_paper, banner_paper.with_suffix(".png"), 2560, 640)
    docs = ROOT / "docs" / "assets"
    docs.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        icon_png = Path(tmp) / "icon.png"
        render(icon_svg, icon_png, 1024, 1024)
        resized(icon_png, docs / "logo.png", 256)
        resized(icon_png, docs / "favicon.png", 32)


if __name__ == "__main__":
    main()
