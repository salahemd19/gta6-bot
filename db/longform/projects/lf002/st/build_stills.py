"""lf002 boards: Rockstar's official frame on the left, the dated real-Florida fact on the right.

Run from the worktree root:  PYTHONUTF8=1 python db/longform/projects/lf002/st/build_stills.py
Game frames are lf001's (th/frames, extracted from Rockstar's official videos). No real-world photo or video is
used: real facts are text with their source and date.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw  # noqa: E402

from longform import common as C  # noqa: E402
from longform.thumbs import font, hexrgb  # noqa: E402

P = Path(__file__).resolve().parent
FR = ROOT / "db" / "longform" / "projects" / "lf001" / "th" / "frames"
brand = C.cfg()["brand"]
cyan, mag, white, amber = (hexrgb(brand[k]) for k in ("cyan", "magenta", "white", "amber"))
COL = {"CONFIRMED": cyan, "COMMUNITY DISCOVERY": mag, "UNVERIFIED": amber, "MATCHES REAL FLORIDA": cyan}
GREY = (190, 196, 225, 255)


def base():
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
    d.text((70, 50), text, font=font(44), fill=cyan + (255,))


def wrap(d, text, f, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + [cur] if cur else lines


def split(frame, out, game_tag, big, lines, source, crop=None):
    """Left: Rockstar's frame (credited). Right: the real-Florida fact, its words, its source."""
    im, d = base()
    head(d, "LEONIDA  VS  FLORIDA")
    fr = Image.open(frame).convert("RGB")
    if crop:
        fr = fr.crop(crop)
    fr = fr.resize((900, 506), Image.LANCZOS)
    im.paste(fr, (70, 200))
    d.rectangle((70, 200, 970, 706), outline=(60, 66, 100, 255), width=4)
    d.text((70, 140), "IN THE GAME - ROCKSTAR'S FOOTAGE", font=font(34), fill=GREY)
    d.text((70, 726), game_tag, font=font(40), fill=white + (255,))
    d.text((70, 786), "Frame: Rockstar Games (official video)", font=font(28), fill=GREY)
    x = 1030
    d.text((x, 140), "IN REAL FLORIDA", font=font(34), fill=GREY)
    fb = font(118)
    while d.textlength(big, font=fb) > 840:
        fb = font(fb.size - 6)
    d.text((x, 190), big, font=fb, fill=cyan + (255,), stroke_width=3, stroke_fill=(0, 0, 0, 255))
    y = 190 + fb.size + 40
    f = font(44)
    for ln in lines:
        for row in wrap(d, ln, f, 830):
            d.text((x, y), row, font=f, fill=white + (255,))
            y += 58
        y += 14
    sf = font(28)
    y = max(y + 10, 820)
    for row in wrap(d, "SOURCE: " + source, sf, 830):
        d.text((x, y), row, font=sf, fill=GREY)
        y += 38
    im.save(out, quality=92)


# beat 2: the rule of the video
im, d = base()
head(d, "THIS VIDEO'S RULE")
d.text((110, 170), "LEONIDA", font=font(110), fill=white + (255,))
d.text((110, 300), "Only Rockstar's own footage:", font=font(46), fill=GREY)
d.text((110, 360), "the 6 animal shots we counted", font=font(46), fill=GREY)
for i, n in enumerate(("store_gator", "pool_gator", "flamingos", "iguana")):
    t = Image.open(FR / f"{n}.jpg").convert("RGB").resize((380, 214), Image.LANCZOS)
    xx, yy = 110 + (i % 2) * 410, 470 + (i // 2) * 244
    im.paste(t, (xx, yy))
    d.rectangle((xx, yy, xx + 380, yy + 214), outline=(60, 66, 100, 255), width=3)
d.line((990, 170, 990, 950), fill=(60, 66, 100, 255), width=4)
d.text((1060, 170), "FLORIDA", font=font(110), fill=cyan + (255,))
for i, t in enumerate(("Wildlife agencies", "Scientists", "News reports", "", "Every fact dated,", "on screen and in", "the description")):
    d.text((1060, 330 + i * 70), t, font=font(54), fill=white + (255,) if i < 3 else GREY)
d.text((110, 960), "Frames: Rockstar Games (official videos)", font=font(28), fill=GREY)
im.save(P / "s02.jpg", quality=92)

split(FR / "pool_gator.jpg", P / "s03.jpg", "TRAILER 1 - 0:42 - IN-GAME SOCIAL POST", "8,700+",
      ["nuisance alligators captured statewide in 2024.",
       "A nuisance: usually 4 feet or longer, and believed to threaten people, pets or property."],
      "FWC records via WKMG News 6, 11 Jun 2026; FWC Statewide Nuisance Alligator Program")
split(FR / "store_gator.jpg", P / "s04.jpg", "TRAILER 1 - 0:47 - SECURITY CAMERA", "JACKSONVILLE, 2018",
      ["A man walked into a convenience store carrying a live alligator.",
       "The video went viral. The wildlife commission investigated."],
      "Global News and WKMG News 6, 2018. Their video is not shown here.")
split(FR / "flamingos.jpg", P / "s05.jpg", "TRAILER 1 - 0:20 - THE WETLAND", "101 FLAMINGOS",
      ["wild American flamingos counted in Florida, February 2024.",
       "Blown back in by Hurricane Idalia, August 2023. Pushed out long ago by the feather trade and the drained Everglades."],
      "Audubon Florida, 6 May 2024 and 2023")
split(FR / "iguana.jpg", P / "s06.jpg", "LAUNCH TRAILER - 0:20", "5,195",
      ["cold-stunned green iguanas collected in two days, February 2026.",
       "An invasive species. For two days, no permit was needed to bring them in."],
      "FWC news release and WUSF, 4 Feb 2026")

# beat 7: two animals in no trailer
im, d = base()
head(d, "NOT IN ANY TRAILER - BUT REAL FLORIDA")
rows = [("RHESUS MACAQUES", ["Released at Silver Springs in the 1930s to draw tourists.",
                             "About 175 in 2015. 4-14% of those sampled shed herpes B virus."],
         "Emerging Infectious Diseases (CDC), Feb 2018", "COMMUNITY DISCOVERY", "IN LEONIDA: GUIDES SAY SO"),
        ("FLORIDA PANTHER", ["Real, and tan. An estimated 120 to 230 adults and young in 2017."],
         "US Fish and Wildlife Service, 22 Feb 2017", "UNVERIFIED", "IN LEONIDA: A 'BLACK PANTHER', NO VIDEO")]
for i, (name, facts, src, lab, game) in enumerate(rows):
    y = 140 + i * 390
    d.rounded_rectangle((70, y, 1850, y + 360), 18, fill=(12, 14, 28, 235), outline=(60, 66, 100, 255), width=3)
    d.text((110, y + 25), name, font=font(80), fill=white + (255,))
    yy = y + 135
    for ln in facts:
        d.text((110, yy), ln, font=font(42), fill=white + (255,))
        yy += 58
    d.text((110, yy + 8), "SOURCE: " + src, font=font(28), fill=GREY)
    d.text((1300, y + 50), game, font=font(30), fill=GREY)
    chip(d, 1300, y + 105, lab, 34)
im.save(P / "s07.jpg", quality=92)

# beat 8: scoreboard
im, d = base()
head(d, "THE SCOREBOARD - ROCKSTAR'S SHOTS VS REAL FLORIDA")
rows = [("pool_gator", "ALLIGATOR IN A POOL", "8,700+ captured in 2024"),
        ("store_gator", "ALLIGATOR IN A STORE", "Jacksonville, 2018 - carried in"),
        ("flamingos", "FLAMINGOS", "101 counted, Feb 2024"),
        ("iguana", "GREEN IGUANA", "5,195 collected, Feb 2026")]
for i, (n, what, fact) in enumerate(rows):
    y = 130 + i * 175
    t = Image.open(FR / f"{n}.jpg").convert("RGB").resize((290, 163), Image.LANCZOS)
    im.paste(t, (70, y))
    d.text((400, y + 18), what, font=font(60), fill=white + (255,))
    d.text((400, y + 98), fact, font=font(38), fill=GREY)
    chip(d, 1370, y + 50, "MATCHES REAL FLORIDA", 32)
d.text((70, 850), "IN-GAME BEHAVIOUR: NOT JUDGED - NO GAMEPLAY YET", font=font(54), fill=amber + (255,))
d.text((70, 920), "Frames: Rockstar Games (official videos)", font=font(26), fill=GREY)
im.save(P / "s08.jpg", quality=92)

# beat 9: end screen
im, d = base()
for x0 in (110, 1130):
    d.rounded_rectangle((x0, 330, x0 + 680, 712), 18, outline=(60, 66, 100, 255), width=4)
d.text((960 - d.textlength("YOUR CLIP?", font=font(120)) / 2, 110), "YOUR CLIP?", font=font(120), fill=white + (255,),
       stroke_width=4, stroke_fill=(0, 0, 0, 255))
line = "A gator in a pool, an iguana, a flamingo flock. Send it with the place."
d.text((960 - d.textlength(line, font=font(40)) / 2, 790), line, font=font(40), fill=GREY)
im.save(P / "s09.jpg", quality=92)
print("lf002 boards written")
