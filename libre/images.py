"""Live Share Libre : écrans en français, anglais et espagnol (ecranN-fr.img, -en, -es) et l'icône.
Copie de icone-ps4/images.py, qui reste celle de l'icône d'origine. Usage : images.py <dossier assets> <icon0.png> <dossier aperçus> <version>"""
import struct, sys
from itertools import groupby
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
A, ICO, AP = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); F = "C:/Windows/Fonts/"; ft = lambda n, t: ImageFont.truetype(F + n, t)
FOND, BLANC, GRIS = (16, 20, 34), (245, 247, 252), (160, 170, 190); VERT, BLEU, ROUGE, ORANGE = (52, 199, 120), (80, 150, 255), (240, 80, 80), (245, 165, 60)
TEXTES = {   # même ordre que ls_ecran
 "fr": [("Démarrage…", ["Ne ferme pas cette page.", "Ça prend moins d'une minute."], ""),
        ("Live Share est lancé", ["Ton écran est envoyé.", "Appuie sur PS, puis lance ton jeu."], "Rond : arrêter le partage"),
        ("Live Share est arrêté", ["Ton écran n'est plus envoyé."], "Croix : relancer"),
        ("GoldHEN n'a pas pris le programme", ["Vérifie que GoldHEN et son option BinLoader sont actifs.", "Si ça recommence, redémarre la console."], "Croix : réessayer"),
        ("Redémarre la console", ["La capture ne peut pas repartir.", "Redémarre, réactive GoldHEN, puis rouvre Live Share."], ""),
        ("Envoi non confirmé", ["La capture marche, mais je ne peux pas", "confirmer l'état de l'envoi."], "Croix : réessayer     Rond : arrêter"),
        ("La capture s'est arrêtée", ["Ton écran n'est plus envoyé."], "Croix : relancer"),
        ("Application incomplète", ["Il faut réinstaller Live Share."], "")],
 "en": [("Starting…", ["Don't close this page.", "It takes less than a minute."], ""),
        ("Live Share is on", ["Your screen is being sent.", "Press PS, then start your game."], "Circle: stop sharing"),
        ("Live Share is stopped", ["Your screen is no longer sent."], "Cross: start again"),
        ("GoldHEN didn't take the program", ["Check that GoldHEN and its BinLoader option are on.", "If it happens again, restart the console."], "Cross: try again"),
        ("Restart the console", ["The capture can't start again.", "Restart, turn GoldHEN on again, then reopen Live Share."], ""),
        ("Sending not confirmed", ["The capture works, but I can't", "confirm that sending is working."], "Cross: try again     Circle: stop"),
        ("The capture has stopped", ["Your screen is no longer sent."], "Cross: start again"),
        ("App incomplete", ["Live Share needs to be reinstalled."], "")],
 "es": [("Iniciando…", ["No cierres esta página.", "Tarda menos de un minuto."], ""),
        ("Live Share está activo", ["Tu pantalla se está enviando.", "Pulsa PS y luego inicia tu juego."], "Círculo: dejar de compartir"),
        ("Live Share está detenido", ["Tu pantalla ya no se envía."], "Cruz: volver a iniciar"),
        ("GoldHEN no aceptó el programa", ["Comprueba que GoldHEN y su opción BinLoader están activos.", "Si vuelve a pasar, reinicia la consola."], "Cruz: reintentar"),
        ("Reinicia la consola", ["La captura no puede volver a empezar.", "Reinicia, reactiva GoldHEN y vuelve a abrir Live Share."], ""),
        ("Envío no confirmado", ["La captura funciona, pero no puedo", "confirmar el estado del envío."], "Cruz: reintentar     Círculo: detener"),
        ("La captura se ha detenido", ["Tu pantalla ya no se envía."], "Cruz: volver a iniciar"),
        ("Aplicación incompleta", ["Hay que reinstalar Live Share."], "")]}
TRIANGLE = {"fr": "Triangle : adresse de la console et test du PC", "en": "Triangle: console address and PC test",
            "es": "Triángulo: dirección de la consola y prueba del PC"}
COULEURS = [BLEU, VERT, GRIS, ORANGE, ORANGE, ORANGE, ORANGE, ROUGE]
def logo(d, x, y, t, c):
    d.rounded_rectangle((x, y, x + t, y + t * .66), t * .09, outline=BLANC, width=max(4, int(t * .05))); r = t * .13; cx, cy = x + t / 2, y + t * .33
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c); d.line((x + t * .3, y + t * .82, x + t * .7, y + t * .82), fill=BLANC, width=max(4, int(t * .05)))
for p in (A, AP, ICO.parent): p.mkdir(parents=True, exist_ok=True)
for lg, n, c, (titre, lignes, touches) in ((lg, n, COULEURS[n], e) for lg in TEXTES for n, e in enumerate(TEXTES[lg])):
    i = Image.new("RGB", (1920, 1080), FOND); d = ImageDraw.Draw(i); d.rectangle((0, 0, 1920, 14), fill=c); logo(d, 840, 170, 240, c)
    d.text((960, 500), titre, font=ft("segoeuib.ttf", 92), fill=BLANC, anchor="mm")
    for k, l in enumerate(lignes): d.text((960, 640 + 70 * k), l, font=ft("segoeui.ttf", 50), fill=GRIS, anchor="mm")
    d.text((1880, 1040), sys.argv[4], font=ft("segoeui.ttf", 28), fill=GRIS, anchor="rs")
    if touches: d.text((960, 940), touches, font=ft("segoeuib.ttf", 46), fill=c, anchor="mm")
    if n != 7: d.text((40, 1040), TRIANGLE[lg], font=ft("segoeui.ttf", 30), fill=GRIS, anchor="ls")
    q = i.quantize(256, dither=0); pal = bytes(q.getpalette()[:768]).ljust(768, b"\0"); o = bytearray(pal); px = q.tobytes()
    for v, g in groupby(px):
        k = sum(1 for _ in g)
        while k: m = min(k, 65535); o += struct.pack("<HB", m, v); k -= m
    (A / f"ecran{n}-{lg}.img").write_bytes(o); rel = bytearray(); [rel.extend(bytes([o[p + 2]]) * (o[p] | o[p + 1] << 8)) for p in range(768, len(o), 3)]; assert bytes(rel) == px
    i.resize((960, 540)).save(AP / f"ecran{n}-{lg}.png")
i = Image.new("RGB", (512, 512), FOND); d = ImageDraw.Draw(i); logo(d, 106, 90, 300, ROUGE); d.text((256, 420), "Live Share", font=ft("segoeuib.ttf", 72), fill=BLANC, anchor="mm"); i.save(ICO)
