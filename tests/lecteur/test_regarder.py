"""Essai complet de hebergement/maison/regarder.py, sans console (127.0.0.1) : python tests/lecteur/test_regarder.py
Faux PBS -> émetteur (version PC) -> relais coupé 3 s -> regarder.py. Vérifie démarrage, gel noté, refus, arrêt propre."""
import csv, os, secrets, signal, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; V = R / "emitter/build/v0.3"; sys.path[:0] = [str(V / "depot/emitter/tests"), str(R / "hebergement/maison"), str(R / "tools/reseau")]
import fake_pbs, test_reseau, regarder, wifi
SRT, RELAIS, PBS, PORTS, KO = 46890, 46891, 46520, "46889,46189,46997,46080", 0
def ok(c, t):
    global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {t}", flush=True)
def lance(ini, *a): return subprocess.Popen([sys.executable, str(R / "hebergement/maison/regarder.py"), "--config", str(ini), "--sans-navigateur", "--ports", PORTS, *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", creationflags=0x200)
with tempfile.TemporaryDirectory() as t:
    T = Path(t); sec = [secrets.token_hex(12) for _ in range(2)]; reg = f"PUBLISH_PASS={sec[0]}\nSRT_PASSPHRASE={sec[1]}\n"
    pc, mauvais, ps4, stop = T / "pc.ini", T / "autre.ini", T / "ps4.ini", T / "stop"; pc.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={SRT}\n" + reg); mauvais.write_text("SERVER_HOST=192.0.2.9\n" + reg)
    ps4.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={RELAIS}\n{reg}PBS_HOST=127.0.0.1\nPBS_PORT={PBS}\nSRT_LATENCY_MS=500\nLOG_FILE={T/'e.log'}\nSTOP_FILE={stop}\n", encoding="utf-8")
    p = lance(mauvais); s = p.communicate(timeout=20)[0]; ok(p.returncode == 1 and "192.0.2.9" in s and "Traceback" not in s, "adresse du PC changée : refus expliqué")
    net = test_reseau.NetSim(RELAIS, SRT); net.start(); pbs = fake_pbs.FakePBS(V / "depot/emitter/build/host/ref/spec.h264", PBS); pbs.start()
    p = lance(pc, "--diagnostic", "--sortie", str(T / "d")); time.sleep(4); e = subprocess.Popen([str(V / "depot/emitter/build/host/ps4-live-share.exe"), str(ps4)], stdout=subprocess.DEVNULL); time.sleep(10)
    q = lance(pc); s = q.communicate(timeout=20)[0]; ok(q.returncode == 1 and "déjà utilisé" in s, "deuxième lancement : refus expliqué, le premier continue")
    coupe = time.time(); net.cut = True; time.sleep(3); net.cut = False; time.sleep(8)
    js = urllib.request.urlopen("http://127.0.0.1:46080/player.js").read(); ok(b"http://127.0.0.1:46889/live/whep" in js, "lecteur servi, dirigé vers ce PC")
    stop.write_text("x"); ok(e.wait(15) == 0, "émetteur arrêté"); time.sleep(2)
    os.kill(p.pid, signal.CTRL_BREAK_EVENT); s = p.communicate(timeout=20)[0]; print("    | " + "\n    | ".join(s.splitlines()))
    ok("Console connectée" in s and "La vidéo revient" in s and "En attente de la console" in s.split("revient")[-1], "états affichés : connectée, gel, retour, fin")
    g = [x for x in wifi.gels(T / "d/images.csv", 1.0)]; ok(len(g) == 1 and abs(g[0][0] - coupe) < 1.5 and 2 < g[0][1] - g[0][0] < 5, f"gel noté au bon moment ({[round(b - a, 1) for a, b in g]} s)")
    ok("autre (console non suivie)" in s and "Tout est arrêté" in s and p.returncode == 0, "gel classé, arrêt propre")
    ok(all(regarder.libre("127.0.0.1", x) for x in (46889, 46997, 46080)) and regarder.libre("127.0.0.1", SRT, True), "ports rendus : MediaMTX bien arrêté")
    tout = s + (T / "d/mediamtx.log").read_text(errors="replace"); ok(not any(x in tout for x in sec), "aucun secret affiché ni journalisé")
    p = lance(pc, "--sortie", str(T / "d2")); time.sleep(4); p.kill(); p.wait(); time.sleep(1); ok(regarder.libre("127.0.0.1", SRT, True), "fenêtre fermée d'un coup : MediaMTX s'arrête aussi")
    net.stop(); pbs.stop()
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
