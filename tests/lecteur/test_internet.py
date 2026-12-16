"""Mode Internet de hebergement/maison/regarder.py, sans console ni Internet : python tests/lecteur/test_internet.py
La fausse console passe par l'adresse locale du PC, comme le ferait un port redirigé par la box."""
import os, re, secrets, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; V = R / "emitter/build/v0.3"; sys.path[:0] = [str(V / "depot/emitter/tests"), str(R / "hebergement/maison")]
import fake_pbs, regarder
SRT, PBS, PORTS, KO = 46890, 46520, "46889,46189,46997,46080", 0
def ok(c, t):
    global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {t}", flush=True)
def lance(*a): return subprocess.Popen([sys.executable, str(R / "hebergement/maison/regarder.py"), "--internet", "--sans-navigateur", "--ports", PORTS, *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", creationflags=0x200)
def lire(f): return dict(l.split("=", 1) for l in Path(f).read_text().splitlines() if "=" in l)
def ouvert(ip, port):
    try: socket.create_connection((ip, port), 1).close(); return True
    except OSError: return False
def emetteur(T, nom, ini, secondes):
    stop, log = T / (nom + ".stop"), T / (nom + ".log"); f = T / (nom + ".ini")
    f.write_text("\n".join(f"{k}={v}" for k, v in {**ini, "PBS_HOST": "127.0.0.1", "PBS_PORT": PBS, "LOG_FILE": log, "STOP_FILE": stop}.items()) + "\n", encoding="utf-8")
    p = subprocess.Popen([str(V / "depot/emitter/build/host/ps4-live-share.exe"), str(f)], stdout=subprocess.DEVNULL); time.sleep(secondes); stop.write_text("x"); p.wait(15); return log.read_text(encoding="utf-8", errors="replace")
with tempfile.TemporaryDirectory() as t:
    T = Path(t); base = T / "console.ini"; vieux = [secrets.token_hex(12), secrets.token_hex(12)]; net = T / "internet.ini"
    base.write_text(f"SERVER_HOST=192.168.1.10\nSERVER_PORT={SRT}\nPUBLISH_PASS={vieux[0]}\nSRT_PASSPHRASE={vieux[1]}\nSRT_LATENCY_MS=500\nPBS_HOST=127.0.0.1\n")
    p = lance("--config", str(net), "--adresse-publique", "203.0.113.7"); s = p.communicate(timeout=20)[0]; ok(p.returncode == 1 and "--preparer" in s and "Traceback" not in s, "pas encore préparé : refus expliqué")
    prep = ("--preparer", "--modele", str(base), "--config", str(net), "--adresse-publique", "203.0.113.7")
    p = lance(*prep); s0 = p.communicate(timeout=20)[0]; c = lire(net) if net.exists() else {}
    ok(p.returncode == 0 and c.get("SERVER_HOST") == "203.0.113.7" and c.get("SRT_LATENCY_MS") == "3000" and c.get("PBS_HOST") == "127.0.0.1", "réglage de la console créé : adresse publique, réserve de 3 s")
    ok(len(c.get("PUBLISH_PASS", "")) >= 24 and len(c.get("SRT_PASSPHRASE", "")) >= 24 and not {c.get("PUBLISH_PASS"), c.get("SRT_PASSPHRASE")} & set(vieux), "nouveaux secrets, différents de ceux de la maison")
    avant = net.read_bytes() if net.exists() else b""; p = lance(*prep); p.communicate(timeout=20); ok(avant != b"" and net.read_bytes() == avant, "deuxième préparation : rien n'est écrasé")
    if not c: print("\nRésultat : arrêt, mode absent."); sys.exit(1)
    p = lance("--config", str(net), "--adresse-publique", "203.0.113.99", "--minutes", "0.05"); s = p.communicate(timeout=30)[0]; ok("203.0.113.99" in s and "SERVER_HOST" in s, "adresse de la box changée : prévenu")
    pbs = fake_pbs.FakePBS(V / "depot/emitter/build/host/ref/spec.h264", PBS); pbs.start(); ip = regarder.adresse_locale()
    p = lance("--config", str(net), "--adresse-publique", "203.0.113.7", "--sortie", str(T / "d")); time.sleep(4); journal = T / "d/mediamtx.log"
    ok(ip not in ("127.0.0.1", "") and not regarder.libre(ip, SRT, True), f"SRT à l'écoute sur l'adresse du réseau local")
    ok(not any(ouvert(ip, int(x)) for x in PORTS.split(",")), "lecteur, mesures et page injoignables depuis le réseau")
    ici = {**c, "SERVER_HOST": ip}; pub = lambda: journal.read_text(errors="replace").count("is publishing")
    emetteur(T, "a", {**ici, "SRT_PASSPHRASE": secrets.token_hex(16)}, 4); ok(pub() == 0, "mauvaise phrase secrète : refusée")
    emetteur(T, "b", {**ici, "PUBLISH_PASS": secrets.token_hex(16)}, 4); ok(pub() == 0, "mauvais mot de passe : refusé")
    emetteur(T, "c", {**ici, "PUBLISH_PASS": vieux[0], "SRT_PASSPHRASE": vieux[1]}, 4); ok(pub() == 0, "anciens secrets de la maison : refusés")
    l = emetteur(T, "d", ici, 10); ok(pub() == 1 and "connecté" in l and "latence 3000 ms" in l, "bonne console : acceptée, réserve de 3 s")
    time.sleep(1); os.kill(p.pid, signal.CTRL_BREAK_EVENT); s = p.communicate(timeout=20)[0]; print("    | " + "\n    | ".join(s.splitlines()))
    ok("Console connectée" in s and p.returncode == 0, "états affichés, arrêt propre"); n = re.search(r"refusées : (\d+)", s); ok(n is not None and int(n[1]) >= 3, "les intrus sont comptés")
    ok(not any(x in s0 + s + journal.read_text(errors="replace") for x in [*vieux, c["PUBLISH_PASS"], c["SRT_PASSPHRASE"]]), "aucun secret affiché ni journalisé"); pbs.stop()
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
