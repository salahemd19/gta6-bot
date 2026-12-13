"""lf001 thumbnails v2: punchier at feed size - zoomed subject, boosted colour, a red ring on the animal,
yellow/white words on a shaded band. Frames are Rockstar's official trailer frames (th/frames).

  PYTHONUTF8=1 python db/longform/projects/lf001/th/build_thumbs_v2.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter  # noqa: E402

from longform.thumbs import contrast, font  # noqa: E402

P = Path(__file__).resolve().parent
FR = P / "frames"
W, H = 1280, 720
YELLOW, WHITE, RED = (255, 221, 0), (255, 255, 255), (255, 40, 40)


def prep(frame, crop):
    im = Image.open(frame).convert("RGB").crop(crop).resize((W, H), Image.LANCZOS)
    im = ImageEnhance.Color(im).enhance(1.35)
    im = ImageEnhance.Contrast(im).enhance(1.15)
    return ImageEnhance.Sharpness(im).enhance(1.4)


def shade(im, side="left", width=0.55, strength=210):
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    for x in range(W):
        t = x / W if side == "left" else 1 - x / W
        d.line([(x, 0), (x, H)], fill=int(strength * max(0.0, 1 - t / width)))
    return Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, m)


def ring(im, box, width=14):
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(box, outline=RED + (255,), width=width + 10)
    im = Image.alpha_composite(im.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(im).ellipse(box, outline=RED + (255,), width=width)
    return im


def words(im, lines, x, y, size, colours):
    d = ImageDraw.Draw(im)
    f = font(size)
    out = []
    for ln, col in zip(lines, colours):
        bb = d.textbbox((x, y), ln, font=f, stroke_width=12)
        bg = im.convert("RGB").crop((max(0, bb[0]), max(0, bb[1]), min(W, bb[2]), min(H, bb[3]))).resize((1, 1), Image.BOX).getpixel((0, 0))
        out.append(round(contrast(col, bg), 2))
        d.text((x, y), ln, font=f, fill=col, stroke_width=12, stroke_fill=(0, 0, 0))
        y = bb[3] + 6
    return out


def save(im, name):
    im = im.convert("RGB")
    im.save(P / f"thumb_{name}.png", optimize=True)
    im.resize((246, 138), Image.LANCZOS).save(P / f"thumb_{name}_feed.png")
    im.resize((168, 94), Image.LANCZOS).save(P / f"thumb_{name}_mobile.png")


report = {}
# T5: the store alligator, zoomed and ringed - "ONLY 6 SHOTS"
im = shade(prep(FR / "store_gator.jpg", (560, 330, 1620, 926)), "left", 0.5)
im = ring(im, (520, 240, 1215, 560))
report["T5"] = words(im, ["ONLY", "6 SHOTS"], 34, 150, 150, [WHITE, YELLOW])
save(im, "T5")

# T6: the flamingo wetland zoomed on the two alligators, ringed - "SPOT THEM?"
im = prep(FR / "flamingos.jpg", (60, 400, 1160, 1019))
band = Image.new("L", (W, H), 0)
bd = ImageDraw.Draw(band)
for y in range(H):
    bd.line([(0, y), (W, y)], fill=int(200 * max(0.0, 1 - y / (H * 0.42))))
im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, band)
im = ring(im, (250, 455, 520, 575), 12)
im = ring(im, (840, 405, 1015, 535), 12)
report["T6"] = words(im, ["SPOT THEM?"], 40, 22, 170, [YELLOW])
save(im, "T6")

# feed sheet: current T4 next to the new ones, at the size a viewer meets them
tiles = [Image.open(P / f"thumb_{n}_feed.png") for n in ("T4", "T5", "T6")]
s = Image.new("RGB", (len(tiles) * 262 + 16, 170), (15, 15, 15))
for i, t in enumerate(tiles):
    s.paste(t, (16 + i * 262, 16))
s.save(P / "feed_sheet_v2.png")
print(report)
