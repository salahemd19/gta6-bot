"""Graphics and sounds for a CapClip montage, all drawn or synthesised here (nothing downloaded, nothing licensed).

Pictures are full 1920x1080 transparent PNGs with the object in the centre: CapClip's x/y/scale/rot keyframes move it.
Used by capclip_project.py through edit.json "fx" entries (times in seconds of the final video, x/y/size as fractions):
  {"fx": "track", "at", "dur", "label", "color", "keys": [[t, x, y, height], ...]}  viewfinder that follows someone
  {"fx": "stamp", "at", "dur", "text", "color", "x", "y"}                          verdict slammed on the picture
  {"fx": "chip", "at", "dur", "text", "color", "x", "y"}                           small label sliding in
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .thumbs import font

W, H, SR = 1920, 1080, 48000
RED, CYAN, MAG, GREEN, WHITE, INK = (255, 45, 64), (0, 240, 255), (255, 43, 214), (60, 255, 140), (255, 255, 255), (7, 6, 13)
COLORS = {"red": RED, "cyan": CYAN, "magenta": MAG, "green": GREEN, "white": WHITE}
BOX = 500  # height in pixels of the viewfinder drawing, scaled to the target


def canvas():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def viewfinder(path, label, color):
    im, d = canvas()
    c, r, a = COLORS[color] + (255,), BOX // 2, 95
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = W // 2 + sx * int(r * .72), H // 2 + sy * r
            for wd, col in ((22, INK + (190,)), (12, c)):
                d.line([(x - sx * a, y), (x, y), (x, y - sy * a)], fill=col, width=wd, joint="curve")
    f = font(58)
    w = d.textlength(label, font=f)
    d.rectangle((W / 2 - w / 2 - 22, H / 2 - r - 98, W / 2 + w / 2 + 22, H / 2 - r - 22), fill=c)
    d.text((W / 2, H / 2 - r - 60), label, font=f, fill=INK if color != "red" else WHITE, anchor="mm")
    im.save(path)


def stamp(path, text, color):
    im, d = canvas()
    c, f = COLORS[color] + (255,), font(150)
    w = d.textlength(text, font=f)
    if w > 1500:
        f = font(int(150 * 1500 / w)); w = d.textlength(text, font=f)
    b = (W / 2 - w / 2 - 50, H / 2 - 120, W / 2 + w / 2 + 50, H / 2 + 120)
    d.rounded_rectangle(b, 20, fill=INK + (200,), outline=c, width=14)
    d.rounded_rectangle((b[0] + 24, b[1] + 24, b[2] - 24, b[3] - 24), 10, outline=c, width=4)
    d.text((W / 2, H / 2), text, font=f, fill=c, anchor="mm")
    im.save(path)


def chip(path, text, color):
    im, d = canvas()
    c, f = COLORS[color] + (255,), font(62)
    w = d.textlength(text, font=f)
    x0 = W / 2 - w / 2 - 34
    d.rectangle((x0, H / 2 - 52, W / 2 + w / 2 + 34, H / 2 + 52), fill=INK + (225,))
    d.rectangle((x0, H / 2 - 52, x0 + 12, H / 2 + 52), fill=c)
    d.text((W / 2 + 6, H / 2), text, font=f, fill=WHITE, anchor="mm")
    im.save(path)


def access_card(path, n, name, head="BADGE D'ACCÈS"):
    """An access badge for the place, numbered: it is scanned, then refused."""
    im, d = canvas()
    x0, y0, x1, y1 = 480, 230, 1440, 800
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x0 + 12, y0 + 24, x1 + 12, y1 + 24), 40, fill=(0, 0, 0, 190))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)))
    d.rounded_rectangle((x0, y0, x1, y1), 40, fill=(16, 14, 30, 255), outline=CYAN + (255,), width=6)
    d.rounded_rectangle((x0 + 6, y0 + 6, x1 - 6, y0 + 104), 34, fill=MAG + (255,))
    d.rectangle((x0 + 6, y0 + 70, x1 - 6, y0 + 104), fill=MAG + (255,))
    d.text((x0 + 44, y0 + 54), head, font=font(50), fill=WHITE, anchor="lm")
    d.text((x1 - 44, y0 + 54), "VICECITY INTEL", font=font(34), fill=WHITE, anchor="rm")
    d.text((x0 + 180, y0 + 300), str(n), font=font(330 if n < 10 else 250), fill=WHITE, anchor="mm")
    f, lab = font(82), name.upper()
    words, lines = lab.split(), [""]
    for w in words:
        t = (lines[-1] + " " + w).strip()
        if d.textlength(t, font=f) > 540 and lines[-1]:
            lines.append(w)
        else:
            lines[-1] = t
    for i, ln in enumerate(lines):
        d.text((x0 + 350, y0 + 290 + (i - (len(lines) - 1) / 2) * 92), ln, font=f, fill=CYAN + (255,), anchor="lm")
    rng, x = np.random.default_rng(n), x0 + 350
    while x < x1 - 60:
        w = int(rng.integers(3, 12))
        d.rectangle((x, y1 - 96, x + w, y1 - 40), fill=(210, 210, 225, 255)); x += w + int(rng.integers(4, 11))
    im.save(path)


def denied(path, text="ACCÈS INTERDIT"):
    im, d = canvas()
    d.rectangle((0, 458, W, 622), fill=RED + (238,))
    for x in range(-60, W, 80):
        for y in (458, 602):
            d.polygon([(x, y + 20), (x + 40, y + 20), (x + 60, y), (x + 20, y)], fill=INK + (255,))
    d.text((W / 2, 541), text, font=font(110), fill=WHITE, anchor="mm")
    im.save(path)


def dim(path):
    Image.new("RGBA", (W, H), INK + (255,)).save(path)


def progress(path, done, total):
    """Countdown strip on the bottom edge: how many places are behind us, how many are left."""
    im, d = canvas()
    w, g = 1840, 10
    s = (w - g * (total - 1)) / total
    for i in range(total):
        x = 40 + i * (s + g)
        d.rectangle((x, 1058, x + s, 1070), fill=(MAG if i == done - 1 else CYAN if i < done else (255, 255, 255)) + ((255,) if i < done else (70,)))
    im.save(path)


def choices(path, places):
    """End card: every place with its number, for the comments."""
    im, d = canvas()
    step = 72 if len(places) < 8 else 54
    f, y = font(50 if step == 72 else 40), 250
    d.rounded_rectangle((60, 112, 800, 250 + step * len(places) + 10), 26, fill=INK + (215,), outline=CYAN + (255,), width=4)
    d.text((100, 165), "VOTRE NUMÉRO ?", font=font(68), fill=MAG + (255,), anchor="lm")
    for n, name in places:
        d.text((104, y + 26), str(n), font=f, fill=CYAN + (255,), anchor="lm")
        d.text((170, y + 26), name, font=f, fill=WHITE, anchor="lm")
        y += step
    im.save(path)


# ---------- sounds ----------
def _t(s):
    return np.arange(int(SR * s)) / SR


def _lp(x, k):
    return np.convolve(x, np.ones(k) / k, "same")


def sound(kind):
    rng = np.random.default_rng(7)
    if kind == "scan":          # card reader: two short rising beeps
        t = _t(.22)
        x = np.sin(2 * np.pi * np.where(t < .1, 1500, 2100) * t) * ((t < .07) | ((t > .1) & (t < .19)))
    elif kind == "deny":        # access refused: two low buzzes
        t = _t(.42)
        x = np.sign(np.sin(2 * np.pi * 155 * t)) * ((t < .15) | ((t > .21) & (t < .38)))
        x = _lp(x, 24)
    elif kind == "stamp":       # rubber stamp slam
        t = _t(.5)
        x = np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-22 * t)))) * np.exp(-9 * t) + _lp(rng.normal(0, 1, len(t)), 12) * np.exp(-55 * t) * 1.6
    elif kind == "lock":        # viewfinder lock: fast ticks
        t = _t(.3)
        x = np.sin(2 * np.pi * 2600 * t) * np.exp(-60 * (t % .09)) * (t < .27)
    elif kind == "heart":       # two heartbeats
        t = _t(1.9)
        x = sum(np.where(t > a, np.sin(2 * np.pi * 52 * (t - a)) * np.exp(-17 * np.clip(t - a, 0, 9)), 0) * v for a, v in ((0, 1), (.26, .7), (.95, 1), (1.21, .7)))
    elif kind == "alarm":       # siren sweep
        t = _t(1.6)
        x = np.sin(2 * np.pi * np.cumsum(720 + 260 * np.sign(np.sin(2 * np.pi * 2.5 * t))) / SR) * np.minimum(1, (1.6 - t) * 3)
        x = _lp(x, 10)
    elif kind == "cash":        # coin ding
        t = _t(.5)
        x = (np.sin(2 * np.pi * 1976 * t) * (t < .07) + np.sin(2 * np.pi * 2637 * t) * (t >= .07)) * np.exp(-7 * t)
    elif kind == "drone":       # tense room tone under shots whose own sound is cut
        t = _t(8)
        x = (np.sin(2 * np.pi * 55 * t) + .7 * np.sin(2 * np.pi * 58.3 * t) + _lp(rng.normal(0, 1, len(t)), 90) * 3) * np.minimum(1, np.minimum(t, 8 - t) / 1.2)
    elif kind == "wind":        # rushing air for flights and falls whose own sound is cut
        t = _t(4)
        n = rng.normal(0, 1, len(t))
        x = (_lp(n, 18) - _lp(n, 160)) * np.sin(np.pi * t / 4) ** 1.5 * (1 + .35 * np.sin(2 * np.pi * 1.3 * t))
    else:
        raise KeyError(kind)
    x = x / np.abs(x).max() * .8
    n = min(96, len(x) // 4)
    x[:n] *= np.linspace(0, 1, n); x[-n:] *= np.linspace(1, 0, n)
    return np.repeat(x[:, None], 2, 1).astype(np.float32)


SOUNDS = ("scan", "deny", "stamp", "lock", "heart", "alarm", "cash", "drone", "wind")
