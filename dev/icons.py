"""Harman's logo, drawn: the stove inside its ring of dashes, as SVG at every size it's shown, and Home Assistant's brand
icons rendered from it by Chromium.

    python3 dev/icons.py          # write them (docs/logo/*.svg, then the brand PNGs)
    python3 dev/icons.py check    # exit 1 where one isn't what would be drawn now

The ring is a gauge: dashes warm from ember to yellow up its left side to the one on top, and the rest are unlit. It
has fewer, bolder dashes the smaller it's drawn (always an odd number, so one sits on top), and below 24 px the stove
gives way to its flame alone, outlined and set on a hearth line in the stove's colour, which still reads at 16 px.
Each SVG holds every size's drawing and shows the one for the size it's drawn at (min-width media queries, as a
browser picks them for an image):

    docs/logo/stove-tab.svg     the small logo (callboard.toml's icon): light or dark as the page is
    docs/logo/stove-light.svg   the stove at every size (no flame-only design), for a light ground
    docs/logo/stove.svg         the same, for a dark ground

    brand/icon.png, icon@2x.png             stove-tab at 256 and 512 px, light, see-through
    brand/dark_icon.png, dark_icon@2x.png   the same, dark

The PNGs need Node and Playwright with its Chromium, as Dionysus's dev/icons.js does
(npm i -g playwright && npx playwright install chromium); this finds them at $(npm root -g). Run it after changing
anything below, then have the maintainer approve the look.
"""

from __future__ import annotations

import base64
import json
import math
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, "docs", "logo")
BRAND = os.path.join(ROOT, "custom_components", "harman_easytouch_resolver", "brand")

# The ring's lit dashes, ember to flame, and each ground's colours. Dark's embers and unlit dashes are brighter, to keep
# their contrast on a dark ground; "offs" is the unlit dash of the two smallest sizes, brighter again in the dark.
EMBERS = ["#7A3412", "#A2461A", "#C8581C", "#E36F17", "#F08E12", "#F5B301"]
LIGHT = {"stove": "#5E5650", "off": "#BDB5AE", "offs": "#BDB5AE", "flame": "#E2620B", "core": "#F5B301"}
DARK_EMBERS = ["#B0501E", "#CB611F", "#E07221", "#EF8622", "#F69C1C", "#FFC21A"]
DARK = {"stove": "#B9B0A8", "off": "#8C837C", "offs": "#A39A93", "flame": "#F07A1A", "core": "#FFC83D"}
# From which width (css px) each drawing shows, smallest first.
FROM = [0, 18, 24, 40, 80]


def n(v: float) -> str:
    """A coordinate, short: 21 not 21.0, two decimals at most."""
    return f"{round(v, 2):g}"


def arc(r: float, a0: float, a1: float) -> str:
    """The arc of radius r round the middle, from angle a0 to a1 (degrees clockwise from the top)."""
    def at(a: float) -> tuple[float, float]:
        return 32 + r * math.sin(math.radians(a)), 32 - r * math.cos(math.radians(a))
    (x0, y0), (x1, y1) = at(a0), at(a1)
    return f"M{n(x0)} {n(y0)}A{n(r)} {n(r)} 0 0 1 {n(x1)} {n(y1)}"


def ring(count: int, r: float, width: float, gap: float, lit: int, off: str = "off") -> str:
    """`count` dashes round 270 degrees (open at the bottom), `gap` degrees apart; the first `lit` warm through the
    embers, the rest unlit."""
    span = 270 / count
    dashes = []
    for i in range(count):
        cls = f"r{round(i * (len(EMBERS) - 1) / max(lit - 1, 1))}" if i < lit else off
        a = -135 + span * i + gap / 2
        dashes.append(f'<path class="{cls}" d="{arc(r, a, a + span - gap)}"/>')
    return f'<g fill="none" stroke-width="{n(width)}" stroke-linecap="round">{"".join(dashes)}</g>'


def flame(base: float, w: float, h: float) -> str:
    """A flame's outline: its round bottom `w` wide resting on `base`, its tip `h` above."""
    r, tip = w / 2, base - h
    return (f"M32 {n(tip)}C{n(32 + r * 0.55)} {n(tip + h * 0.32)} {n(32 + r)} {n(base - r * 1.35)} {n(32 + r)} "
            f"{n(base - r)}A{n(r)} {n(r)} 0 0 1 {n(32 - r)} {n(base - r)}C{n(32 - r)} {n(base - r * 1.35)} "
            f"{n(32 - r * 0.55)} {n(tip + h * 0.32)} 32 {n(tip)}Z")


def fire(base: float, w: float, h: float) -> str:
    """The flame and its yellow core."""
    return f'<path class="flame" d="{flame(base, w, h)}"/><path class="core" d="{flame(base, w / 2, h * 0.52)}"/>'


def stove(s: float) -> str:
    """The stove: its arch, its hearth and the fire in it, `s` times its size at 64 px, about the middle."""
    def t(v: float) -> str:
        return n(32 + (v - 32) * s)
    return (f'<path class="stove" d="M{t(21)} {t(46)}V{t(29)}a{n(11 * s)} {n(11 * s)} 0 0 1 {n(22 * s)} 0V{t(46)}" '
            f'fill="none" stroke-width="{n(4.4 * s)}" stroke-linejoin="round"/>'
            f'<rect class="hearth" x="{t(16.5)}" y="{t(45)}" width="{n(31 * s)}" height="{n(5 * s)}" rx="{n(1.6 * s)}"/>'
            f'<path class="flame" d="{flame(32 + 12 * s, 13 * s, 17 * s)}"/>'
            f'<path class="core" d="{flame(32 + 12 * s, 6.5 * s, 9 * s)}"/>')


def hearthfire(base: float, w: float, h: float, edge: float, line_w: float, line_h: float) -> str:
    """The flame alone, outlined `edge` thick in the stove's colour and set on a hearth line (drawn first, so the
    outline runs into it and none of the flame is covered)."""
    return (f'<rect class="hearth" x="{n(32 - line_w / 2)}" y="{n(base)}" width="{n(line_w)}" height="{n(line_h)}" '
            f'rx="{n(line_h / 2.4)}"/>'
            f'<path class="stove" d="{flame(base, w, h)}" fill="none" stroke-width="{n(edge)}" stroke-linejoin="round"/>'
            + fire(base, w, h))


RINGS = {5: (26.5, 8, 30, 3), 7: (27, 6.6, 22, 4), 9: (27.3, 5.5, 16, 5), 11: (27.5, 4.6, 10, 6)}


def gauge(count: int, off: str = "off") -> str:
    """The ring of `count` dashes at its size's radius, width and gap; `off` is the class its unlit dashes wear."""
    return ring(count, *RINGS[count], off=off)


# Each size's drawing, smallest first (FROM gives where each starts).
TAB = [gauge(5, "offs") + hearthfire(47, 19, 25, 10, 30, 6),
       gauge(5, "offs") + hearthfire(46.5, 17, 22.5, 8.5, 28, 5.5),
       gauge(7) + stove(1.1), gauge(9) + stove(1), gauge(11) + stove(1)]
FULL = [gauge(5) + stove(1.25), gauge(5) + stove(1.25), TAB[2], TAB[3], TAB[4]]


def colours(c: dict[str, str], embers: list[str]) -> str:
    """The CSS that colours a drawing: the stove, the flame and its core, the unlit dashes and each ember."""
    return ("".join(f".r{i}{{stroke:{e}}}" for i, e in enumerate(embers))
            + f".stove{{stroke:{c['stove']}}}.hearth{{fill:{c['stove']}}}.off{{stroke:{c['off']}}}"
            + f".offs{{stroke:{c['offs']}}}.flame{{fill:{c['flame']}}}.core{{fill:{c['core']}}}")


def picker() -> str:
    """Shows the drawing for the width the image is drawn at."""
    css = ".v{display:none}.s0{display:inline}"
    for i in range(1, len(FROM)):
        css += f"@media (min-width: {FROM[i]}px){{.s{i - 1}{{display:none}}.s{i}{{display:inline}}}}"
    return css


def svg(style: str, drawings: list[str]) -> str:
    """An SVG holding each size's drawing, `style` giving their colours and which one shows."""
    groups = "".join(f'<g class="v s{i}">{d}</g>' for i, d in enumerate(drawings))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><style>{style}</style>{groups}</svg>\n'


def svgs() -> dict[str, str]:
    """Each logo file -> its SVG."""
    both = colours(LIGHT, EMBERS) + "@media (prefers-color-scheme: dark){" + colours(DARK, DARK_EMBERS) + "}"
    return {
        os.path.join(LOGO, "stove-tab.svg"): svg(both + picker(), TAB),
        os.path.join(LOGO, "stove-light.svg"): svg(colours(LIGHT, EMBERS) + picker(), FULL),
        os.path.join(LOGO, "stove.svg"): svg(colours(DARK, DARK_EMBERS) + picker(), FULL),
    }


PNGS = {"icon.png": (256, "light"), "icon@2x.png": (512, "light"),
        "dark_icon.png": (256, "dark"), "dark_icon@2x.png": (512, "dark")}

# Draws each PNG with Chromium, or (given the file's PNG) says whether it's that picture give or take a step of
# antialiasing (another Chromium may round an edge pixel differently).
RENDER = r"""
const { chromium } = require("playwright");
const job = JSON.parse(require("fs").readFileSync(0, "utf-8"));
(async () => {
  const browser = await chromium.launch();
  const out = {};
  for (const [name, { size, scheme, now }] of Object.entries(job.pngs)) {
    const page = await browser.newPage({ viewport: { width: size, height: size }, colorScheme: scheme });
    await page.setContent(`<body style="margin:0;background:transparent"><img style="display:block" width="${size}" `
      + `height="${size}" src="data:image/svg+xml;base64,${job.svg}"></body>`);
    await page.waitForFunction(() => document.querySelector("img").complete);
    const png = (await page.screenshot({ omitBackground: true })).toString("base64");
    out[name] = now === undefined ? png : await page.evaluate(async ([a, b]) => {
      const px = async (b64) => {
        const im = await createImageBitmap(await (await fetch("data:image/png;base64," + b64)).blob());
        const c = new OffscreenCanvas(im.width, im.height), g = c.getContext("2d");
        g.drawImage(im, 0, 0);
        return { w: im.width, h: im.height, d: g.getImageData(0, 0, im.width, im.height).data };
      };
      const [p, q] = [await px(a), await px(b)];
      if (p.w !== q.w || p.h !== q.h) return false;
      let off = 0;
      for (let i = 0; i < p.d.length; i++) if (Math.abs(p.d[i] - q.d[i]) > 24) off++;
      return off <= p.d.length * 0.002;
    }, [png, now]);
    await page.close();
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})();
"""


def chromium(tab: str, now: dict[str, str] | None) -> dict[str, object]:
    """Each PNG drawn from the tab logo (base64), or with `now` (each file's PNG, base64) whether it's still that."""
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise RuntimeError("needs Node and npm (with Playwright installed globally)")
    root = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, check=True).stdout.strip()  # noqa: S603
    job = {"svg": base64.b64encode(tab.encode()).decode(),
           "pngs": {k: {"size": s, "scheme": c, **({"now": now[k]} if now else {})} for k, (s, c) in PNGS.items()}}
    done = subprocess.run([node, "-e", RENDER], input=json.dumps(job), capture_output=True, text=True,  # noqa: S603
                          env={**os.environ, "NODE_PATH": root}, check=False)
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or "Chromium didn't draw the icons")
    result: dict[str, object] = json.loads(done.stdout)
    return result


def main(argv: list[str]) -> int:
    """Writes the logos, or with check names those not drawn as now: exit 0, 1 if any, 2 if it can't run."""
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if argv not in ([], ["check"]):
        print(f"python3 dev/icons.py: unknown {' '.join(argv)!r} (it takes nothing, or check)", file=sys.stderr)
        return 2
    checking = argv == ["check"]
    drawn = svgs()
    tab = drawn[os.path.join(LOGO, "stove-tab.svg")]
    off = []
    for path, text in drawn.items():
        name = os.path.relpath(path, ROOT)
        if not checking:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(name)
        elif not os.path.isfile(path):
            off.append(f"{name}: missing")
        else:
            with open(path, encoding="utf-8") as fh:
                if fh.read() != text:
                    off.append(f"{name}: not what dev/icons.py draws now")
    now = {}
    for png in PNGS:
        path = os.path.join(BRAND, png)
        if checking and not os.path.isfile(path):
            off.append(f"{os.path.relpath(path, ROOT)}: missing")
        elif checking:
            with open(path, "rb") as fh:
                now[png] = base64.b64encode(fh.read()).decode()
    try:
        made = chromium(tab, now if checking else None)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as e:
        print(f"python3 dev/icons.py: couldn't draw the PNGs: {e}", file=sys.stderr)
        return 2
    for png, got in made.items():
        path = os.path.join(BRAND, png)
        if not checking:
            with open(path, "wb") as fh:
                fh.write(base64.b64decode(str(got)))
            print(os.path.relpath(path, ROOT))
        elif got is not True and png in now:
            off.append(f"{os.path.relpath(path, ROOT)}: not what stove-tab.svg draws now")
    if off:
        print("\n".join(off) + "\nRemake them: python3 dev/icons.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
