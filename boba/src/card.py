#!/usr/bin/env python3
"""Turns the frames from model.py into the cards in ../cards: five moods, light and dark.

    pip install pillow numpy
    python card.py --frames frames

To change the words, edit NAME and LINES. Each card is one SVG with the frames, the font and the CSS
inside it, because GitHub shows README images without scripts or outside files.
"""
import argparse, base64, glob, html, io, os

import numpy as np
from PIL import Image, ImageFilter

from fluid import SECONDS, times

NAME = "Tyler Xiao"
LINES = ["CS @ UCLA, building AI agents and backend systems", "Decagon, Ramp, SafetyKit, Scale AI"]
SAYS = {"napping": None, "daydreaming": "just steeping.", "curious": "ooh, what's this?", "focused": "in the zone.",
        "thrilled": "big day!!"}
# the blue of the profile picture, and the same blue at night
THEMES = {"light": dict(bg="#c5e1f5", ink="#2b1710", muted="#4f4a4c", bubble="#ffffff", said="#2b1710"),
          "dark": dict(bg="#17293a", ink="#f9ead0", muted="#a9bccb", bubble="#f9ead0", said="#2b1710")}

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FW, FH, COLS = 830, 300, 480, 560, 8
SHOWN = 0.54                                  # frame to card
X, Y = W - FW * SHOWN - 14, H - FH * SHOWN - 1


def tidy(path):
    """A frame whose shadow fades out before the frame's edge, so no box shows on the card."""
    a = np.asarray(Image.open(path).convert("RGBA")).astype(float)
    y, x = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    far = np.hypot((x - FW / 2) / (FW * 0.46), (y - FH * 0.925) / (FH * 0.075))
    fade = np.clip(1.1 - far, 0, 1) / 1.1
    fade = fade * fade * (3 - 2 * fade)
    shadow = a[..., :3].max(-1) < 10          # the shadow is pure black; nothing on him is
    a[..., 3] = np.where(shadow, a[..., 3] * fade * 0.95, a[..., 3])
    # the empty part of the clear cup comes out of the renderer speckled: smooth whatever is that faint
    faint = (a[..., 3] < 90) & ~shadow
    whole = a.copy()
    whole[..., :3] *= a[..., 3:] / 255
    soft = np.stack([np.asarray(Image.fromarray(whole[..., c].astype("uint8")).filter(ImageFilter.MedianFilter(5))
                                .filter(ImageFilter.GaussianBlur(1.5))) for c in range(4)], -1).astype(float)
    soft[..., :3] = np.clip(soft[..., :3] * 255 / np.maximum(soft[..., 3:], 1), 0, 255)
    a = np.where(faint[..., None], soft, a)
    return Image.fromarray(a.round().astype("uint8"), "RGBA")


def sheet(mood, frames, quality):
    paths = sorted(glob.glob(os.path.join(frames, mood, "*.png")))
    if len(paths) != len(times(mood)):
        raise SystemExit("%s has %d frames in %s, not %d; run model.py first" % (mood, len(paths), frames, len(times(mood))))
    out = Image.new("RGBA", (COLS * FW, -(-len(paths) // COLS) * FH))
    for i, p in enumerate(paths):
        out.paste(tidy(p), (i % COLS * FW, i // COLS * FH))
    data = io.BytesIO()
    out.save(data, "WEBP", quality=quality, alpha_quality=100, method=6)
    return base64.b64encode(data.getvalue()).decode(), out.size


def film(mood):
    """The CSS that steps through the sheet, each frame at the time it was simulated for."""
    keys = "".join("%.3f%%{transform:translate(%dpx,%dpx)}" % (t * 100 / SECONDS[mood], -(i % COLS) * FW, -(i // COLS) * FH)
                   for i, t in enumerate(times(mood)))
    return ".film{animation:film %.2fs infinite step-end}@keyframes film{%s}" % (SECONDS[mood], keys)


def draw(mood, theme, art, font):
    t, (data, size) = THEMES[theme], art
    css = ("@font-face{font-family:F;font-weight:300 900;src:url(data:font/woff2;base64,%s) format('woff2')}"
           "text{font-family:F,system-ui,sans-serif}%s" % (font, film(mood)))
    extra = ""
    if mood == "napping":
        css += (".z{opacity:0;animation:z 4.8s infinite linear}.z1{animation-delay:-1.6s}.z2{animation-delay:-3.2s}"
                "@keyframes z{0%{transform:translate(0,12px);opacity:0}20%{opacity:.8}100%{transform:translate(-34px,-40px);opacity:0}}")
        extra = "".join('<text class="z z%d" x="%d" y="78" font-size="%d" font-weight="600" fill="%s">z</text>'
                        % (i, X + 34 - i * 4, 20 + i * 5, t["ink"]) for i in range(3))
    elif SAYS[mood]:
        wide = len(SAYS[mood]) * 8.1 + 30
        right, top = X + 22, 24
        extra = ('<path d="M%.0f %.0fl14 13l-22 -4z" fill="%s"/><rect x="%.0f" y="%d" width="%.0f" height="34" rx="17" fill="%s"/>'
                 '<text x="%.0f" y="%d" text-anchor="middle" font-size="16" font-weight="600" fill="%s">%s</text>'
                 % (right - 14, top + 26, t["bubble"], right - wide, top, wide, t["bubble"], right - wide / 2, top + 22.5,
                    t["said"], html.escape(SAYS[mood])))
    # held still for readers who ask for less motion: one frame, and one z
    css += "@media(prefers-reduced-motion:reduce){*{animation:none!important}.z1{opacity:.8}}"
    label = "%s. %s. %s. Lord Boba, a cup of milk tea in a gold crown, is %s." % (NAME, *LINES, mood)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s"><style>%s</style>'
            '<rect width="%d" height="%d" rx="16" fill="%s"/>' % (W, H, W, H, html.escape(label), css, W, H, t["bg"])
            + '<text x="44" y="152" font-size="60" font-weight="700" letter-spacing="-1.2" fill="%s">%s</text>' % (t["ink"], html.escape(NAME))
            + '<text x="46" y="192" font-size="19" font-weight="500" fill="%s">%s</text>' % (t["ink"], html.escape(LINES[0]))
            + '<text x="46" y="221" font-size="17" font-weight="400" fill="%s">%s</text>' % (t["muted"], html.escape(LINES[1]))
            + extra
            + '<svg x="%.1f" y="%.1f" width="%.1f" height="%.1f" viewBox="0 0 %d %d"><image class="film" width="%d" height="%d" href="data:image/webp;base64,%s"/></svg></svg>'
            % (X, Y, FW * SHOWN, FH * SHOWN, FW, FH, *size, data))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--frames", default="frames")
    p.add_argument("--out", default=os.path.join(HERE, "..", "cards"))
    p.add_argument("--moods", nargs="*", default=list(SAYS), choices=list(SAYS))
    p.add_argument("--quality", type=int, default=62)
    a = p.parse_args()
    font = base64.b64encode(open(os.path.join(HERE, "Figtree.woff2"), "rb").read()).decode()
    os.makedirs(a.out, exist_ok=True)
    for mood in a.moods:
        art = sheet(mood, a.frames, a.quality)
        for theme in THEMES:
            path = os.path.join(a.out, "%s-%s.svg" % (mood, theme))
            with open(path, "w") as f:
                f.write(draw(mood, theme, art, font))
        print("%s: %d frames, %d KB" % (mood, len(times(mood)), os.path.getsize(path) // 1024))


if __name__ == "__main__":
    main()
