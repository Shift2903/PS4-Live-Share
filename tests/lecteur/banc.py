"""banc.py <dossier du lecteur> [bloque] : banc local du lecteur web, sans console ni Internet (127.0.0.1 seulement).

Chaîne réelle : faux PBS -> émetteur (version PC) -> relais qu'on peut couper -> MediaMTX 1.22.1, avec la configuration
de hebergement/serveur -> lecteur servi sur http://localhost:8081/voir. Secrets tirés au hasard à chaque lancement.
Commandes : GET /couper?s=6 (silence du Wi-Fi), /arreter (source), /relancer (source), /fin (arrête le banc). « bloque » : la vidéo est
annoncée sur une adresse injoignable, comme derrière un réseau qui filtre. window.journal liste les états affichés."""
import base64, hashlib, re, secrets, subprocess, sys, threading, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
R = Path(__file__).resolve().parents[2]; V = R / "emitter/build/v0.3"; sys.path.insert(0, str(V / "depot/emitter/tests"))
import fake_pbs, test_reseau
SITE, BLOQUE = Path(sys.argv[1]).resolve(), "bloque" in sys.argv[2:]
T = V / "banc-lecteur"; T.mkdir(exist_ok=True); SRT, RELAIS, PBS, WHEP, MEDIA = 47890, 47891, 47520, 47889, 47189
sec = {k: secrets.token_hex(12) for k in ("pub", "srt", "srtr", "code")}; H = lambda s: base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
y = (R / "hebergement/serveur/mediamtx.template.yml").read_text(encoding="utf-8")
for a, b in {"__PUBLISH_HASH__": H(sec["pub"]), "__SRT_PASSPHRASE__": sec["srt"], "__SRT_READ_PASSPHRASE__": sec["srtr"], "__PUBLIC_IP__": "192.0.2.1" if BLOQUE else "127.0.0.1",
             "__SPECTATEURS__": f"  - user: viewer\n    pass: 'sha256:{H(sec['code'])}'\n    ips: []\n    permissions:\n      - action: read\n        path: live",
             "srtAddress: :8890": f"srtAddress: 127.0.0.1:{SRT}", "webrtcAddress: :8889": f"webrtcAddress: 127.0.0.1:{WHEP}", "'https://live.ondewave.fr'": "'http://localhost:8081'",
             "UDPAddress: :8189": f"UDPAddress: 127.0.0.1:{MEDIA}", "TCPAddress: :8189": f"TCPAddress: 127.0.0.1:{MEDIA}"}.items():
    assert a in y, a; y = y.replace(a, b)
conf, ini, stop = T / "mediamtx.yml", T / "tmp.ini", T / "stop"; conf.write_text(y, encoding="utf-8"); stop.unlink(missing_ok=True)
ini.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={RELAIS}\nPUBLISH_PASS={sec['pub']}\nSRT_PASSPHRASE={sec['srt']}\nPBS_HOST=127.0.0.1\nPBS_PORT={PBS}\nSRT_LATENCY_MS=500\nLOG_FILE={T/'emitter.log'}\nSTOP_FILE={stop}\n", encoding="utf-8")
net = test_reseau.NetSim(RELAIS, SRT); net.start(); b = V / "depot/emitter/build/host"; pbs = fake_pbs.FakePBS(b / "ref/spec.h264", PBS); pbs.start(); src = None
def lancer():
    global src
    stop.unlink(missing_ok=True); src = subprocess.Popen([str(b / "ps4-live-share.exe"), str(ini)], stdout=subprocess.DEVNULL)
def couper(s): net.cut = True; time.sleep(s); net.cut = False
JOURNAL = b"""<script>window.journal=[];const t0=performance.now();document.addEventListener('DOMContentLoaded',()=>{let a='';setInterval(()=>{const v=document.getElementById('overlay').classList.contains('is-hidden')
?'':' | '+document.getElementById('overlay-text').textContent;const e=document.getElementById('status-text').textContent+v;if(e!==a){a=e;journal.push(((performance.now()-t0)/1000).toFixed(1)+' s  '+e)}},100)})</script>"""
class S(SimpleHTTPRequestHandler):
    def do_GET(self):
        u, _, q = self.path.partition("?")
        if u == "/voir": self.send_response(302); self.send_header("Location", "/#token=" + ("mauvais-code" if q == "faux" else sec["code"])); return self.end_headers()
        c = {"/couper": lambda: threading.Thread(target=couper, args=(float(q[2:] or 6),)).start(), "/arreter": lambda: stop.write_text("x"), "/relancer": lancer, "/fin": lambda: threading.Thread(target=self.server.shutdown).start()}.get(u)
        if c: c(); d, t = b"ok", "text/plain"
        elif u == "/": d, t = (SITE / "index.html" if (SITE / "index.html").exists() else R / "website/index.html").read_bytes().replace(b"<script", JOURNAL + b"<script", 1), "text/html"
        elif u == "/player.js": d, t = re.sub(rb"https://stream\.ondewave\.fr/", f"http://127.0.0.1:{WHEP}/".encode(), (SITE / "player.js").read_bytes()), "text/javascript"
        else: return super().do_GET()
        self.send_response(200); self.send_header("Content-Type", t + "; charset=utf-8"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
    def end_headers(self): self.send_header("Cache-Control", "no-store"); super().end_headers()
    def log_message(self, *a): pass
with open(T / "mediamtx.log", "w") as L:
    mtx = subprocess.Popen([str(V / "mediamtx-1.22.1/mediamtx.exe"), str(conf)], stdout=L, stderr=L)
    try: time.sleep(1); lancer(); print("http://localhost:8081/voir", flush=True); ThreadingHTTPServer(("127.0.0.1", 8081), partial(S, directory=str(R / "website"))).serve_forever()
    except KeyboardInterrupt: pass
    finally:
        stop.write_text("x")
        try: src.wait(10)
        except subprocess.TimeoutExpired: src.kill()
        mtx.kill(); net.stop(); pbs.stop(); [f.unlink(missing_ok=True) for f in (conf, ini, stop)]
