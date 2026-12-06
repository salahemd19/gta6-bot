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


# ---- graphic beats: finished boards instead of plain title cards ----
amber = hexrgb(brand["amber"])
COL = {"CONFIRMED": cyan, "COMMUNITY DISCOVERY": mag, "UNVERIFIED": amber}


def base(bg=None, dim=0.72):
    if bg:
        im = Image.open(bg).convert("RGB").resize((1920, 1080), Image.LANCZOS)
        im = Image.blend(im, Image.new("RGB", (1920, 1080), (7, 6, 13)), dim)
    else:
        im = Image.new("RGB", (1920, 1080))
        g = ImageDraw.Draw(im)
        for y in range(1080):
            t = y / 1080
            g.line([(0, y), (1920, y)], fill=(int(7 + 12 * t), int(6 + 26 * t), int(16 + 14 * (1 - t))))
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle((0, 0, 14, 1080), fill=cyan + (255,))
    return im, d


def chip(d, x, y, label, size=40):
    f = font(size)
    w = d.textlength(label, font=f)
    d.rounded_rectangle((x, y, x + w + 40, y + size + 26), 10, fill=COL[label] + (255,))
    d.text((x + 20, y + 10), label, font=f, fill=(5, 5, 12, 255))
    return x + w + 60


def head(d, text):
    d.text((70, 60), text, font=font(44), fill=cyan + (255,))


def credit(d, text):
    f = font(30)
    w = d.textlength(text, font=f)
    d.rounded_rectangle((1880 - w - 36, 40, 1880, 96), 10, fill=(7, 6, 13, 200))
    d.text((1880 - w - 18, 50), text, font=f, fill=cyan + (255,))


# beat 3: the method - a wall of real trailer frames, then the three labels
im, d = base()
head(d, "HOW WE COUNTED - EVERY VIDEO, 2 FRAMES A SECOND, EVERY CUT")
for i in range(12):
    t = Image.open(FR / f"grid_{i}.jpg").convert("RGB").resize((400, 225), Image.LANCZOS)
    x, y = 110 + (i % 4) * 430, 150 + (i // 4) * 250
    im.paste(t, (x, y))
    d.rectangle((x, y, x + 400, y + 225), outline=(40, 44, 70, 255), width=3)
d.text((110, 900), "AN ANIMAL COUNTS ONLY AS THE SUBJECT OF A SHOT", font=font(46), fill=white + (255,))
x, y = 1110, 902
for lab in ("CONFIRMED", "COMMUNITY DISCOVERY", "UNVERIFIED"):
    x = chip(d, x, y, lab, 26)
credit(d, "FRAMES: Rockstar Games (official videos)")
im.save(P / "s03.jpg", quality=92)

# beat 10: four claims, none in Rockstar's footage
im, d = base(FR / "swamp_chase.jpg")
head(d, "WHAT NO TRAILER SHOWS")
rows = [("ALLIGATORS ATTACK SWIMMERS", "Sportskeeda list"), ("A HUNTABLE BLACK PANTHER", "GuidingLight, MonkeyKingHero guides"),
        ("A UNIQUE BUCKSKIN SWAMP ALLIGATOR", "GameSpot spawn list"), ("PRISTINE PELTS NEED A CLEAN KILL", "gta6heistguide.com")]
for i, (claim, src) in enumerate(rows):
    y = 200 + i * 175
    d.rounded_rectangle((70, y, 1850, y + 150), 16, fill=(7, 6, 13, 215))
    d.text((110, y + 22), claim, font=font(58), fill=white + (255,))
    d.text((110, y + 96), "SOURCE: " + src, font=font(30), fill=(190, 196, 225, 255))
    chip(d, 1500, y + 45, "UNVERIFIED", 34)
credit(d, "CLIP: Rockstar Games (official video) - atmosphere, not the claim")
im.save(P / "s10.jpg", quality=92)

# beat 11: the community discovery, credited, nothing reused
im, d = base()
head(d, "COMMUNITY DISCOVERY - CREDIT")
d.text((110, 250), "ORIGINAL DISCOVERY", font=font(48), fill=(190, 196, 225, 255))
d.text((110, 320), "THE MESOCOSM", font=font(170), fill=mag + (255,), stroke_width=4, stroke_fill=(0, 0, 0, 255))
d.text((110, 540), "A RACCOON FIGHTING AN IGUANA, FILMED BY A PLAYER", font=font(58), fill=white + (255,))
d.text((110, 630), "Link in the description. None of their footage is used here.", font=font(40), fill=(190, 196, 225, 255))
chip(d, 110, 760, "COMMUNITY DISCOVERY", 46)
im.save(P / "s11.jpg", quality=92)

# beat 12: the Skunk Ape, three claims from one source
im, d = base(FR / "golden_marsh.jpg", 0.78)
head(d, "THE SKUNK APE - ONE GUIDE, THREE CLAIMS")
for i, part in enumerate(("EATS A DEER", "VANISHES WHEN CHASED", "TREES THAT KNOCK YOU OUT")):
    y = 260 + i * 190
    d.rounded_rectangle((70, y, 1850, y + 160), 16, fill=(7, 6, 13, 215))
    d.text((110, y + 40), part, font=font(80), fill=white + (255,))
    chip(d, 1500, y + 50, "UNVERIFIED", 36)
d.text((110, 860), "Source: one guide (gtaviceguides.com). Real-world skunk ape: Florida folklore.", font=font(36),
       fill=(190, 196, 225, 255))
credit(d, "CLIP: Rockstar Games (official video) - atmosphere, not the claim")
im.save(P / "s12.jpg", quality=92)

# beat 13: the scoreboard
im, d = base()
head(d, "THE SCOREBOARD")
cols = [("CONFIRMED", "IN ROCKSTAR'S FOOTAGE", ["Flamingos", "White wading birds", "Alligators (3 shots)", "Two seagulls", "Green iguana"]),
        ("COMMUNITY DISCOVERY", "FOUND BY PLAYERS", ["Raccoon vs iguana", "Cane toads (guide)", "Macaques (guide)"]),
        ("UNVERIFIED", "GUIDES ONLY, NO VIDEO", ["Gators attack swimmers", "Black panther", "Unique swamp gator", "Pristine pelts", "Skunk Ape"])]
for i, (lab, sub, items) in enumerate(cols):
    x = 70 + i * 610
    d.rounded_rectangle((x, 160, x + 580, 930), 18, fill=(12, 14, 28, 235), outline=COL[lab] + (255,), width=4)
    d.text((x + 30, 190), lab if lab != "COMMUNITY DISCOVERY" else "COMMUNITY", font=font(56), fill=COL[lab] + (255,))
    d.text((x + 30, 265), sub, font=font(30), fill=(190, 196, 225, 255))
    for k, it in enumerate(items):
        d.text((x + 30, 340 + k * 112), it.upper(), font=font(46), fill=white + (255,))
im.save(P / "s13.jpg", quality=92)

# beat 14: end screen - left and right kept empty for YouTube's end-screen elements
im, d = base()
for x0 in (110, 1130):
    d.rounded_rectangle((x0, 330, x0 + 680, 712), 18, outline=(60, 66, 100, 255), width=4)
d.text((960 - d.textlength("YOUR CLIP?", font=font(120)) / 2, 110), "YOUR CLIP?", font=font(120), fill=white + (255,),
       stroke_width=4, stroke_fill=(0, 0, 0, 255))
line = "Send it with the place. Checked frame by frame, your name on screen."
d.text((960 - d.textlength(line, font=font(40)) / 2, 790), line, font=font(40), fill=(190, 196, 225, 255))
im.save(P / "s14.jpg", quality=92)
print("graphic boards written")
