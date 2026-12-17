"""Installateur PC de Live Share Libre contre un faux serveur FTP, sans réseau ni vraie console : python tests/libre/test_installer.py"""
import contextlib, io, socket, sys, tempfile, threading
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "libre")); import installer as I
KO = 0
class Ftp:
    """Assez de FTP pour l'installateur ; tronque=True perd la fin des fichiers reçus."""
    def __init__(s, fichiers=None, tronque=False): s.f, s.tronque, s.dossiers = dict(fichiers or {}), tronque, set(); s.l = socket.create_server(("127.0.0.1", 0)); s.port = s.l.getsockname()[1]; threading.Thread(target=s.sert, daemon=True).start()
    def sert(s):
        while True: c, _ = s.l.accept(); threading.Thread(target=s.session, args=(c,), daemon=True).start()
    def session(s, c):
        r = c.makefile("r", encoding="utf-8"); dit = lambda t: c.sendall((t + "\r\n").encode()); dit("220 ok"); de = None
        for l in r:
            q, _, a = l.strip().partition(" "); q = q.upper()
            if q == "USER": dit("230 ok")
            elif q == "TYPE": dit("200 ok")
            elif q == "PASV": d = socket.create_server(("127.0.0.1", 0)); p = d.getsockname()[1]; dit(f"227 ok (127,0,0,1,{p >> 8},{p & 255})")
            elif q == "EPSV": dit("500 non")
            elif q == "MKD": dit("550 existe" if a in s.dossiers else f'257 "{a}"'); s.dossiers.add(a)
            elif q == "RETR" and a not in s.f: dit("550 absent")
            elif q in ("RETR", "STOR"):
                dit("150 ok"); x, _ = d.accept()
                if q == "RETR": x.sendall(s.f[a])
                else: b = b"".join(iter(lambda: x.recv(65536), b"")); s.f[a] = b[:-3] if s.tronque else b
                x.close(); dit("226 ok")
            elif q == "DELE": dit("250 ok" if s.f.pop(a, None) is not None else "550 absent")
            elif q == "RNFR": de = a; dit("350 ok" if a in s.f else "550 absent")
            elif q == "RNTO": s.f[a] = s.f.pop(de); dit("250 ok")
            else: dit("502 non")
def dire(t, ok, plus=""): global KO; KO += not ok; print(f"  [{'OK' if ok else 'ECHEC'}] {t}" + ("" if ok else f" : {plus}"), flush=True)
def jouer(reponses, f, *a, **k):
    r = iter(reponses); s = io.StringIO(); x = None
    with contextlib.redirect_stdout(s):
        try: x = f(*a, lire=lambda q: (print(q), next(r))[1], **k)
        except SystemExit as e: x = e
    return x, s.getvalue()
I.prive_vrai = I.prive; I.prive = lambda r: "127.0.0.1" if r == "console" else I.prive_vrai(r)
I.regarder.adresse_locale, I.regarder.adresse_publique = lambda: "192.168.1.50", lambda: "203.0.113.9"; C = I.DOSSIER + "/config.ini"
with tempfile.TemporaryDirectory() as t:
    T = Path(t); exe = T / "mediamtx.exe"; exe.write_bytes(b"x"); I.regarder.MEDIAMTX = exe; base = ["--sans-recevoir", "--dossier"]
    d = T / "a"; s = Ftp(); rc, j = jouer(["3", "1", "8.8.8.8", "bla", "console"], I.main, [*base, str(d)], port_ftp=s.port); v = I.regarder.lire_reglages(d / "config.ini")
    dire("première utilisation, même box : réglages créés et envoyés", rc == 0 and s.f[C] == (d / "config.ini").read_bytes() and v["SERVER_HOST"] == "192.168.1.50" and list(s.f) == [C], (rc, j, list(s.f)))
    dire("les mots de passe ne sont jamais affichés", len(v["PUBLISH_PASS"]) == 32 and v["PUBLISH_PASS"] != v["SRT_PASSPHRASE"] and v["PUBLISH_PASS"] not in j and v["SRT_PASSPHRASE"] not in j)
    dire("une adresse publique ou fausse est refusée pour la console", j.count("pas une adresse de ton réseau") == 2, j)
    rc, j = jouer([], I.main, [*base, str(d)], port_ftp=s.port); dire("deuxième lancement : aucune question", rc == 0 and "Adresse" not in j, (rc, j))
    av = s.f[C]; rc, j = jouer(["console"], I.main, [*base, str(d), "--delai", "2"], port_ftp=s.port)
    dire("--delai 2 : seul le délai change, envoyé à la console, ancien fichier gardé", rc == 0 and s.f[C] == av.replace(b"SRT_LATENCY_MS=3000", b"SRT_LATENCY_MS=2000") != av and s.f[I.DOSSIER + "/config.avant.ini"] == av, (rc, j))
    with contextlib.redirect_stderr(io.StringIO()): rc, j = jouer([], I.main, [*base, str(d), "--delai", "5"], port_ftp=s.port)
    dire("--delai 5 : refusé, hors du contrat (3 s au plus)", isinstance(rc, SystemExit) and b"=2000\n" in s.f[C], rc)
    av = v["PUBLISH_PASS"]; rc, j = jouer(["2", "n", "console"], I.main, [*base, str(d), "--refaire"], port_ftp=s.port); v = I.regarder.lire_reglages(d / "config.ini")
    dire("--refaire par Internet : nouveaux mots de passe, anciens réglages gardés", rc == 0 and v["SERVER_HOST"] == "203.0.113.9" and v["PUBLISH_PASS"] != av and len(list(d.glob("config-avant-*.ini"))) == 1, (rc, j))
    d = T / "b"; s = Ftp({C: b"ancien\n"}, tronque=True); rc, j = jouer(["2", "o", "pas un nom", "direct.exemple.fr", "console"], I.main, [*base, str(d)], port_ftp=s.port)
    dire("envoi incomplet : signalé, réglages de la console intacts", isinstance(rc, SystemExit) and s.f[C] == b"ancien\n" and not (d / "envoye").exists(), (rc, j))
    l = socket.socket(); l.bind(("127.0.0.1", 0)); mort = l.getsockname()[1]; l.close(); rc, j = jouer(["console", "n"], I.main, [*base, str(d)], port_ftp=mort); dire("console absente : expliqué, rien de cassé", rc == 1 and "FTP de GoldHEN" in j, (rc, j))
    d = T / "c"; s = Ftp(); rc, j = jouer(["console"], I.main, [*base, str(d), "--reprendre", str(T / "b/config.ini")], port_ftp=s.port); a, b = (I.regarder.lire_reglages(T / x / "config.ini") for x in "bc")
    dire("--reprendre : mêmes adresse et mots de passe", rc == 0 and all(a[k] == b[k] for k in ("SERVER_HOST", "PUBLISH_PASS", "SRT_PASSPHRASE")) and b["STOP_FILE"].startswith(I.DOSSIER), (rc, j))
    I.regarder.MEDIAMTX = T / "absent.exe"; rc, j = jouer(["n"], I.mediamtx, T / "d"); dire("MediaMTX refusé : rien n'est téléchargé", isinstance(rc, SystemExit) and not (T / "d").exists(), rc)
    rc, j = jouer(["o"], I.mediamtx, T / "d", telecharger=lambda: b"autre chose"); dire("mauvais fichier téléchargé : jamais installé", isinstance(rc, SystemExit) and not (T / "d").exists(), rc)
    z = R / f"emitter/build/v0.3/mediamtx-{I.MTX}/telechargement/mediamtx_v{I.MTX}_windows_amd64.zip"
    if z.exists(): rc, j = jouer(["o"], I.mediamtx, T / "d", telecharger=z.read_bytes); dire("bon fichier : installé", isinstance(rc, Path) and rc.stat().st_size > 10**7, rc)
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
