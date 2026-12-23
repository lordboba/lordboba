#!/usr/bin/env python3
"""Turns the frames from model.py into the cards in ../cards: five moods, light and dark.

    pip install pillow numpy
    python card.py --frames frames

To change the words, edit NAME, LINES, SAYS and PHRASES. Each card is one SVG with the frames, the font and the CSS
inside it, because GitHub shows README images without scripts or outside files.
"""
import argparse, base64, glob, html, io, os

import numpy as np
from PIL import Image, ImageFilter, ImageFont

from fluid import SECONDS, times

NAME = "Tyler Xiao"
LINES = ["CS @ UCLA, building AI agents and backend systems", "Decagon, Ramp, SafetyKit, Scale AI"]
SAYS = {"napping": None, "daydreaming": "just steeping.", "curious": "ooh, what's this?", "thrilled": "big day!!"}
# while he is focused he goes through these, each with its own face from model.py, one per loop
PHRASES = [("locked in", "locked"), ("coding", "coding"), ("building random shit", "building"), ("invocation right now", "shades")]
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


def face_sheet(face, frames, quality):
    """One changing expression: its frames, cropped to where the face ever is. Returns that box too."""
    paths = sorted(glob.glob(os.path.join(frames, "focused-" + face, "*.png")))
    if len(paths) != len(times("focused")):
        raise SystemExit("the face %s has %d frames; run model.py focused --face %s first" % (face, len(paths), face))
    ims = [Image.open(p).convert("RGBA") for p in paths]
    boxes = [im.getchannel("A").point(lambda v: 255 * (v > 8)).getbbox() for im in ims]
    x0, y0, x1, y1 = [pick(b[k] for b in boxes) for k, pick in enumerate((min, min, max, max))]
    w, h = x1 - x0, y1 - y0
    out = Image.new("RGBA", (COLS * w, -(-len(ims) // COLS) * h))
    for i, im in enumerate(ims):
        out.paste(im.crop((x0, y0, x1, y1)), (i % COLS * w, i // COLS * h))
    data = io.BytesIO()
    out.save(data, "WEBP", quality=quality, alpha_quality=90, method=6)
    return base64.b64encode(data.getvalue()).decode(), out.size, (x0, y0, w, h)


def talk(t, faces):
    """The changing part of the focused card: CSS, speech bubbles and faces. Each phrase pops in, types
    itself out and shrinks away; the face changes behind a blink."""
    each, whole = SECONDS["focused"], SECONDS["focused"] * len(PHRASES)
    at = lambda sec: "%.3f%%" % (sec * 100 / whole)
    font = ImageFont.truetype(os.path.join(HERE, "Figtree.woff2"), 160)
    font.set_variation_by_axes([600])
    right, top = X + 22, 24
    css = (".say,.look{opacity:0}.say tspan{fill-opacity:0;animation:type %.2fs infinite step-end}"
           ".say{animation:say %.2fs infinite ease-out;transform-origin:%.0fpx %dpx}.look{animation:look %.2fs infinite linear;transform-origin:%dpx %dpx}"
           % (whole, whole, right, top + 38, whole, FW // 2, 350))
    css += "@keyframes type{0%%{fill-opacity:1}%s,100%%{fill-opacity:0}}" % at(each)
    css += ("@keyframes say{0%%{opacity:0;transform:scale(.3)}%s{opacity:1;transform:scale(1.07)}%s,%s{opacity:1;transform:scale(1)}"
            "%s,100%%{opacity:0;transform:scale(.3)}}" % (at(0.2), at(0.32), at(each - 0.42), at(each - 0.2)))
    css += ("@keyframes look{0%%{opacity:1;transform:scaleY(.06)}%s,%s{opacity:1;transform:scaleY(1)}%s{opacity:1;transform:scaleY(.06)}"
            "%s,100%%{opacity:0;transform:scaleY(.06)}}" % (at(0.1), at(each - 0.1), at(each), at(each + 0.001)))
    said, looks = "", ""
    for k, ((phrase, face), (data, size, (x, y, w, h))) in enumerate(zip(PHRASES, faces)):
        wide = font.getlength(phrase) / 10 + 32
        letters = "".join('<tspan style="animation-delay:%.2fs">%s</tspan>' % (k * each + 0.22 + i * 0.055, html.escape(c)) for i, c in enumerate(phrase))
        said += ('<g class="say k%d" style="animation-delay:%.1fs"><path d="M%.0f %.0fl14 13l-22 -4z" fill="%s"/>'
                 '<rect x="%.1f" y="%d" width="%.1f" height="34" rx="17" fill="%s"/><text x="%.1f" y="%.1f" font-size="16" font-weight="600" fill="%s">%s</text></g>'
                 % (k, k * each, right - 14, top + 26, t["bubble"], right - wide, top, wide, t["bubble"], right - wide + 16, top + 22.5, t["said"], letters))
        css += film("focused", "film%d" % k, w, h)
        looks += ('<g class="look k%d" style="animation-delay:%.1fs"><svg x="%d" y="%d" width="%d" height="%d" viewBox="0 0 %d %d">'
                  '<image class="film%d" width="%d" height="%d" href="data:image/webp;base64,%s"/></svg></g>' % (k, k * each, x, y, w, h, w, h, k, *size, data))
    return css, said, looks


def film(mood, name="film", w=FW, h=FH):
    """The CSS that steps through the sheet, each frame at the time it was simulated for."""
    keys = "".join("%.3f%%{transform:translate(%dpx,%dpx)}" % (t * 100 / SECONDS[mood], -(i % COLS) * w, -(i // COLS) * h)
                   for i, t in enumerate(times(mood)))
    return ".%s{animation:%s %.2fs infinite step-end}@keyframes %s{%s}" % (name, name, SECONDS[mood], name, keys)


def draw(mood, theme, art, font, faces):
    t, (data, size) = THEMES[theme], art
    css = ("@font-face{font-family:F;font-weight:300 900;src:url(data:font/woff2;base64,%s) format('woff2')}"
           "text{font-family:F,system-ui,sans-serif}%s" % (font, film(mood)))
    extra = looks = ""
    if mood == "focused":
        more, extra, looks = talk(t, faces)
        css += more
    elif mood == "napping":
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
    # held still for readers who ask for less motion: one frame, one z, one phrase
    css += "@media(prefers-reduced-motion:reduce){*{animation:none!important}.z1{opacity:.8}.k0{opacity:1}.k0 tspan{fill-opacity:1}}"
    label = "%s. %s. %s. Lord Boba, a cup of milk tea in a gold crown, is %s." % (NAME, *LINES, mood)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s"><style>%s</style>'
            '<rect width="%d" height="%d" rx="16" fill="%s"/>' % (W, H, W, H, html.escape(label), css, W, H, t["bg"])
            + '<text x="44" y="152" font-size="60" font-weight="700" letter-spacing="-1.2" fill="%s">%s</text>' % (t["ink"], html.escape(NAME))
            + '<text x="46" y="192" font-size="19" font-weight="500" fill="%s">%s</text>' % (t["ink"], html.escape(LINES[0]))
            + '<text x="46" y="221" font-size="17" font-weight="400" fill="%s">%s</text>' % (t["muted"], html.escape(LINES[1]))
            + extra
            + '<svg x="%.1f" y="%.1f" width="%.1f" height="%.1f" viewBox="0 0 %d %d"><image class="film" width="%d" height="%d" href="data:image/webp;base64,%s"/>%s</svg></svg>'
            % (X, Y, FW * SHOWN, FH * SHOWN, FW, FH, *size, data, looks))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--frames", default="frames")
    p.add_argument("--out", default=os.path.join(HERE, "..", "cards"))
    p.add_argument("--moods", nargs="*", default=list(SECONDS), choices=list(SECONDS))
    p.add_argument("--quality", type=int, default=62)
    a = p.parse_args()
    font = base64.b64encode(open(os.path.join(HERE, "Figtree.woff2"), "rb").read()).decode()
    os.makedirs(a.out, exist_ok=True)
    for mood in a.moods:
        art = sheet(mood, a.frames, a.quality)
        faces = [face_sheet(face, a.frames, 80) for _, face in PHRASES] if mood == "focused" else []
        for theme in THEMES:
            path = os.path.join(a.out, "%s-%s.svg" % (mood, theme))
            with open(path, "w") as f:
                f.write(draw(mood, theme, art, font, faces))
        print("%s: %d frames, %d KB" % (mood, len(times(mood)), os.path.getsize(path) // 1024))


if __name__ == "__main__":
    main()
