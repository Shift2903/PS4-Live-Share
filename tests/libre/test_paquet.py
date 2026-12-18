"""Barrière avant tout essai console : les programmes envoyés au chargeur de GoldHEN sont ceux déjà validés sur la PS4
(icône 01.02, 17/12/2026), à l'octet près. Depuis Live Share Libre 01.02, l'application (eboot.bin) a le droit de changer,
mais seulement vers une version listée dans EBOOTS, avec l'état de son essai sur la console.
Usage : python tests/libre/test_paquet.py [dossier du paquet] [fichier .pkg]"""
import hashlib, re, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; P = Path(sys.argv[1]) if len(sys.argv) > 1 else R / "emitter/build/libre/paquet"; KO = 0
EBOOTS = {"d436a6504b589b4119cf5bb731351802dccbf48ca83faba2d23283b554dd0e8d": "icône 01.02 et Libre 01.01 : validée sur la console",
          "11d3b5bb08390325f2cd0219e11756526280090f17bc858442b0db517b8ccaf9": "Libre 01.02 (touche Triangle, trois langues) : JAMAIS lancée sur la console"}
VALIDE = {"assets/pbs.elf": "7908b2c5554d2e0541528cb62aae07c211029ec62776342cf7776e3b2526bb34",
          "assets/emetteur.elf": "9eb58fa75fe623dafad4f948e06f0974c4c9d6489c4d4daa84b99e9e6dcb8808", "assets/arret.elf": "739493e509ff65e1c319290fb87dbcf9db78f6ffbaa6890781995115b0b0a2c5",
          "sce_module/libc.prx": "39ad53672bb0b14895f8465eb1619478ab935f5afe5dbf69c15f02cfc0a75ce6", "sce_module/libSceFios2.prx": "3f8236c5996cf8e9917b8d27706d9743f6603d89de3b9859eacbb9f466b19c01",
          "sce_sys/about/right.sprx": "e3416f9c6152276b494982baf7b65ebcd8052274ffc42f95a776318022842b64"}
DONNEES = re.compile(r"assets/ecran[0-7](-(fr|en|es))?\.img|sce_sys/(icon0\.png|param\.sfo)|pkg\.gp4")
def ok(c, t, plus=""): global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {t}" + ("" if c else f" : {plus}"))
f = {x.relative_to(P).as_posix(): x.read_bytes() for x in P.rglob("*") if x.is_file()}
e = hashlib.sha256(f.get("eboot.bin", b"")).hexdigest(); ok(e in EBOOTS, "application connue (eboot.bin)", e)
if e in EBOOTS: print(f"         -> {EBOOTS[e]}")
for n, h in VALIDE.items(): ok(n in f and hashlib.sha256(f[n]).hexdigest() == h, f"{n} identique à la 01.02", "absent" if n not in f else "différent")
trop = [n for n in f if n not in VALIDE and n != "eboot.bin" and not DONNEES.fullmatch(n)]; ok(not trop, "aucun autre programme", trop)
code = [n for n, d in f.items() if n not in VALIDE and n != "eboot.bin" and d[:4] in (b"\x7fELF", b"\x4f\x15\x3d\x1d")]; ok(not code, "aucun code caché dans les images", code)
for n in (x for x in f if x.startswith("assets/ecran")):                       # l'application fait confiance à ces images : elles doivent être entières
    d = f[n]; ok((len(d) - 768) % 3 == 0 and sum(d[i] | d[i + 1] << 8 for i in range(768, len(d), 3)) == 1920 * 1080, f"{n} : image complète")
ok(sum(x.startswith("assets/ecran") for x in f) in (8, 24), "les 8 écrans sont là (ou 8 par langue)"); gp4 = f.get("pkg.gp4", b"").decode("utf-8", "replace"); liste = set(re.findall(r'targ_path="([^"]+)"', gp4))
ok(liste == set(f) - {"pkg.gp4"}, "le PKG est fait exactement de ces fichiers", liste ^ (set(f) - {"pkg.gp4"}))
print(f"\nRésultat : {KO} échec(s)."); sys.exit(min(KO, 100))
