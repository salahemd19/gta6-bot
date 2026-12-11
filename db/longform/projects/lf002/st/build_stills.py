"""lf002 boards (gameplay rebuild, 11 Dec 2026): a real GTA 6 gameplay frame filmed by a player (credited) on the
left, the dated real-Florida fact on the right. No Rockstar trailer image is used (owner rule).

Run from the worktree root:  PYTHONUTF8=1 python db/longform/projects/lf002/st/build_stills.py
Game frames are grabbed from the reviewed library clips (their review crop applied). No real-world photo or video is
used: real facts are text with their source and date.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw  # noqa: E402

from longform import common as C  # noqa: E402
from longform import footage as FT  # noqa: E402
from longform.thumbs import font, hexrgb  # noqa: E402

P = Path(__file__).resolve().parent
LIB = FT.load()["clips"]
TMP = Path(tempfile.mkdtemp())
brand = C.cfg()["brand"]
cyan, mag, white, amber = (hexrgb(brand[k]) for k in ("cyan", "magenta", "white", "amber"))
COL = {"CONFIRMÉ": cyan, "DÉCOUVERTE COMMUNAUTÉ": mag, "NON VÉRIFIÉ": amber, "CONFORME À LA FLORIDE": cyan,
       "PAS DE CHIFFRE": amber, "CLIP MANQUANT": amber, "SPOILER LÉGER": mag}
GREY = (190, 196, 225, 255)


def frame(cid, t):
    """A frame of a reviewed library clip at t seconds, with the review crop applied."""
    e = LIB[cid]
    out = TMP / f"{cid}_{t}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", FT.media_for(cid), "-frames:v", "1", str(out)], check=True)
    im = Image.open(out).convert("RGB")
    c = FT.crop_px(e)
    return im.crop((c[0], c[1], c[0] + c[2], c[1] + c[3])) if c else im


def credit(cid):
    return LIB[cid]["attribution"]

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


def split(cid, t, out, game_tag, big, lines, source, chip_label="CONFORME À LA FLORIDE"):
    """Left: a gameplay frame filmed by a player (credited). Right: the real-Florida fact, its words, its source."""
    im, d = base()
    head(d, "LEONIDA  VS  FLORIDE")
    fr = frame(cid, t).resize((900, 506), Image.LANCZOS)
    im.paste(fr, (70, 200))
    d.rectangle((70, 200, 970, 706), outline=(60, 66, 100, 255), width=4)
    d.text((70, 140), "DANS LE JEU - VRAI GAMEPLAY", font=font(34), fill=GREY)
    d.text((70, 726), game_tag, font=font(40), fill=white + (255,))
    d.text((70, 786), "Gameplay : " + credit(cid), font=font(28), fill=GREY)
    chip(d, 70, 850, chip_label, 34)
    x = 1030
    d.text((x, 140), "DANS LA VRAIE FLORIDE", font=font(34), fill=GREY)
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
    for row in wrap(d, "SOURCE : " + source, sf, 830):
        d.text((x, y), row, font=sf, fill=GREY)
        y += 38
    im.save(out, quality=92)


SPEED = "tw-SaltyNurturingLemurTheTarFu-3ej0bUCgdkgqGxkT"
SEAPLANE = "tw-EmpathicTastySoybeanEagleEye-I46gZj8fCiwRlV_9"
SHARKS = "tw-OpenPuzzledSowPrimeMe-P3fyzXwmOY3JOfbW"
GATOR = "clip_01M9602EJTK62V4A8JM4NNPSXX"
POOL = "clip_01M8J3XHVB4174ZS59VEC1C2N4"
FLAMINGO = "clip_01M971FS3YW10QXJETBSRRFAJM"
DEER = "clip_01M8M1KKZZDH3GRE48AV8TB0X0"

# beat 2: the rule of the video
im, d = base()
head(d, "LA RÈGLE DE CETTE VIDÉO")
d.text((110, 170), "LEONIDA", font=font(110), fill=white + (255,))
d.text((110, 300), "Uniquement du vrai gameplay,", font=font(46), fill=GREY)
d.text((110, 360), "filmé par des joueurs, crédités", font=font(46), fill=GREY)
for i, (cid, t) in enumerate(((GATOR, 18), (SHARKS, 19), (SEAPLANE, 16), (DEER, 28))):
    th = frame(cid, t).resize((380, 214), Image.LANCZOS)
    xx, yy = 110 + (i % 2) * 410, 470 + (i // 2) * 244
    im.paste(th, (xx, yy))
    d.rectangle((xx, yy, xx + 380, yy + 214), outline=(60, 66, 100, 255), width=3)
d.line((990, 170, 990, 950), fill=(60, 66, 100, 255), width=4)
d.text((1060, 170), "FLORIDE", font=font(110), fill=cyan + (255,))
for i, t in enumerate(("Agences de la faune", "Scientifiques", "Presse", "", "Chaque fait daté,", "à l'écran et", "en description")):
    d.text((1060, 330 + i * 70), t, font=font(54), fill=white + (255,) if i < 3 else GREY)
d.text((110, 960), "Gameplay : " + ", ".join(credit(c) for c in (GATOR, SHARKS, SEAPLANE, DEER)), font=font(26), fill=GREY)
im.save(P / "s02.jpg", quality=92)

split(GATOR, 18, P / "s03.jpg", "LES MARAIS DE LEONIDA", "8 700+",
      ["alligators nuisibles capturés dans l'État en 2024."],
      "données FWC via WKMG News 6, 11 juin 2026 ; programme FWC Statewide Nuisance Alligator")
split(POOL, 21, P / "s04.jpg", "UNE PISCINE VIDE, UN MATELAS", "1,20 M",
      ["En général, un alligator est « nuisible » à partir d'1,20 m,",
       "s'il est jugé menaçant pour les personnes, les animaux ou les biens."],
      "programme FWC Statewide Nuisance Alligator, via WKMG News 6, 11 juin 2026")
split(FLAMINGO, 14, P / "s06.jpg", "DES FLAMANTS... EN PLASTIQUE", "101 FLAMANTS",
      ["flamants roses sauvages comptés en Floride, février 2024.",
       "Ramenés par l'ouragan Idalia, août 2023. Chassés autrefois par le commerce des plumes et l'assèchement des Everglades."],
      "Audubon Florida, 6 mai 2024 et 2023", chip_label="NON VÉRIFIÉ")

# beat 7: macaques and panther (text only, no game image)
im, d = base()
head(d, "ATTENDUS À LEONIDA - BIEN RÉELS EN FLORIDE")
rows = [("MACAQUES RHÉSUS", ["Relâchés à Silver Springs dans les années 1930 pour les touristes.",
                             "Environ 175 en 2015. 4 à 14 % des testés excrétaient l'herpès B."],
         "Emerging Infectious Diseases (CDC), févr. 2018", "DÉCOUVERTE COMMUNAUTÉ", "À LEONIDA : SELON DES GUIDES"),
        ("PANTHÈRE DE FLORIDE", ["Réelle, et fauve. Entre 120 et 230 adultes et jeunes estimés en 2017."],
         "US Fish and Wildlife Service, 22 févr. 2017", "NON VÉRIFIÉ", "À LEONIDA : « PANTHÈRE NOIRE », SANS VIDÉO")]
for i, (name, facts, src, lab, game) in enumerate(rows):
    y = 140 + i * 390
    d.rounded_rectangle((70, y, 1850, y + 360), 18, fill=(12, 14, 28, 235), outline=(60, 66, 100, 255), width=3)
    d.text((110, y + 25), name, font=font(80), fill=white + (255,))
    yy = y + 135
    for ln in facts:
        d.text((110, yy), ln, font=font(42), fill=white + (255,))
        yy += 58
    d.text((110, yy + 8), "SOURCE : " + src, font=font(28), fill=GREY)
    d.text((1300, y + 50), game, font=font(30), fill=GREY)
    chip(d, 1300, y + 105, lab, 34)
im.save(P / "s07.jpg", quality=92)

# beat 8: the iguana, no clean player clip yet
im, d = base()
head(d, "LEONIDA  VS  FLORIDE")
d.text((70, 140), "DANS LE JEU - VRAI GAMEPLAY", font=font(34), fill=GREY)
d.rounded_rectangle((70, 200, 970, 706), 18, fill=(12, 14, 28, 235), outline=amber + (255,), width=4)
for i, ln in enumerate(("AUCUN CLIP NET", "D'IGUANE POUR L'INSTANT", "", "Vous l'avez filmé ?", "Envoyez-le-nous.")):
    f = font(64 if i < 2 else 46)
    d.text((520 - d.textlength(ln, font=f) / 2, 260 + i * 84), ln, font=f, fill=(amber if i < 2 else white) + (255,))
chip(d, 70, 760, "CLIP MANQUANT", 34)
x = 1030
d.text((x, 140), "DANS LA VRAIE FLORIDE", font=font(34), fill=GREY)
d.text((x, 190), "5 195", font=font(118), fill=cyan + (255,), stroke_width=3, stroke_fill=(0, 0, 0, 255))
y = 380
for ln in ("iguanes verts engourdis par le froid ramassés en deux jours, février 2026.",
           "Une espèce invasive. Pendant deux jours, aucun permis n'était nécessaire."):
    for row in wrap(d, ln, font(44), 830):
        d.text((x, y), row, font=font(44), fill=white + (255,))
        y += 58
    y += 14
d.text((x, 850), "SOURCE : communiqué FWC et WUSF, 4 févr. 2026", font=font(28), fill=GREY)
im.save(P / "s08.jpg", quality=92)

# beat 9: scoreboard
im, d = base()
head(d, "LE BILAN - VRAI GAMEPLAY VS VRAIE FLORIDE")
rows = [(GATOR, 18, "ALLIGATORS DES MARAIS", "8 700+ capturés en 2024", "CONFORME À LA FLORIDE"),
        (POOL, 21, "ALLIGATOR EN PISCINE", "nuisible dès 1,20 m", "CONFORME À LA FLORIDE"),
        (SHARKS, 19, "REQUINS", "aucun chiffre comparable trouvé", "PAS DE CHIFFRE"),
        (FLAMINGO, 14, "FLAMANTS ROSES", "101 sauvages en Floride ; vivants en jeu ?", "NON VÉRIFIÉ"),
        (None, 0, "IGUANE VERT", "5 195 ramassés, févr. 2026", "CLIP MANQUANT")]
for i, (cid, t, what, fact, lab) in enumerate(rows):
    y = 120 + i * 158
    if cid:
        im.paste(frame(cid, t).resize((256, 144), Image.LANCZOS), (70, y))
    else:
        d.rounded_rectangle((70, y, 326, y + 144), 10, fill=(12, 14, 28, 235), outline=amber + (255,), width=3)
        d.text((198 - d.textlength("?", font=font(90)) / 2, y + 18), "?", font=font(90), fill=amber + (255,))
    d.text((370, y + 14), what, font=font(54), fill=white + (255,))
    d.text((370, y + 86), fact, font=font(36), fill=GREY)
    chip(d, 1330, y + 44, lab, 30)
d.text((70, 930), "Gameplay : " + ", ".join(credit(c) for c in (GATOR, POOL, SHARKS, FLAMINGO)), font=font(26), fill=GREY)
im.save(P / "s09.jpg", quality=92)

# beat 10: end screen
im, d = base()
for x0 in (110, 1130):
    d.rounded_rectangle((x0, 330, x0 + 680, 712), 18, outline=(60, 66, 100, 255), width=4)
d.text((960 - d.textlength("VOTRE CLIP ?", font=font(120)) / 2, 110), "VOTRE CLIP ?", font=font(120), fill=white + (255,),
       stroke_width=4, stroke_fill=(0, 0, 0, 255))
line = "Un flamant vivant, un iguane, une panthère noire. Envoyez-le avec l'endroit."
d.text((960 - d.textlength(line, font=font(40)) / 2, 790), line, font=font(40), fill=GREY)
im.save(P / "s10.jpg", quality=92)
print("lf002 boards written")
