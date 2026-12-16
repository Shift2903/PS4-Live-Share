"""Fabrique les écrans et l'icône. Usage : images.py <dossier assets> <icon0.png> <dossier aperçus> <version>"""
import struct, sys
from itertools import groupby
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
A, ICO, AP = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); F = "C:/Windows/Fonts/"; ft = lambda n, t: ImageFont.truetype(F + n, t)
FOND, BLANC, GRIS = (16, 20, 34), (245, 247, 252), (160, 170, 190); VERT, BLEU, ROUGE, ORANGE = (52, 199, 120), (80, 150, 255), (240, 80, 80), (245, 165, 60)
ECRANS = [   # même ordre que ls_ecran
 (BLEU, "Démarrage…", ["Ne ferme pas cette page.", "Ça prend moins d'une minute."], ""),
 (VERT, "Live Share est lancé", ["Ton écran est envoyé.", "Appuie sur PS, puis lance ton jeu."], "Rond : arrêter le partage"),
 (GRIS, "Live Share est arrêté", ["Ton écran n'est plus envoyé."], "Croix : relancer"),
 (ORANGE, "GoldHEN n'a pas pris le programme", ["Vérifie que GoldHEN et son option BinLoader sont actifs.", "Si ça recommence, redémarre la console."], "Croix : réessayer"),
 (ORANGE, "Redémarre la console", ["La capture ne peut pas repartir.", "Redémarre, réactive GoldHEN, puis rouvre Live Share."], ""),
 (ORANGE, "Envoi non confirmé", ["La capture marche, mais je ne peux pas", "confirmer l'état de l'envoi."], "Croix : réessayer     Rond : arrêter"),
 (ORANGE, "La capture s'est arrêtée", ["Ton écran n'est plus envoyé."], "Croix : relancer"),
 (ROUGE, "Application incomplète", ["Il faut réinstaller Live Share."], "")]
def logo(d, x, y, t, c):
    d.rounded_rectangle((x, y, x + t, y + t * .66), t * .09, outline=BLANC, width=max(4, int(t * .05))); r = t * .13; cx, cy = x + t / 2, y + t * .33
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c); d.line((x + t * .3, y + t * .82, x + t * .7, y + t * .82), fill=BLANC, width=max(4, int(t * .05)))
for p in (A, AP, ICO.parent): p.mkdir(parents=True, exist_ok=True)
for n, (c, titre, lignes, touches) in enumerate(ECRANS):
    i = Image.new("RGB", (1920, 1080), FOND); d = ImageDraw.Draw(i); d.rectangle((0, 0, 1920, 14), fill=c); logo(d, 840, 170, 240, c)
    d.text((960, 500), titre, font=ft("segoeuib.ttf", 92), fill=BLANC, anchor="mm")
    for k, l in enumerate(lignes): d.text((960, 640 + 70 * k), l, font=ft("segoeui.ttf", 50), fill=GRIS, anchor="mm")
    d.text((1880, 1040), sys.argv[4], font=ft("segoeui.ttf", 28), fill=GRIS, anchor="rs")
    if touches: d.text((960, 940), touches, font=ft("segoeuib.ttf", 46), fill=c, anchor="mm")
    q = i.quantize(256, dither=0); pal = bytes(q.getpalette()[:768]).ljust(768, b"\0"); o = bytearray(pal); px = q.tobytes()
    for v, g in groupby(px):
        k = sum(1 for _ in g)
        while k: m = min(k, 65535); o += struct.pack("<HB", m, v); k -= m
    (A / f"ecran{n}.img").write_bytes(o); rel = bytearray(); [rel.extend(bytes([o[p + 2]]) * (o[p] | o[p + 1] << 8)) for p in range(768, len(o), 3)]; assert bytes(rel) == px
    i.resize((960, 540)).save(AP / f"ecran{n}.png")
i = Image.new("RGB", (512, 512), FOND); d = ImageDraw.Draw(i); logo(d, 106, 90, 300, ROUGE); d.text((256, 420), "Live Share", font=ft("segoeuib.ttf", 72), fill=BLANC, anchor="mm"); i.save(ICO)
