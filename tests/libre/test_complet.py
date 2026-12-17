"""Live Share Libre de bout en bout, sans console : copie propre du dépôt -> installer.py -> vrai émetteur (version PC) -> réception.
Le délai choisi doit vraiment servir : une coupure de 2 s se voit avec 0,5 s de délai, pas avec 3 s. Usage : python tests/libre/test_complet.py"""
import os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; V = R / "emitter/build/v0.3"; sys.path[:0] = [str(V / "depot/emitter/tests"), str(R / "tools/reseau")]
import fake_pbs, test_reseau, wifi
SRT, RELAIS, PBS, KO = 47890, 47891, 47520, 0
def ok(c, t, plus=""): global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {t}" + ("" if c else f" : {plus}"), flush=True)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    T = Path(t); C = T / "copie"
    for f in subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=R, capture_output=True, text=True, encoding="utf-8").stdout.splitlines():
        if not f.startswith("emitter/"): (C / f).parent.mkdir(parents=True, exist_ok=True); shutil.copy(R / f, C / f)
    ref = T / "ref.ini"; ref.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={SRT}\nPUBLISH_PASS=essai-publier\nSRT_PASSPHRASE=essai-phrase-123\n"); d = T / "libre"; x = d / "mediamtx-1.22.1/mediamtx.exe"; x.parent.mkdir(parents=True); shutil.copy(V / "mediamtx-1.22.1/mediamtx.exe", x)
    inst = lambda *a: [sys.executable, str(C / "libre/installer.py"), "--dossier", str(d), *a]; (d / "envoye").write_text("ok")
    net = test_reseau.NetSim(RELAIS, SRT); net.start(); pbs = fake_pbs.FakePBS(V / "depot/emitter/build/host/ref/spec.h264", PBS); pbs.start(); gels = {}
    sys.path.insert(0, str(C / "libre")); import installer; installer.regarder.MEDIAMTX = x; installer.preparer(d / "config.ini", reprendre=str(ref)); base = (d / "config.ini").read_text(encoding="utf-8")
    for delai in (500, 3000):
        ps4, stop = T / "ps4.ini", T / f"stop{delai}"; c = dict(l.split("=", 1) for l in base.splitlines() if "=" in l); c.update(SERVER_PORT=RELAIS, PBS_PORT=PBS, SRT_LATENCY_MS=delai, LOG_FILE=T / f"e{delai}.log", STOP_FILE=stop); ps4.write_text("".join(f"{k}={v}\n" for k, v in c.items()), encoding="utf-8")
        p = subprocess.Popen(inst("--sans-navigateur", "--ports", "47889,47189,47997,47080", "--sortie", str(T / f"d{delai}")), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", creationflags=0x200, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        time.sleep(4); e = subprocess.Popen([str(V / "depot/emitter/build/host/ps4-live-share.exe"), str(ps4)], stdout=subprocess.DEVNULL); time.sleep(12); debut = time.time(); net.cut = True; time.sleep(2); net.cut = False; time.sleep(12); fin = time.time()
        stop.write_text("x"); e.wait(15); os.kill(p.pid, signal.CTRL_BREAK_EVENT); s = p.communicate(timeout=30)[0]
        ok("Console connectée" in s and "Tout est arrêté" in s and "essai-ph" not in s and "essai-pu" not in s, f"délai {delai} ms : direct reçu, arrêt propre, aucun mot de passe affiché", s[-600:])
        ok(f"latence {delai} ms" in (T / f"e{delai}.log").read_text(encoding="utf-8", errors="replace"), f"délai {delai} ms : pris par l'émetteur")
        gels[delai] = [round(b - a, 1) for a, b in wifi.gels(T / f"d{delai}/images.csv", .8) if debut - 1 < a < fin]
    ok(gels[500] and max(gels[500]) > 1 and not gels[3000], f"coupure de 2 s : gels {gels[500]} avec 0,5 s de délai, {gels[3000]} avec 3 s"); net.stop(); pbs.stop()
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
