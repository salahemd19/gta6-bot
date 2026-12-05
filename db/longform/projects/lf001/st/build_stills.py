"""lf001 stills: annotated freeze-frames from Rockstar's official videos and the tally timeline.

Run from the worktree root:  PYTHONUTF8=1 python db/longform/projects/lf001/st/build_stills.py
Frames come from th/frames/ (extracted with ffmpeg from the official videos, times in each tag). Every coordinate was
checked by eye on the frame; circles mark only what the narration names.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw  # noqa: E402

from longform import common as C  # noqa: E402
from longform.render import still  # noqa: E402
from longform.thumbs import font, hexrgb  # noqa: E402

P = Path(__file__).resolve().parent
FR = P.parent / "th" / "frames"
RG = "Rockstar Games (official video)"

still(FR / "flamingos.jpg", P / "s04.jpg", RG, "TRAILER 1 - 0:20 - 2 ALLIGATORS IN THE GRASS",
      circles=[(290, 810, 490, 872), (800, 768, 915, 842)])
still(FR / "pool_gator.jpg", P / "s05.jpg", RG, "NOT GAMEPLAY - IN-GAME SOCIAL POST - TRAILER 1 - 0:42",
      circles=[(790, 715, 1095, 805)], lift=True)
still(FR / "store_gator.jpg", P / "s06.jpg", RG, "TRAILER 1 - 0:47 - 1.1 s", circles=[(1000, 500, 1410, 710)])
still(FR / "iguana.jpg", P / "s07.jpg", RG, "LAUNCH TRAILER - 0:20 - 1.2 s",
      rows=[("IGUANA", "IN FOOTAGE", "cyan"), ("CANE TOAD", "GUIDE ONLY", "magenta"), ("MACAQUE", "GUIDE ONLY", "magenta")])
still(FR / "seagulls.jpg", P / "s08.jpg", RG, "TRAILER 2 - 2:09 - 5.0 s - TWO SEAGULLS",
      circles=[(1610, 120, 1830, 350), (1540, 660, 1920, 960)], crop=(1600, 200, 3840, 1460))

# tally: the four videos on one time scale, each animal shot at its real position
brand = C.cfg()["brand"]
cyan, mag, white = (hexrgb(brand[k]) for k in ("cyan", "magenta", "white"))
videos = [("TRAILER 1", 90.03, [(19.17, 20.73), (20.73, 21.73), (42.40, 43.90), (47.53, 48.60)]),
          ("TRAILER 2", 166.73, [(129.37, 134.40)]),
          ("LAUNCH TRAILER", 90.0, [(20.50, 21.70)]),
          ("OUT NOW", 29.97, [])]
im = Image.new("RGB", (1920, 1080))
d = ImageDraw.Draw(im, "RGBA")
for y in range(1080):
    t = y / 1080
    d.line([(0, y), (1920, y)], fill=(int(7 + 12 * t), int(6 + 26 * t), int(16 + 14 * (1 - t))))
d.rectangle((0, 0, 14, 1080), fill=cyan + (255,))
d.text((70, 60), "THE COUNT - ROCKSTAR'S FOUR MAIN VIDEOS, FRAME BY FRAME", font=font(44), fill=cyan + (255,))
x0, scale = 450, 1240 / 166.73
total = sum(b - a for _, _, s in videos for a, b in s)
for i, (name, dur, shots) in enumerate(videos):
    y = 230 + i * 150
    d.text((70, y + 4), name, font=font(48), fill=white + (255,))
    d.rounded_rectangle((x0, y, x0 + dur * scale, y + 60), 8, fill=(40, 44, 70, 255))
    for a, b in shots:
        d.rectangle((x0 + a * scale, y - 8, x0 + max(b * scale, a * scale + 6), y + 68), fill=mag + (255,))
    d.text((x0 + dur * scale + 20, y + 12), f"{int(dur // 60)}:{int(dur % 60):02d}", font=font(36), fill=(200, 205, 230, 255))
summary = f"6 SHOTS - {total:.1f} s OF 376.7 s - {total / 376.73 * 100:.0f} %"
f = font(96)
d.text(((1920 - d.textlength(summary, font=f)) / 2, 850), summary, font=f, fill=white + (255,), stroke_width=4,
       stroke_fill=(0, 0, 0, 255))
im.save(P / "s09.jpg", quality=92)
print("stills written; animal time", round(total, 2), "s")
