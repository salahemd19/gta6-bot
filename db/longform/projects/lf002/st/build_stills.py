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
COL = {"CONFIRMÉ": cyan, "DÉCOUVERTE COMMUNAUTÉ": mag, "NON VÉRIFIÉ": amber, "CONFORME À LA FLORIDE": cyan}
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
    head(d, "LEONIDA  VS  FLORIDE")
    fr = Image.open(frame).convert("RGB")
    if crop:
        fr = fr.crop(crop)
    fr = fr.resize((900, 506), Image.LANCZOS)
    im.paste(fr, (70, 200))
    d.rectangle((70, 200, 970, 706), outline=(60, 66, 100, 255), width=4)
    d.text((70, 140), "DANS LE JEU - IMAGES DE ROCKSTAR", font=font(34), fill=GREY)
    d.text((70, 726), game_tag, font=font(40), fill=white + (255,))
    d.text((70, 786), "Image : Rockstar Games (vidéo officielle)", font=font(28), fill=GREY)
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


# beat 2: the rule of the video
im, d = base()
head(d, "LA RÈGLE DE CETTE VIDÉO")
d.text((110, 170), "LEONIDA", font=font(110), fill=white + (255,))
d.text((110, 300), "Uniquement les images de Rockstar :", font=font(46), fill=GREY)
d.text((110, 360), "les 6 plans d'animaux comptés", font=font(46), fill=GREY)
for i, n in enumerate(("store_gator", "pool_gator", "flamingos", "iguana")):
    t = Image.open(FR / f"{n}.jpg").convert("RGB").resize((380, 214), Image.LANCZOS)
    xx, yy = 110 + (i % 2) * 410, 470 + (i // 2) * 244
    im.paste(t, (xx, yy))
    d.rectangle((xx, yy, xx + 380, yy + 214), outline=(60, 66, 100, 255), width=3)
d.line((990, 170, 990, 950), fill=(60, 66, 100, 255), width=4)
d.text((1060, 170), "FLORIDE", font=font(110), fill=cyan + (255,))
for i, t in enumerate(("Agences de la faune", "Scientifiques", "Presse", "", "Chaque fait daté,", "à l'écran et", "en description")):
    d.text((1060, 330 + i * 70), t, font=font(54), fill=white + (255,) if i < 3 else GREY)
d.text((110, 960), "Images : Rockstar Games (vidéos officielles)", font=font(28), fill=GREY)
im.save(P / "s02.jpg", quality=92)

split(FR / "pool_gator.jpg", P / "s03.jpg", "TRAILER 1 - 0:42 - POST SUR LE RÉSEAU DU JEU", "8 700+",
      ["alligators nuisibles capturés dans l'État en 2024.",
       "Nuisible : en général 1,20 m ou plus, et jugé menaçant pour les personnes, les animaux ou les biens."],
      "données FWC via WKMG News 6, 11 juin 2026 ; programme FWC Statewide Nuisance Alligator")
split(FR / "store_gator.jpg", P / "s04.jpg", "TRAILER 1 - 0:47 - CAMÉRA DE SURVEILLANCE", "JACKSONVILLE, 2018",
      ["Un homme entre dans une supérette avec un alligator vivant.",
       "La vidéo devient virale. La commission de la faune enquête."],
      "Global News et WKMG News 6, 2018. Leur vidéo n'est pas montrée ici.")
split(FR / "flamingos.jpg", P / "s05.jpg", "TRAILER 1 - 0:20 - LA ZONE HUMIDE", "101 FLAMANTS",
      ["flamants roses sauvages comptés en Floride, février 2024.",
       "Ramenés par l'ouragan Idalia, août 2023. Chassés autrefois par le commerce des plumes et l'assèchement des Everglades."],
      "Audubon Florida, 6 mai 2024 et 2023")
split(FR / "iguana.jpg", P / "s06.jpg", "TRAILER DE LANCEMENT - 0:20", "5 195",
      ["iguanes verts engourdis par le froid ramassés en deux jours, février 2026.",
       "Une espèce invasive. Pendant deux jours, aucun permis n'était nécessaire."],
      "communiqué FWC et WUSF, 4 févr. 2026")

# beat 7: two animals in no trailer
im, d = base()
head(d, "DANS AUCUN TRAILER - MAIS BIEN RÉELS EN FLORIDE")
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

# beat 8: scoreboard
im, d = base()
head(d, "LE BILAN - PLANS DE ROCKSTAR VS VRAIE FLORIDE")
rows = [("pool_gator", "ALLIGATOR EN PISCINE", "8 700+ capturés en 2024"),
        ("store_gator", "ALLIGATOR EN MAGASIN", "Jacksonville, 2018 - apporté par un homme"),
        ("flamingos", "FLAMANTS ROSES", "101 comptés, févr. 2024"),
        ("iguana", "IGUANE VERT", "5 195 ramassés, févr. 2026")]
for i, (n, what, fact) in enumerate(rows):
    y = 130 + i * 175
    t = Image.open(FR / f"{n}.jpg").convert("RGB").resize((290, 163), Image.LANCZOS)
    im.paste(t, (70, y))
    d.text((400, y + 18), what, font=font(60), fill=white + (255,))
    d.text((400, y + 98), fact, font=font(38), fill=GREY)
    chip(d, 1330, y + 50, "CONFORME À LA FLORIDE", 32)
d.text((70, 850), "COMPORTEMENT EN JEU : NON JUGÉ - PAS ENCORE DE GAMEPLAY", font=font(54), fill=amber + (255,))
d.text((70, 920), "Images : Rockstar Games (vidéos officielles)", font=font(26), fill=GREY)
im.save(P / "s08.jpg", quality=92)

# beat 9: end screen
im, d = base()
for x0 in (110, 1130):
    d.rounded_rectangle((x0, 330, x0 + 680, 712), 18, outline=(60, 66, 100, 255), width=4)
d.text((960 - d.textlength("VOTRE CLIP ?", font=font(120)) / 2, 110), "VOTRE CLIP ?", font=font(120), fill=white + (255,),
       stroke_width=4, stroke_fill=(0, 0, 0, 255))
line = "Un alligator en piscine, un iguane, des flamants. Envoyez-le avec l'endroit."
d.text((960 - d.textlength(line, font=font(40)) / 2, 790), line, font=font(40), fill=GREY)
im.save(P / "s09.jpg", quality=92)
print("lf002 boards written")
