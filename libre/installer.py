"""Live Share Libre, côté PC : prépare tout à la première utilisation, puis reçoit le direct.

  python libre/installer.py                     prépare ce qui manque, puis ouvre le lecteur
  python libre/installer.py --delai 2           change le délai (1, 2 ou 3 secondes) et l'envoie à la console
  python libre/installer.py --envoyer           renvoie les réglages sur la console
  python libre/installer.py --refaire           recrée les réglages et les mots de passe (les anciens sont gardés à côté)
  python libre/installer.py --reprendre FICHIER utilise les mots de passe d'un config.ini existant

Rien n'est changé dans Windows ni dans la box. Les mots de passe sont créés ici, jamais affichés, et restent sur ce PC et sur la console."""
import argparse, ftplib, hashlib, io, ipaddress, os, re, secrets, sys, time, urllib.request, zipfile
from pathlib import Path

R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / "hebergement/maison"))
import regarder
D = Path.home() / ".ps4-live-share/libre"; DOSSIER = "/data/ps4-live-share"
MTX = "1.22.1"; URL = f"https://github.com/bluenviron/mediamtx/releases/download/v{MTX}/mediamtx_v{MTX}_windows_amd64.zip"
SOMME = "6e089bab90e6bc95ac1493665935c27c6f0c317df085785f14ed704c366b80a2"


def demander(q, ok, erreur, lire=input):
    while True:
        r = lire(q + " ").strip()
        try:
            if (v := ok(r)) is not None: return v
        except ValueError: pass
        print(erreur)


def oui(r): return {"o": True, "oui": True, "n": False, "non": False}.get(r.lower())
def prive(r):
    """Adresse de la console : seulement sur le réseau de la maison, car l'envoi (FTP) n'est pas chiffré."""
    a = ipaddress.IPv4Address(r); return str(a) if a.is_private and not (a.is_loopback or a.is_unspecified or a.is_link_local) else None
def nom(r): return r if re.fullmatch(r"(?=.{4,200}$)([a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+[a-zA-Z0-9-]+", r) else None


def mediamtx(dossier, lire=input, telecharger=None):
    for f in (regarder.MEDIAMTX, dossier / f"mediamtx-{MTX}/mediamtx.exe"):
        if f.exists(): return f
    if not demander(f"Il manque MediaMTX {MTX}, le programme libre qui reçoit la vidéo.\nLe télécharger depuis {URL} ? (o/n)", oui, "Réponds o ou n.", lire): raise SystemExit("Sans MediaMTX, la réception ne peut pas marcher.")
    print("Téléchargement…", flush=True); d = telecharger() if telecharger else urllib.request.urlopen(URL, timeout=60).read()
    if hashlib.sha256(d).hexdigest() != SOMME: raise SystemExit("Le fichier téléchargé n'est pas celui attendu : il n'a pas été installé.")
    f.parent.mkdir(parents=True, exist_ok=True); t = f.with_suffix(".tmp"); t.write_bytes(zipfile.ZipFile(io.BytesIO(d)).read("mediamtx.exe")); os.replace(t, f); return f


def creer(hote, ancien=None):
    a = ancien or {}; v = {"SERVER_HOST": hote, "SERVER_PORT": a.get("SERVER_PORT", "8890"), "PUBLISH_PASS": a.get("PUBLISH_PASS") or secrets.token_hex(16), "SRT_PASSPHRASE": a.get("SRT_PASSPHRASE") or secrets.token_hex(16),
                           "SRT_KEY_LEN": "16", "SRT_LATENCY_MS": "3000", "PBS_HOST": "127.0.0.1", "PBS_PORT": "7520", "KEYFRAME_MS": "1000", "LOG_FILE": DOSSIER + "/emitter.log", "STOP_FILE": DOSSIER + "/stop"}
    return "# Live Share Libre. Contient des mots de passe : ne l'envoie à personne.\n" + "".join(f"{k}={x}\n" for k, x in v.items())


def mode(r): return {"1": 1, "2": 2}.get(r)
def choisir_adresse(lire=input):
    if demander("Où sera la console pendant le direct ?\n  1. sur la même box que ce PC\n  2. ailleurs, par Internet\nTon choix (1 ou 2) :", mode, "Tape 1 ou 2.", lire) == 1: return regarder.adresse_locale()
    print("\nPour Internet, il faut ouvrir un seul port dans la box de ce PC : UDP 8890 vers ce PC. Voir libre/README.md.")
    p = regarder.adresse_publique(); fixe = demander("As-tu un nom de domaine qui suit l'adresse de ta box ? (o/n)", oui, "Réponds o ou n.", lire)
    if fixe: return demander("Tape ce nom :", nom, "Ce n'est pas un nom valable (exemple : direct.mondomaine.fr).", lire)
    if not p: raise SystemExit("Adresse Internet de la box introuvable : vérifie la connexion.")
    print("L'adresse actuelle de ta box sera utilisée. Si elle change un jour, relance avec --refaire."); return p


def preparer(f, lire=input, refaire=False, reprendre=None):
    if f.exists() and not (refaire or reprendre): return False
    ancien = regarder.lire_reglages(reprendre) if reprendre else None; t = creer(ancien["SERVER_HOST"] if ancien else choisir_adresse(lire), ancien); f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists(): os.replace(f, f.with_name(time.strftime("config-avant-%Y%m%d-%H%M%S.ini")))
    f.write_text(t, encoding="utf-8", newline="\n"); print("Réglages et mots de passe prêts sur ce PC."); return True


def changer_delai(f, s):
    t, n = re.subn(r"(?m)^SRT_LATENCY_MS=.*$", f"SRT_LATENCY_MS={s * 1000}", f.read_text(encoding="utf-8")); assert n == 1
    x = f.with_suffix(".tmp"); x.write_text(t, encoding="utf-8", newline="\n"); os.replace(x, f); print(f"Délai : {s} seconde{'s' * (s > 1)}.")


def envoyer(f, ip, port=2121):
    c = ftplib.FTP()
    try:
        c.connect(ip, port, timeout=20); c.login()
        try: c.mkd(DOSSIER)
        except ftplib.error_perm: pass                     # le dossier existe déjà
        vieux = bytearray()
        try: c.retrbinary(f"RETR {DOSSIER}/config.ini", vieux.extend)
        except ftplib.error_perm: pass
        d = f.read_bytes(); c.storbinary(f"STOR {DOSSIER}/config.neuf.ini", io.BytesIO(d))
        relu = bytearray(); c.retrbinary(f"RETR {DOSSIER}/config.neuf.ini", relu.extend)
        if bytes(relu) != d: raise SystemExit("La console n'a pas reçu les réglages entiers. Recommence.")
        if vieux:
            for x in (f"{DOSSIER}/config.avant.ini",):
                try: c.delete(x)
                except ftplib.error_perm: pass
            c.rename(f"{DOSSIER}/config.ini", f"{DOSSIER}/config.avant.ini")
        c.rename(f"{DOSSIER}/config.neuf.ini", f"{DOSSIER}/config.ini"); print("Réglages envoyés et vérifiés.\nSur la console, ouvre Live Share Libre. Si le partage tournait déjà : Rond pour l'arrêter, puis Croix pour le relancer."); return True
    except (OSError, EOFError, ftplib.Error) as e: print(f"La console ne répond pas ({type(e).__name__}). Vérifie que le serveur FTP de GoldHEN est activé et que la console est sur la même box."); return False
    finally: c.close()


def main(a=None, lire=input, port_ftp=2121):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--envoyer", action="store_true"); p.add_argument("--refaire", action="store_true"); p.add_argument("--reprendre"); p.add_argument("--delai", type=int, choices=(1, 2, 3))
    p.add_argument("--sans-recevoir", action="store_true"); p.add_argument("--dossier", type=Path, default=D, help=argparse.SUPPRESS); o, reste = p.parse_known_args(a); f = o.dossier / "config.ini"
    regarder.MEDIAMTX = mediamtx(o.dossier, lire); neuf = preparer(f, lire, o.refaire, o.reprendre); temoin = o.dossier / "envoye"
    if o.delai: changer_delai(f, o.delai)
    if (neuf or o.delai) and temoin.exists(): temoin.unlink()
    if neuf or o.envoyer or not temoin.exists():
        print("\nSur la console : active GoldHEN, son option BinLoader et son serveur FTP. N'ouvre pas encore Live Share Libre.")
        while not envoyer(f, demander("Adresse IP de la console (Paramètres > Réseau > Afficher l'état de la connexion, exemple : 192.168.1.20) :", prive, "Ce n'est pas une adresse de ton réseau.", lire), port_ftp):
            if not demander("Réessayer ? (o/n)", oui, "Réponds o ou n.", lire): return 1
        temoin.write_text("ok")
    if o.sans_recevoir: return 0
    h = regarder.lire_reglages(f)["SERVER_HOST"]; local = False
    try: local = ipaddress.ip_address(h).is_private
    except ValueError: pass
    return regarder.main(["--config", str(f), "--diagnostic", *([] if local else ["--internet"]), *reste])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try: sys.exit(main())
    except KeyboardInterrupt: print("\nAnnulé.")
