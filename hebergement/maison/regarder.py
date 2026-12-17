"""Regarder le direct depuis ce PC : MediaMTX 1.22.1 et le lecteur web, en une commande. Ctrl+C arrête tout.

  python hebergement/maison/regarder.py                 reçoit la console et ouvre le lecteur
  python hebergement/maison/regarder.py --diagnostic    note en plus la liaison, puis dit d'où venaient les gels
  python hebergement/maison/regarder.py --internet      la console est ailleurs et passe par le port UDP 8890 de la box
  python hebergement/maison/regarder.py --internet --preparer    crée une fois le réglage à mettre sur la console
  options : --minutes N, --sans-navigateur, --config FICHIER (réglages de la console)

Le SRT n'écoute que sur l'adresse locale du PC, le lecteur que sur 127.0.0.1. Ce programme n'ouvre aucun port sur la box
ni dans Windows, et ne contacte jamais la console. Secrets lus, jamais affichés."""
import argparse, base64, ctypes, hashlib, json, os, re, secrets, signal, socket, subprocess, sys, tempfile, threading, time, urllib.request, webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

R = Path(__file__).resolve().parents[2]
MEDIAMTX, REGLAGES = R / "emitter/build/v0.3/mediamtx-1.22.1/mediamtx.exe", R / "tests/local/out/config-console.ini"
REGLAGES_INTERNET, MODELE = R / "tests/local/out/config-console-internet.ini", R / "tests/local/out/config-console-3s.ini"
SUIVI = Path.home() / ".ps4-live-share/cloudflare.env"
LECTEUR, SITE = R / "hebergement/lecteur/player.js", R / "website"


def empreinte(s): return "sha256:" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()


def lire_reglages(f):
    if not Path(f).exists(): raise SystemExit(f"Réglages de la console introuvables : {f}")
    r = dict(l.strip().split("=", 1) for l in Path(f).read_text(encoding="utf-8").splitlines() if "=" in l and not l.lstrip().startswith("#"))
    manque = [k for k in ("SERVER_HOST", "PUBLISH_PASS", "SRT_PASSPHRASE") if not r.get(k)]
    if manque: raise SystemExit("Il manque dans les réglages de la console : " + ", ".join(manque))
    return r


def adresses(): return {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)} | {"127.0.0.1"}


def adresse_locale():
    """L'adresse du PC du côté de la box : celle que vise le port redirigé (pas celle d'un VPN ni de WSL)."""
    sys.path.insert(0, str(R / "tools/reseau")); import wifi
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect((wifi.adresse_box(), 9)); return s.getsockname()[0]


def adresse_publique():
    for h in ("1.0.0.1", "1.1.1.1"):      # certaines box répondent elles-mêmes à 1.1.1.1 : le certificat est alors refusé
        try: return re.search(r"(?m)^ip=([\d.]+)$", urllib.request.urlopen(f"https://{h}/cdn-cgi/trace", timeout=6).read().decode())[1]
        except (OSError, TypeError): pass


def suivre_box(hote, publique, reglages=SUIVI, module=None):
    """Met à jour le nom que vise la console, si ce suivi a été réglé (tools/dns/suivre_adresse.py). Ne crée jamais de fiche."""
    if not Path(reglages).exists(): return None
    if module is None: sys.path.insert(0, str(R / "tools/dns")); import suivre_adresse as module
    try: c = module.lire(reglages); return module.suivre(c, publique, appliquer=True) if c["NOM"] == hote else None
    except module.Refus as e: return f"Suivi de l'adresse : {e}"


def suivre_en_fond(hote, arret):
    dernier = None
    while not arret.wait(300):
        ip = adresse_publique()
        if ip and ip != dernier and (m := suivre_box(hote, ip)): print(time.strftime("%H:%M:%S  ") + m, flush=True); dernier = None if m.startswith("Suivi") else ip


def preparer(fichier, modele, publique):
    if Path(fichier).exists(): print(f"Réglage déjà prêt, rien n'est changé : {fichier}"); return 0
    if not publique: raise SystemExit("Adresse publique introuvable : vérifier la connexion Internet.")
    lire_reglages(modele); neuf = {"SERVER_HOST": publique, "PUBLISH_PASS": secrets.token_hex(16), "SRT_PASSPHRASE": secrets.token_hex(16), "SRT_LATENCY_MS": "3000"}
    l = [x.split("=", 1)[0] + "=" + neuf.pop(x.split("=", 1)[0]) if x.split("=", 1)[0] in neuf else x for x in Path(modele).read_text(encoding="utf-8").splitlines()]
    Path(fichier).write_text("\n".join(l + [f"{k}={v}" for k, v in neuf.items()]) + "\n", encoding="utf-8", newline="\n")
    print(f"Réglage de la console pour Internet créé : {fichier}\nIl contient de nouveaux secrets : ne l'envoie à personne."); return 0


def refus(journal):
    """Connexions SRT qui ont frappé au port sans jamais pouvoir publier."""
    t = Path(journal).read_text(encoding="utf-8", errors="replace"); bons = set(re.findall(r"\[SRT\] \[conn (\S+)\] is publishing", t))
    return len(set(re.findall(r"\[SRT\] \[conn (\S+)\]", t)) - bons)


def configuration(publier, code, ecoute, srt, whep, media, api, page, annonce="127.0.0.1"):
    """La configuration du futur serveur, ramenée à ce PC. Sans phrase secrète : elles passent par l'environnement."""
    y = (R / "hebergement/serveur/mediamtx.template.yml").read_text(encoding="utf-8")
    lecture = f"  - user: viewer\n    pass: '{empreinte(code)}'\n    ips: []\n    permissions:\n      - action: read\n        path: live"
    for a, b in {"'sha256:__PUBLISH_HASH__'": f"'{empreinte(publier)}'", "__SPECTATEURS__": lecture, "__PUBLIC_IP__": annonce, "srtAddress: :8890": f"srtAddress: {ecoute}:{srt}",
                 "webrtcAddress: :8889": f"webrtcAddress: 127.0.0.1:{whep}", "UDPAddress: :8189": f"UDPAddress: 127.0.0.1:{media}", "TCPAddress: :8189": f"TCPAddress: 127.0.0.1:{media}",
                 "127.0.0.1:9997": f"127.0.0.1:{api}", "'https://live.ondewave.fr'": f"'http://localhost:{page}'"}.items():
        assert y.count(a) == 1, a; y = y.replace(a, b)
    y, n = re.subn(r"(?m)^ +srt(Publish|Read)Passphrase:.*\n", "", y); assert n == 2 and "__" not in re.sub(r"#.*", "", y)
    return y


def environnement(srt, lecture): return {**os.environ, "MTX_PATHS_LIVE_SRTPUBLISHPASSPHRASE": srt, "MTX_PATHS_LIVE_SRTREADPASSPHRASE": lecture}


def lier(p):
    """Le processus s'arrête avec nous, même si la fenêtre est fermée d'un coup."""
    k = ctypes.WinDLL("kernel32"); k.CreateJobObjectW.restype = ctypes.c_void_p; j = ctypes.c_void_p(k.CreateJobObjectW(None, None))
    info = (ctypes.c_ubyte * 144)(); info[16:20] = (0x2000).to_bytes(4, "little")     # KILL_ON_JOB_CLOSE
    if not (k.SetInformationJobObject(j, 9, info, 144) and k.AssignProcessToJobObject(j, ctypes.c_void_p(int(p._handle)))): print("Attention : MediaMTX pourrait rester ouvert si cette fenêtre est fermée d'un coup.")
    return j


def eveille(oui):
    """Retient la mise en veille du PC pendant le direct, sans toucher aux réglages de Windows. L'écran peut s'éteindre."""
    f = ctypes.WinDLL("kernel32").SetThreadExecutionState; f.argtypes, f.restype = [ctypes.c_uint32], ctypes.c_uint32; return f(0x80000001 if oui else 0x80000000)


def libre(ip, port, udp=False):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if udp else socket.SOCK_STREAM)
    try: s.bind((ip, port)); return True
    except OSError: return False
    finally: s.close()


class Page(SimpleHTTPRequestHandler):
    def __init__(self, *a, code, whep, **k): self.code, self.whep = code, whep; super().__init__(*a, **k)
    def do_GET(self):
        u = self.path.split("?")[0]
        if u == "/voir":                      # ouvre le lecteur sans afficher le code
            self.send_response(302); self.send_header("Location", "/#token=" + self.code); self.end_headers(); return
        if u != "/player.js": return super().do_GET()
        d = LECTEUR.read_bytes().replace(b"https://stream.ondewave.fr/", f"http://127.0.0.1:{self.whep}/".encode())
        self.send_response(200); self.send_header("Content-Type", "text/javascript; charset=utf-8"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
    def end_headers(self): self.send_header("Cache-Control", "no-store"); super().end_headers()
    def log_message(self, *a): pass


def suivre(api, fin, mtx, images):
    """Affiche les changements d'état. Une ligne dans images.csv chaque fois que de la vidéo est arrivée (pas de 0,2 s)."""
    def lire(x):
        try: return json.load(urllib.request.urlopen(f"http://127.0.0.1:{api}/v3/{x}", timeout=2))
        except OSError: return {}
    etat, octets, dernier, fige, bilan = None, 0, 0, False, time.time() + 60
    dire = lambda s: print(time.strftime("%H:%M:%S  ") + s, flush=True)
    while time.time() < fin:
        if mtx.poll() is not None: dire("MediaMTX s'est arrêté tout seul : lire mediamtx.log."); return 1
        t, p = time.time(), lire("paths/get/live"); pret, o = bool(p.get("ready")), p.get("bytesReceived", 0)
        if pret != etat: etat = pret; dernier, fige, octets = t, False, 0; dire("Console connectée, vidéo reçue." if pret else "En attente de la console…")
        if pret and o != octets:
            if images: images.write(f"1,{t:.3f},0,{o - octets}\n")
            if fige: dire(f"La vidéo revient après {t - dernier:.1f} s.")
            octets, dernier, fige = o, t, False
        elif pret and not fige and t - dernier > 1.5: fige = True; dire("Plus de vidéo depuis 1,5 s : liaison de la console.")
        if t > bilan:
            bilan = t + 60
            for c in lire("srtconns/list").get("items", []) if pret else []:
                if c.get("state") == "publish": dire(f"{c['mbpsReceiveRate']:.1f} Mb/s, aller-retour {c['msRTT']:.0f} ms, paquets abandonnés {c['packetsReceivedDrop']} sur {c['packetsReceived']}")
        time.sleep(max(0.01, t + 0.2 - time.time()))
    return 0


def main(a=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--diagnostic", action="store_true"); p.add_argument("--minutes", type=float, default=24 * 60); p.add_argument("--sans-navigateur", action="store_true")
    p.add_argument("--internet", action="store_true"); p.add_argument("--preparer", action="store_true"); p.add_argument("--modele", default=MODELE, help=argparse.SUPPRESS); p.add_argument("--adresse-publique", help=argparse.SUPPRESS)
    p.add_argument("--config"); p.add_argument("--sortie"); p.add_argument("--ports", default="8889,8189,9997,8080", help=argparse.SUPPRESS); o = p.parse_args(a)
    f = o.config or (REGLAGES_INTERNET if o.internet else REGLAGES); publique = (o.adresse_publique or adresse_publique()) if o.internet else None
    if o.internet and o.preparer: return preparer(f, o.modele, publique)
    if o.internet and not Path(f).exists(): raise SystemExit("Pas encore préparé. Lancer d'abord : python hebergement/maison/regarder.py --internet --preparer")
    r = lire_reglages(f); ip, srt = adresse_locale() if o.internet else r["SERVER_HOST"], int(r.get("SERVER_PORT", 8890)); whep, media, api, page = map(int, o.ports.split(","))
    if not MEDIAMTX.exists(): raise SystemExit(f"MediaMTX introuvable : {MEDIAMTX}")
    if ip not in adresses(): raise SystemExit(f"La console envoie vers {ip}, mais ce PC a l'adresse {', '.join(sorted(adresses() - {'127.0.0.1'}))}.\nIl faut remettre l'ancienne adresse au PC (bail fixe dans la box) ou changer SERVER_HOST sur la console.")
    occupes = [str(q) for q, u, h in ((srt, True, ip), (whep, False, "127.0.0.1"), (media, True, "127.0.0.1"), (api, False, "127.0.0.1"), (page, False, "127.0.0.1")) if not libre(h, q, u)]
    if occupes: raise SystemExit("Port déjà utilisé : " + ", ".join(occupes) + ". Une autre fenêtre de ce programme est sans doute ouverte.")
    arret = threading.Event()
    if o.internet:
        if m := suivre_box(r["SERVER_HOST"], publique): print(m, flush=True)
        if SUIVI.exists(): threading.Thread(target=suivre_en_fond, args=(r["SERVER_HOST"], arret), daemon=True).start()
        try: vise = socket.gethostbyname(r["SERVER_HOST"])
        except OSError: vise = None
        if publique and vise != publique: print(f"ATTENTION : l'adresse de ta box est maintenant {publique}, mais la console envoie vers {r['SERVER_HOST']}. Si elle envoie vers un nom, attendre quelques minutes ; sinon, il faut changer SERVER_HOST sur la console.", flush=True)
        print(f"Port à rediriger sur la box : UDP {srt} vers {ip}, rien d'autre.", flush=True)
    d = Path(o.sortie or Path.home() / ".ps4-live-share/directs" / time.strftime("%Y-%m-%d_%Hh%M")); d.mkdir(parents=True, exist_ok=True); code = secrets.token_urlsafe(18); mtx = wifi = images = None
    signal.signal(signal.SIGBREAK, signal.default_int_handler)      # Ctrl+Pause, comme Ctrl+C
    with tempfile.TemporaryDirectory() as t, open(d / "mediamtx.log", "w") as L:
        (Path(t) / "mediamtx.yml").write_text(configuration(r["PUBLISH_PASS"], code, ip, srt, whep, media, api, page), encoding="utf-8")
        web = ThreadingHTTPServer(("127.0.0.1", page), partial(Page, directory=str(SITE), code=code, whep=whep)); threading.Thread(target=web.serve_forever, daemon=True).start()
        try:
            mtx = subprocess.Popen([str(MEDIAMTX), str(Path(t) / "mediamtx.yml")], stdout=L, stderr=L, env=environnement(r["SRT_PASSPHRASE"], secrets.token_hex(16)), creationflags=0x200); travail = lier(mtx)
            print(f"Lecteur : http://localhost:{page}/voir\nJournal : {d}\nCtrl+C pour tout arrêter.", flush=True)
            if o.diagnostic:
                images = open(d / "images.csv", "w", encoding="utf-8", buffering=1)
                wifi = subprocess.Popen([sys.executable, str(R / "tools/reseau/wifi.py"), "surveiller", "--minutes", str(o.minutes), "--sortie", str(d)], stdout=subprocess.DEVNULL, creationflags=0x200); lier(wifi)
            if not o.sans_navigateur: webbrowser.open(f"http://localhost:{page}/voir")
            eveille(True); time.sleep(1); rc = suivre(api, time.time() + o.minutes * 60, mtx, images)
        except KeyboardInterrupt: rc = 0; print("Arrêt…")
        finally:
            arret.set(); eveille(False); web.shutdown(); web.server_close()
            for x in (mtx, wifi):
                if x and x.poll() is None: x.kill(); x.wait()
            if images: images.close()
    if o.diagnostic:
        print("\nD'où venaient les gels :", flush=True); subprocess.run([sys.executable, str(R / "tools/reseau/wifi.py"), "comparer", str(d), str(d / "images.csv")])
    if o.internet and (n := refus(d / "mediamtx.log")): print(f"Connexions refusées : {n} (inconnus, ou mauvais secrets sur la console).")
    print("Tout est arrêté."); return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); sys.exit(main())
