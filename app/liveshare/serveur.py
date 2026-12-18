"""Le direct côté PC : MediaMTX reçoit la console en SRT chiffré, la page des spectateurs lit en WebRTC.

  console --SRT (UDP port_srt)--> MediaMTX --WebRTC (UDP/TCP port_video)--> navigateurs
                                     ^ API 127.0.0.1 (état)     ^ WHEP relayé par notre page (port_page)

MediaMTX n'écoute sur le réseau que pour le SRT (et la vidéo WebRTC si des spectateurs sont à distance).
Son API et son WHEP restent sur 127.0.0.1 : seule notre page y accède, avec le code des spectateurs."""
import base64
import hashlib
import http.client
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections import deque
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import systeme
from .journal import journal

CHEMIN = "live"


def empreinte(s):
    return "sha256:" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()


def configuration(r, ip_srt, ports, hotes_annonces, distance):
    """Texte de mediamtx.yml. Les phrases secrètes SRT n'y sont pas : elles passent par l'environnement."""
    ecoute_video = "" if distance else "127.0.0.1"
    hotes = ", ".join(f"'{h}'" for h in hotes_annonces)
    return f"""# Créé par PS4 Live Share à chaque démarrage. Ne pas modifier : il est remplacé.
logLevel: info
logDestinations: [stdout]
readTimeout: 10s
writeTimeout: 10s
writeQueueSize: 1024
udpMaxPayloadSize: 1472
authMethod: internal
authInternalUsers:
  - user: ps4
    pass: '{empreinte(r["mot_de_passe"])}'
    ips: []
    permissions:
      - action: publish
        path: {CHEMIN}
  - user: viewer
    pass: '{empreinte(r["code_spectateur"])}'
    ips: []
    permissions:
      - action: read
        path: {CHEMIN}
  - user: any
    pass:
    ips: ['127.0.0.1']
    permissions:
      - action: api
api: yes
apiAddress: 127.0.0.1:{ports["api"]}
metrics: no
pprof: no
playback: no
rtsp: no
rtmp: no
hls: no
moq: no
srt: yes
srtAddress: {ip_srt}:{r["port_srt"]}
webrtc: yes
webrtcAddress: 127.0.0.1:{ports["whep"]}
webrtcEncryption: no
webrtcAllowOrigins: ['http://127.0.0.1:{r["port_page"]}']
webrtcLocalUDPAddress: {ecoute_video}:{r["port_video"]}
webrtcLocalTCPAddress: {ecoute_video}:{r["port_video"]}
webrtcIPsFromInterfaces: {"yes" if distance else "no"}
webrtcAdditionalHosts: [{hotes}]
webrtcHandshakeTimeout: 10s
paths:
  {CHEMIN}:
    source: publisher
    overridePublisher: no
"""


def port_tcp_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Page(SimpleHTTPRequestHandler):
    """Page des spectateurs et relais WHEP vers MediaMTX. Seuls ces chemins existent."""
    FICHIERS = {"/": "index.html", "/index.html": "index.html", "/style.css": "style.css", "/player.js": "player.js",
                "/langue.js": "../langue.js", "/langues/en.json": "../langues/en.json", "/langues/es.json": "../langues/es.json"}
    server_version, sys_version = "PS4LiveShare", ""

    def _envoyer(self, code, corps=b"", type_="text/plain; charset=utf-8", entetes=()):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in entetes:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        d = self.server.direct
        chemin = self.path.split("?")[0]
        if chemin == "/voir" and self.client_address[0] == "127.0.0.1":     # ouvre le lecteur sans taper le code
            langue = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("langue", [""])[0]
            suite = "/?langue=" + langue if langue in ("fr", "en", "es") else "/"
            return self._envoyer(302, entetes=[("Location", suite + "#token=" + d.reglages["code_spectateur"])])
        nom = self.FICHIERS.get(chemin)
        if not nom:
            return self._envoyer(404, b"introuvable")
        types = {"html": "text/html", "css": "text/css", "js": "text/javascript", "json": "application/json"}
        self._envoyer(200, (d.site / nom).read_bytes(), types[nom.rsplit(".", 1)[1]] + "; charset=utf-8",
                      [("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                        "connect-src 'self'; media-src 'self' blob:; img-src 'self' data:; frame-ancestors http://127.0.0.1:*")])

    def _relayer(self, methode):
        d = self.server.direct
        chemin = self.path.split("?")[0]
        if not chemin.startswith(f"/{CHEMIN}/whep"):
            return self._envoyer(404, b"introuvable")
        ip = self.client_address[0]
        if d.trop_d_essais(ip):
            return self._envoyer(429, b"trop d'essais, attendre une minute")
        if methode == "POST" and d.spectateurs() >= d.reglages["max_spectateurs"]:
            return self._envoyer(503, "Le nombre maximum de spectateurs est atteint.".encode())
        taille = int(self.headers.get("Content-Length") or 0)
        if taille > 65536:
            return self._envoyer(413, b"trop grand")
        corps = self.rfile.read(taille)
        entetes = {k: v for k, v in self.headers.items() if k.lower() in ("authorization", "content-type", "if-match")}
        try:
            c = http.client.HTTPConnection("127.0.0.1", d.ports["whep"], timeout=15)
            c.request(methode, self.path, corps, entetes)
            r = c.getresponse()
            rep = r.read()
        except OSError:
            return self._envoyer(502, "Le serveur vidéo ne répond pas.".encode())
        if r.status in (401, 403):
            d.essai_rate(ip)
        garder = [(k, v) for k, v in r.getheaders() if k.lower() in ("location", "etag", "link", "accept-patch")]
        self._envoyer(r.status, rep, r.getheader("Content-Type") or "text/plain", garder)
        c.close()

    def do_POST(self):
        self._relayer("POST")

    def do_PATCH(self):
        self._relayer("PATCH")

    def do_DELETE(self):
        self._relayer("DELETE")

    def log_message(self, *a):
        pass


class Direct:
    """Démarre, surveille et arrête la réception. Une seule instance à la fois."""

    PAS = 0.5

    def __init__(self, reglages, mediamtx, site, dossier):
        self.reglages, self.mediamtx, self.site, self.dossier = reglages, Path(mediamtx), Path(site), Path(dossier)
        self.verrou = threading.RLock()
        self.mtx = self.tache = self.page = self.suivi = None
        self.arret = threading.Event()
        self.etat = {"phase": "arrete", "message": "Le direct est arrêté."}
        self.historique = deque(maxlen=240)          # 2 minutes de débit, pour le graphique
        self.essais = {}
        self.ports = {}

    # ------------------------------------------------------------------ démarrage
    def demarrer(self, ip_pc, hotes_annonces=()):
        with self.verrou:
            if self.mtx and self.mtx.poll() is None:
                return self.etat
            r, distance = self.reglages, self.reglages["spectateurs_a_distance"]
            if not self.mediamtx.exists():
                raise RuntimeError("MediaMTX est introuvable. Réinstalle l'application.")
            if ip_pc not in systeme.adresses() + ["127.0.0.1"]:
                raise RuntimeError(f"Ce PC n'a plus l'adresse {ip_pc}. Lance « Vérifier » pour la retrouver.")
            hote_page = "0.0.0.0" if distance else "127.0.0.1"
            self.ports = {"api": port_tcp_libre(), "whep": port_tcp_libre()}
            occupes = [str(p) for p, udp, h in ((r["port_srt"], True, ip_pc), (r["port_page"], False, hote_page),
                                                 (r["port_video"], True, "0.0.0.0" if distance else "127.0.0.1"))
                       if not systeme.port_libre(h, p, udp)]
            if occupes:
                raise RuntimeError("Port déjà utilisé : " + ", ".join(occupes) + ". Un autre programme (ou une autre copie de "
                                   "l'application) s'en sert. Ferme-le, ou change le port dans les réglages.")
            hotes = list(hotes_annonces) or ["127.0.0.1"]
            self.dossier.mkdir(parents=True, exist_ok=True)
            self.conf = Path(tempfile.mkdtemp(prefix="liveshare-")) / "mediamtx.yml"
            self.conf.write_text(configuration(r, ip_pc, self.ports, hotes, distance), encoding="utf-8")
            env = {**os.environ, "MTX_PATHS_LIVE_SRTPUBLISHPASSPHRASE": r["phrase"],
                   "MTX_PATHS_LIVE_SRTREADPASSPHRASE": os.urandom(16).hex()}
            self.log = open(self.dossier / "mediamtx.log", "a", encoding="utf-8", errors="replace")
            self.log.write(time.strftime("\n===== démarrage %Y-%m-%d %H:%M:%S =====\n"))
            self.log.flush()
            try:
                self.mtx = subprocess.Popen([str(self.mediamtx), str(self.conf)], stdout=self.log, stderr=subprocess.STDOUT,
                                            env=env, creationflags=systeme.SANS_FENETRE)
                try:
                    self.tache = systeme.lier(self.mtx)
                except OSError as e:
                    journal.warning("liaison du processus impossible : %s", e)
                self.page = ThreadingHTTPServer((hote_page, r["port_page"]), Page)
                self.page.daemon_threads = True
                self.page.direct = self
                threading.Thread(target=self.page.serve_forever, daemon=True, name="page").start()
                self.arret.clear()
                self.historique.clear()
                self.debut = time.time()
                self.etat = {"phase": "attente", "message": "Prêt. En attente de la console…"}
                self.suivi = threading.Thread(target=self._suivre, daemon=True, name="suivi")
                self.suivi.start()
            except BaseException:
                self.arreter()                  # rien ne doit rester lancé après un échec
                raise
            journal.info("direct démarré : SRT %s:%s, page %s:%s, spectateurs à distance %s", ip_pc, r["port_srt"], hote_page,
                         r["port_page"], distance)
            return self.etat

    # ------------------------------------------------------------------ arrêt
    def arreter(self):
        with self.verrou:
            self.arret.set()
            if self.page:
                self.page.shutdown()
                self.page.server_close()
                self.page = None
            if self.mtx:
                if self.mtx.poll() is None:
                    self.mtx.terminate()
                    try:
                        self.mtx.wait(5)
                    except subprocess.TimeoutExpired:
                        self.mtx.kill()
                        self.mtx.wait(5)
                self.log.close()
                systeme.delier(self.tache)
                self.mtx = self.tache = None
                try:
                    self.conf.unlink()
                    self.conf.parent.rmdir()
                except OSError:
                    pass
                journal.info("direct arrêté")
            if getattr(self, "log", None) and not self.log.closed:
                self.log.close()
            if self.suivi and self.suivi is not threading.current_thread():
                self.suivi.join(3)
            self.etat = {"phase": "arrete", "message": "Le direct est arrêté."}
            return self.etat

    # ------------------------------------------------------------------ surveillance
    def api(self, chemin):
        try:
            return json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.ports['api']}/v3/{chemin}", timeout=2))
        except (OSError, ValueError, KeyError):
            return None

    def spectateurs(self):
        s = self.api("webrtcsessions/list")
        return sum(1 for x in (s or {}).get("items", []) if x.get("state") != "closed")

    def trop_d_essais(self, ip):
        t = time.time()
        self.essais[ip] = [x for x in self.essais.get(ip, []) if t - x < 60]
        return len(self.essais[ip]) >= 10

    def essai_rate(self, ip):
        if len(self.essais) > 1000:                 # beaucoup d'adresses inconnues : on oublie les anciennes
            self.essais = {k: v for k, v in self.essais.items() if v and time.time() - v[-1] < 60}
        self.essais.setdefault(ip, []).append(time.time())
        journal.warning("code spectateur refusé pour %s", ip if systeme.est_prive(ip) or ip == "127.0.0.1" else "une adresse Internet")

    def _suivre(self):
        octets, dernier, fige_depuis = 0, time.time(), None
        while not self.arret.wait(self.PAS):
            if self.mtx is None:
                return
            if self.mtx.poll() is not None:
                journal.error("MediaMTX s'est arrêté seul (code %s)", self.mtx.returncode)
                self.etat = {"phase": "erreur", "message": "Le serveur vidéo s'est arrêté tout seul. Clique sur « Démarrer » pour le relancer. "
                             "Le détail est dans les journaux (mediamtx.log)."}
                threading.Thread(target=self.arreter_apres_erreur, daemon=True).start()
                return
            p, t = self.api(f"paths/get/{CHEMIN}"), time.time()
            if p is None:
                continue
            o = p.get("bytesReceived", 0)
            if not p.get("ready"):
                octets, fige_depuis = 0, None
                self.historique.append((t, 0.0))
                self.etat = {"phase": "attente", "message": "Prêt. En attente de la console : ouvre Live Share sur la PS4.",
                             "spectateurs": self.spectateurs()}
                continue
            debit = max(0, o - octets) * 8 / self.PAS / 1e6 if octets else 0.0
            if o != octets:
                dernier, fige_depuis = t, None
            elif t - dernier > 1.5 and fige_depuis is None:
                fige_depuis = dernier
                journal.warning("plus de vidéo depuis 1,5 s")
            octets = o
            self.historique.append((t, round(debit, 2)))
            srt = next((c for c in (self.api("srtconns/list") or {}).get("items", []) if c.get("state") == "publish"), {})
            e = {"phase": "fige" if fige_depuis else "direct", "spectateurs": self.spectateurs(),
                 "debit": round(sum(d for _, d in list(self.historique)[-4:]) / 4, 2), "rtt": srt.get("msRTT"),
                 "pertes": srt.get("packetsReceivedLoss"), "abandons": srt.get("packetsReceivedDrop"), "paquets": srt.get("packetsReceived")}
            e["message"] = (f"Image figée depuis {t - fige_depuis:.0f} s : la liaison de la console faiblit." if fige_depuis
                            else "En direct.")
            if self.etat.get("phase") != e["phase"]:
                journal.info("état : %s", e["phase"])
            self.etat = e

    def arreter_apres_erreur(self):
        e = self.etat
        self.arreter()
        self.etat = e

    def lire_etat(self):
        e = dict(self.etat)
        e["historique"] = [d for _, d in self.historique]
        e["duree"] = int(time.time() - self.debut) if self.mtx else 0
        return e
