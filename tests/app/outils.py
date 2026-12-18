"""Outils des tests de l'application, sans console ni Internet : faux FTP, fausse PS4, réseau simulé, navigateur sans fenêtre,
fausse source vidéo (faux PBS + émetteur 0.3 compilé pour Windows). Tout reste sur 127.0.0.x."""
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

R = Path(__file__).resolve().parents[2]
V = R / "emitter/build/v0.3"
HOTE = V / "depot/emitter/build/host"
sys.path[:0] = [str(R / "app"), str(V / "depot/emitter/tests")]
import fake_pbs  # noqa: E402

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def port_libre(udp=False):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ports_libres(n):
    """n ports libres à la fois en TCP et en UDP."""
    out = []
    while len(out) < n:
        p = random.randint(20000, 60000)
        try:
            for t in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
                with socket.socket(socket.AF_INET, t) as s:
                    s.bind(("0.0.0.0", p))
            out.append(p)
        except OSError:
            pass
    return out


class Ftp:
    """Assez de FTP pour l'envoi des réglages ; tronque=True perd la fin des fichiers reçus."""

    def __init__(s, fichiers=None, tronque=False):
        s.f, s.tronque, s.dossiers = dict(fichiers or {}), tronque, set()
        s.l = socket.create_server(("127.0.0.1", 0))
        s.port = s.l.getsockname()[1]
        threading.Thread(target=s.sert, daemon=True).start()

    def sert(s):
        while True:
            try:
                c, _ = s.l.accept()
            except OSError:
                return
            threading.Thread(target=s.session, args=(c,), daemon=True).start()

    def fermer(s):
        s.l.close()

    def session(s, c):
        r = c.makefile("r", encoding="utf-8")

        def dit(t):
            c.sendall((t + "\r\n").encode())
        dit("220 ok")
        de = d = None
        for ligne in r:
            q, _, a = ligne.strip().partition(" ")
            q = q.upper()
            if q == "USER":
                dit("230 ok")
            elif q == "TYPE":
                dit("200 ok")
            elif q == "PASV":
                d = socket.create_server(("127.0.0.1", 0))
                p = d.getsockname()[1]
                dit(f"227 ok (127,0,0,1,{p >> 8},{p & 255})")
            elif q == "MKD":
                dit("550 existe" if a in s.dossiers else f'257 "{a}"')
                s.dossiers.add(a)
            elif q == "RETR" and a not in s.f:
                dit("550 absent")
            elif q in ("RETR", "STOR"):
                dit("150 ok")
                x, _ = d.accept()
                if q == "RETR":
                    x.sendall(s.f[a])
                else:
                    b = b"".join(iter(lambda: x.recv(65536), b""))
                    s.f[a] = b[:-3] if s.tronque else b
                x.close()
                dit("226 ok")
            elif q == "DELE":
                dit("250 ok" if s.f.pop(a, None) is not None else "550 absent")
            elif q == "RNFR":
                de = a
                dit("350 ok" if a in s.f else "550 absent")
            elif q == "RNTO":
                s.f[a] = s.f.pop(de)
                dit("250 ok")
            elif q == "QUIT":
                dit("221 ok")
                break
            else:
                dit("502 non")


class FaussePS4:
    """Répond à la recherche des consoles comme une PS4 (réponse type, identifiant fictif)."""

    def __init__(s, etat="200 Ok", version="14008011", nom="PS4-TEST"):
        s.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sock.bind(("127.0.0.1", 0))
        s.port = s.sock.getsockname()[1]
        s.reponse = (f"HTTP/1.1 {etat}\nhost-id:000000000000\nhost-type:PS4\nhost-name:{nom}\nhost-request-port:997\n"
                     f"device-discovery-protocol-version:00020020\nsystem-version:{version}\n").encode()
        s.questions = 0
        threading.Thread(target=s.sert, daemon=True).start()

    def sert(s):
        while True:
            try:
                q, a = s.sock.recvfrom(2048)
            except OSError:
                return
            if q.startswith(b"SRCH"):
                s.questions += 1
                s.sock.sendto(s.reponse, a)

    def fermer(s):
        s.sock.close()


def sans_reset(sock):
    """Windows signale par une erreur (10054) qu'un ancien destinataire UDP est fermé : sans ce réglage,
    la lecture suivante échoue et le relais meurt. MediaMTX (Go) fait de même sur ses propres sockets."""
    import ctypes
    non, n = ctypes.c_uint32(0), ctypes.c_uint32()
    ws = ctypes.WinDLL("ws2_32")
    ws.WSAIoctl.argtypes = [ctypes.c_size_t, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    if ws.WSAIoctl(sock.fileno(), 0x9800000C, ctypes.byref(non), 4, None, 0, ctypes.byref(n), None, None):   # SIO_UDP_CONNRESET
        raise OSError("SIO_UDP_CONNRESET refusé")


class Relais(threading.Thread):
    """Réseau simulé (UDP) : écoute sur ecoute, renvoie vers cible, comme une box (une socket par client).
    Réglable à chaud : coupe, pertes (0..1), retard_ms, gigue_ms, debit_bps (0 = illimité)."""

    def __init__(s, ecoute, cible, graine=1):
        super().__init__(daemon=True)
        s.a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.a.bind(ecoute)
        sans_reset(s.a)
        s.a.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        s.cible, s.clients, s.marche = cible, {}, True
        s.rng, s.verrou, s.file = random.Random(graine), threading.Lock(), []
        s.reglage()
        s.stats = {"passes": 0, "jetes": 0}
        s.start()
        threading.Thread(target=s._sortir, daemon=True).start()

    def reglage(s, coupe=False, pertes=0.0, retard_ms=0.0, gigue_ms=0.0, debit_bps=0):
        s.coupe, s.pertes, s.retard, s.gigue, s.debit = coupe, pertes, retard_ms / 1000, gigue_ms / 1000, debit_bps
        s.libre_a = 0.0

    def _passer(s, donnees, sock, dest):
        if s.coupe or s.rng.random() < s.pertes:
            s.stats["jetes"] += 1
            return
        t = time.monotonic()
        if s.debit:
            s.libre_a = max(s.libre_a, t) + len(donnees) * 8 / s.debit
            if s.libre_a - t > 0.25:             # file pleine : la box jette
                s.stats["jetes"] += 1
                s.libre_a -= len(donnees) * 8 / s.debit
                return
            t = s.libre_a
        quand = t + max(0.0, s.retard + s.rng.uniform(-s.gigue, s.gigue))
        with s.verrou:
            s.file.append((quand, donnees, sock, dest))
        s.stats["passes"] += 1

    def _sortir(s):
        while s.marche:
            with s.verrou:
                t = time.monotonic()
                prets = [x for x in s.file if x[0] <= t]
                s.file = [x for x in s.file if x[0] > t]
            for _, d, sock, dest in sorted(prets, key=lambda x: x[0]):
                try:
                    sock.sendto(d, dest)
                except OSError:
                    pass
            time.sleep(0.001)

    def _retour(s, client, sock):
        while s.marche:
            try:
                d, _ = sock.recvfrom(65536)
            except ConnectionResetError:
                continue
            except OSError:
                return
            s._passer(d, s.a, client)

    def run(s):
        while s.marche:
            try:
                d, client = s.a.recvfrom(65536)
            except ConnectionResetError:
                continue
            except OSError:
                return
            sock = s.clients.get(client)
            if sock is None:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.bind(("127.0.0.1", 0))
                sans_reset(sock)
                s.clients[client] = sock
                threading.Thread(target=s._retour, args=(client, sock), daemon=True).start()
            s._passer(d, sock, s.cible)

    def arreter(s):
        s.marche = False
        s.a.close()
        for x in s.clients.values():
            x.close()


class Source:
    """Fausse console : faux PBS + émetteur 0.3 (version Windows) qui publie vers hote:port."""

    def __init__(s, dossier, hote, port, mot_de_passe, phrase, latence=500):
        s.d = Path(dossier)
        s.pbs_port = port_libre()
        s.pbs = fake_pbs.FakePBS(HOTE / "ref/spec.h264", s.pbs_port)
        s.pbs.start()
        s.ini, s.stop, s.log = s.d / "source.ini", s.d / "source.stop", s.d / "source.log"
        s.reglages = dict(SERVER_HOST=hote, SERVER_PORT=port, PUBLISH_PASS=mot_de_passe, SRT_PASSPHRASE=phrase, SRT_LATENCY_MS=latence,
                          PBS_HOST="127.0.0.1", PBS_PORT=s.pbs_port, LOG_FILE=s.log, STOP_FILE=s.stop)
        s.p = None

    def lancer(s, **change):
        s.stop.unlink(missing_ok=True)
        s.ini.write_text("".join(f"{k}={v}\n" for k, v in {**s.reglages, **change}.items()), encoding="utf-8")
        s.p = subprocess.Popen([str(HOTE / "ps4-live-share.exe"), str(s.ini)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def arreter(s, brutal=False):
        if not s.p:
            return
        if brutal:
            s.p.kill()
        else:
            s.stop.write_text("x")
        try:
            s.p.wait(15)
        except subprocess.TimeoutExpired:
            s.p.kill()
            s.p.wait()
        s.p = None

    def fermer(s):
        s.arreter()
        s.pbs.stop()


class Navigateur:
    """Edge sans fenêtre, piloté par le protocole DevTools. Sert de spectateur."""

    def __init__(s):
        from websockets.sync.client import connect
        s._connect = connect
        s.port = port_libre()
        s.profil = tempfile.mkdtemp(prefix="edge-test-")
        s.p = subprocess.Popen([str(EDGE), "--headless=new", f"--remote-debugging-port={s.port}", f"--user-data-dir={s.profil}",
                                "--no-first-run", "--disable-features=WebRtcHideLocalIpsWithMdns", "--autoplay-policy=no-user-gesture-required",
                                "--mute-audio", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{s.port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        s.n = 0

    def onglet(s, url):
        r = urllib.request.Request(f"http://127.0.0.1:{s.port}/json/new?" + urllib.parse.quote(url, safe=":/?=&"), method="PUT")   # « # » encodé
        return Onglet(s, json.load(urllib.request.urlopen(r, timeout=5)))

    def fermer(s):
        s.p.kill()
        s.p.wait()
        time.sleep(0.5)
        shutil.rmtree(s.profil, ignore_errors=True)


class Onglet:
    def __init__(s, nav, info):
        s.nav, s.id = nav, info["id"]
        s.ws = nav._connect(info["webSocketDebuggerUrl"], max_size=None, open_timeout=10, ping_interval=None)
        s.n = 0

    def js(s, code):
        s.n += 1
        s.ws.send(json.dumps({"id": s.n, "method": "Runtime.evaluate", "params": {"expression": code, "returnByValue": True, "awaitPromise": True}}))
        while True:
            m = json.loads(s.ws.recv(timeout=15))
            if m.get("id") == s.n:
                return m.get("result", {}).get("result", {}).get("value")

    def images(s):
        """(images décodées, texte d'état) du lecteur."""
        return s.js("[(document.getElementById('video')?.getVideoPlaybackQuality?.().totalVideoFrames)||0,"
                    "document.getElementById('status-text')?.textContent||'']") or [0, ""]

    def fermer(s):
        try:
            s.ws.close()
            urllib.request.urlopen(f"http://127.0.0.1:{s.nav.port}/json/close/{s.id}", timeout=3)
        except OSError:
            pass


def processus_enfants():
    """Processus mediamtx / ps4-live-share encore vivants (pour vérifier qu'aucun ne reste après un arrêt)."""
    import psutil
    return [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in ("mediamtx.exe",)]


def environnement_test():
    d = Path(tempfile.mkdtemp(prefix="liveshare-test-"))
    os.environ["LIVESHARE_DONNEES"] = str(d)
    return d


# ---------------------------------------------------------------- traductions
APP = Path(__file__).resolve().parents[2] / "app"


def _modeles(n):
    """Toutes les phrases qu'une expression Python peut produire, valeurs variables remplacées par {}."""
    import ast
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return [n.value]
    if isinstance(n, ast.JoinedStr):
        return ["".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)]
    if isinstance(n, ast.IfExp):
        return _modeles(n.body) + _modeles(n.orelse)
    if isinstance(n, ast.BoolOp):
        return [m for v in n.values for m in _modeles(v) if m != "{}"]
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        return [a + b for a in _modeles(n.left) for b in _modeles(n.right)]
    return ["{}"]


def phrases_du_moteur():
    """Phrases que le moteur Python et les scripts montrent à l'utilisateur, en français (clés des traductions)."""
    import ast
    import re
    trouve = set()
    cles_dict = {"message", "explication", "attention", "etape", "avis"}
    for f in (APP / "liveshare").glob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            exprs = []
            if isinstance(n, ast.Call):
                nom = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else ""
                cible = n.func.value.id if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) else ""
                if nom in ("Erreur", "RuntimeError"):
                    exprs = n.args[:1]
                elif nom == "ajouter":
                    exprs = [a for i, a in enumerate(n.args) if i != 1]
                elif nom == "append" and cible in ("dire", "conseils"):
                    exprs = n.args
            elif isinstance(n, ast.Dict):
                exprs = [v for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant) and k.value in cles_dict]
            elif isinstance(n, ast.Assign) and any(isinstance(c, ast.Attribute) and c.attr == "avis" for c in n.targets):
                exprs = [n.value]
            elif isinstance(n, ast.Assign) and any(isinstance(c, ast.Name) and c.id == "LIBELLES" for c in n.targets):
                exprs = n.value.values
            elif isinstance(n, ast.Assign) and any(isinstance(c, ast.Subscript) and isinstance(c.slice, ast.Constant)
                                                   and c.slice.value == "message" for c in n.targets):
                exprs = [n.value]
            for e in exprs:
                trouve.update(_modeles(e))
    prog = json.loads((APP / "progression.json").read_text(encoding="utf-8"))
    for x in prog["fonctions"]:
        trouve.update(v for k, v in x.items() if k in ("nom", "besoin", "note") and isinstance(v, str))
    for js in (APP / "interface/app.js", APP / "interface/spectateur/player.js"):
        for m in re.finditer(r"\b(?:T|F)\((['\"`])((?:\\.|(?!\1).)*)\1", js.read_text(encoding="utf-8")):
            trouve.add(m.group(2).replace("\\'", "'").replace('\\"', '"'))
    return sorted(k for k in trouve if re.search(r"[A-Za-zÀ-ÿ]{2}", k))


def phrases_du_lecteur(nav):
    """Textes fixes de la page des spectateurs, lus par le navigateur comme le fait langue.js."""
    import http.server
    sys.path.insert(0, str(APP))
    from liveshare import serveur

    class Faux:
        site = APP / "interface" / "spectateur"
        reglages = {"code_spectateur": "x"}
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), serveur.Page)
    s.direct = Faux()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        o = nav.onglet(f"http://127.0.0.1:{s.server_port}/?langue=fr")
        for _ in range(40):
            if o.js("typeof Langue") == "object":
                break
            time.sleep(0.25)
        cles = o.js("Langue.cles(document.body)") or []
        o.fermer()
        return cles
    finally:
        s.shutdown()
