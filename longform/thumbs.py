"""Thumbnail Studio: three concepts per video, rendered 1280x720 in the VICECITY INTEL look, checked at feed size.

A concept is a small spec (see package.json "thumbnails"): focal subject, up to three words, background frame,
accent colour, layout. With `frame` pointing at a real capture still, that still is the background (graded dark,
vignette, neon rim). Without one the render is a MOCKUP: a labelled placeholder showing where the focal subject goes,
stamped so it can never be uploaded by mistake.

Checks per thumbnail: words <= 3 (yt-package rule), text contrast ratio against its local background, and a
feed-size preview (246x138, the home feed on desktop) saved next to it so a person can judge legibility.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import common as C

W, H = 1280, 720
FONTS = [str(Path.home() / ".fonts" / "Anton.ttf"), "C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/bahnschrift.ttf", "C:/Windows/Fonts/arialbd.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]


def font(size):
    for f in FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def background(frame, crop=None, dim=0.35):
    """crop = (x0, y0, x1, y1) in source pixels: zoom in so the subject survives at feed size."""
    brand = C.cfg()["brand"]
    if frame and Path(frame).exists():
        im = Image.open(frame).convert("RGB")
        if crop:
            im = im.crop(tuple(crop))
        r = max(W / im.width, H / im.height)
        im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1)).crop((0, 0, W, H))
        dark = Image.new("RGB", (W, H), hexrgb(brand["bg"]))
        return Image.blend(im, dark, dim), False
    im = Image.new("RGB", (W, H), hexrgb(brand["bg"]))
    d = ImageDraw.Draw(im)
    for y in range(H):  # night-swamp gradient
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(8 + 10 * t), int(10 + 28 * t), int(22 + 18 * (1 - t))))
    return im, True


def render(concept, out_dir):
    brand = C.cfg()["brand"]
    accent = hexrgb(brand[concept.get("accent", "cyan")])
    im, mock = background(concept.get("frame"), concept.get("crop"), concept.get("dim", 0.35))
    d = ImageDraw.Draw(im, "RGBA")
    # vignette
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse((-W * 0.25, -H * 0.35, W * 1.25, H * 1.35), fill=255)
    v = v.filter(ImageFilter.GaussianBlur(120))
    im = Image.composite(im, Image.new("RGB", (W, H), (0, 0, 0)), v)
    d = ImageDraw.Draw(im, "RGBA")
    fx, fy, fw, fh = concept.get("focal_box", (560, 90, 660, 560))
    if mock:
        d.rounded_rectangle((fx, fy, fx + fw, fy + fh), 24, outline=accent + (255,), width=6, fill=(255, 255, 255, 18))
        f = font(34)
        for i, line in enumerate(["FOCAL SUBJECT:", *concept["focal"].upper().split(" / ")]):
            d.text((fx + 30, fy + 30 + i * 44), line, font=f, fill=(230, 235, 255, 230))
    # neon rim + glow on the focal area
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle((fx - 6, fy - 6, fx + fw + 6, fy + fh + 6), 28, outline=accent + (255,), width=10)
    im = Image.alpha_composite(im.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(im, "RGBA")
    # words: max three, stacked left, heavy stroke for feed size
    words = concept["words"].split()
    assert len(words) <= 3, "yt-package rule: three words maximum on the thumbnail"
    x, y = concept.get("text_xy", (60, 150))
    lines = concept.get("lines") or [concept["words"]]
    size = concept.get("text_size", 170)
    room = concept.get("text_w") or fx - x - 30  # text_w: words on the right of a subject that stands on the left
    while size > 60:  # biggest size whose widest line still stops short of the focal subject
        f = font(size)
        if max(d.textbbox((0, 0), ln, font=f, stroke_width=10)[2] for ln in lines) <= room:
            break
        size -= 6
    colours = [hexrgb(brand["white"]), accent]
    ratios = []
    for i, line in enumerate(lines):
        col = colours[i % 2]
        box = d.textbbox((x, y), line, font=f, stroke_width=10)
        # the background the line sits on, sampled BEFORE the text is drawn (the stroke is the real edge, so the
        # check is fill vs stroke-free background: the conservative case)
        local = im.crop((max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3]))).convert("RGB")
        avg = local.resize((1, 1), Image.BOX).getpixel((0, 0))
        ratios.append(round(contrast(col, avg), 2))
        d.text((x, y), line, font=f, fill=col + (255,), stroke_width=10, stroke_fill=(0, 0, 0, 255))
        y = box[3] + 18
    if concept.get("badge"):
        bf = font(40)
        bb = d.textbbox((0, 0), concept["badge"], font=bf)
        d.rounded_rectangle((60, 60, 60 + bb[2] + 36, 60 + bb[3] + 24), 10, fill=accent + (235,))
        d.text((78, 70), concept["badge"], font=bf, fill=(5, 5, 12, 255))
    if mock:
        d.text((W - 430, H - 52), "MOCKUP - NOT FOR UPLOAD", font=font(32), fill=(255, 176, 32, 255),
               stroke_width=3, stroke_fill=(0, 0, 0, 255))
    out_dir = Path(out_dir) if Path(out_dir).is_absolute() else C.ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    full = out_dir / f"thumb_{concept['id']}.png"
    im.convert("RGB").save(full, optimize=True)
    feed = out_dir / f"thumb_{concept['id']}_feed.png"
    im.convert("RGB").resize((246, 138), Image.LANCZOS).save(feed)
    return {"id": concept["id"], "file": str(full.relative_to(C.ROOT)), "feed_preview": str(feed.relative_to(C.ROOT)),
            "mockup": mock, "words": len(words), "text_contrast": ratios,
            "contrast_ok": all(r >= 4.5 for r in ratios)}


def sheet(results, out):
    """All concepts side by side at feed size, the way a viewer meets them."""
    tiles = [Image.open(C.ROOT / r["feed_preview"]) for r in results]
    s = Image.new("RGB", (len(tiles) * 262 + 16, 170), (18, 18, 24))
    for i, t in enumerate(tiles):
        s.paste(t, (16 + i * 262, 16))
    s.save(out)
    return out
