"""Suivi de l'adresse de la box, contre un faux Cloudflare : python tests/dns/test_suivre.py. Aucun accès à Internet."""
import json, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
R = Path(__file__).resolve().parents[2]; P = R / "tools/dns/suivre_adresse.py"; KO = 0; JETON, NOM = "jeton-de-test-0123456789", "r-test.exemple.fr"
class CF(BaseHTTPRequestHandler):
    fiches, ecrits, panne = [], [], False
    def rep(self, code, o): d = json.dumps(o).encode(); self.send_response(code); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
    def faire(self):
        n = int(self.headers.get("Content-Length") or 0); corps = json.loads(self.rfile.read(n)) if n else None
        if CF.panne: return self.rep(500, {"success": False})
        if self.headers.get("Authorization") != "Bearer " + JETON: return self.rep(403, {"success": False, "errors": [{"message": "Authentication error"}]})
        if self.command == "GET": return self.rep(200, {"success": True, "result": [f for f in CF.fiches if "name=" + f["name"] in self.path]})
        CF.ecrits.append((self.command, self.path, corps)); i = self.path.rsplit("/", 1)[1]
        if self.command == "POST": CF.fiches.append({"id": "neuf", **corps})
        else: [f.update(corps) for f in CF.fiches if f["id"] == i]
        self.rep(200, {"success": True, "result": {}})
    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = faire
    def log_message(self, *a): pass
s = HTTPServer(("127.0.0.1", 0), CF); threading.Thread(target=s.serve_forever, daemon=True).start()
f = lambda i, ip, t="A", n=NOM, p=False: {"id": i, "type": t, "name": n, "content": ip, "proxied": p, "ttl": 60}
def essai(titre, fiches, args, code, ecrits, adresses, jeton=JETON, ip="203.0.113.8", nom=NOM, dit="", panne=False):
    global KO; CF.fiches, CF.ecrits, CF.panne = [dict(x) for x in fiches], [], panne
    with tempfile.TemporaryDirectory() as t:
        e = Path(t) / "cf.env"; e.write_text(f"JETON={jeton}\nZONE={'a' * 32}\nNOM={nom}\n")
        r = subprocess.run([sys.executable, str(P), "--reglages", str(e), "--api", f"http://127.0.0.1:{s.server_port}", "--adresse", ip, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    o = r.stdout + r.stderr; bon = r.returncode == code and [w[0] for w in CF.ecrits] == ecrits and [x["content"] for x in CF.fiches] == adresses and jeton not in o and "Traceback" not in o and dit in o and all(w[2].get("proxied") is False for w in CF.ecrits)
    KO += not bon; print(f"  [{'OK' if bon else 'ECHEC'}] {titre}" + ("" if bon else f" : code {r.returncode}, écrits {CF.ecrits}, fiches {CF.fiches}, {o[-300:]}"), flush=True)
A = ["--appliquer"]; autre = f("x", "198.51.100.1", n="live.exemple.fr", p=True)
essai("adresse déjà bonne : rien n'est écrit", [f("1", "203.0.113.8")], A, 0, [], ["203.0.113.8"])
essai("adresse changée : mise à jour, les autres noms restent", [autre, f("1", "203.0.113.7")], A, 0, ["PATCH"], ["198.51.100.1", "203.0.113.8"])
essai("sans --appliquer : annoncé, pas écrit", [f("1", "203.0.113.7")], [], 0, [], ["203.0.113.7"], dit="--appliquer")
essai("nom absent : refus sans --creer", [autre], A, 1, [], ["198.51.100.1"], dit="--creer")
essai("nom absent avec --creer : créé", [autre], [*A, "--creer"], 0, ["POST"], ["198.51.100.1", "203.0.113.8"])
essai("nom déjà pris par un site (CNAME) : refus", [f("1", "site.exemple", "CNAME")], [*A, "--creer"], 1, [], ["site.exemple"])
essai("deux fiches pour le nom : refus", [f("1", "203.0.113.7"), f("2", "203.0.113.6")], A, 1, [], ["203.0.113.7", "203.0.113.6"])
essai("nom du site public : toujours refusé", [f("1", "203.0.113.7", n="live.ondewave.fr")], A, 1, [], ["203.0.113.7"], nom="live.ondewave.fr")
essai("domaine principal : toujours refusé", [f("1", "203.0.113.7", n="ondewave.fr")], A, 1, [], ["203.0.113.7"], nom="ondewave.fr")
essai("adresse privée : refus", [f("1", "203.0.113.7")], A, 1, [], ["203.0.113.7"], ip="192.168.1.10")
essai("mauvais jeton : expliqué, jeton jamais affiché", [f("1", "203.0.113.7")], A, 1, [], ["203.0.113.7"], jeton="faux-jeton-9876543210")
essai("Cloudflare en panne : expliqué", [f("1", "203.0.113.7")], A, 1, [], ["203.0.113.7"], panne=True)
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
