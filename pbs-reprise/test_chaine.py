"""Chaîne complète sur le PC : copie de PBS (fausse source, WSL) -> émetteur 0.3 -> SRT chiffré -> MediaMTX, avec deux « fins de jeu ».
Usage (Windows) : python test_chaine.py <mediamtx.exe> [dossier PBS dans WSL]. Ne dit rien de la vraie PS4."""
import re, subprocess, sys, time, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[1]; E = R / "emitter/build/v0.3/depot/emitter"; sys.path.insert(0, str(E / "tests"))
import test_pbs_e2e as e
t = e.t; PORT = 18480; dossier = sys.argv[2] if len(sys.argv) > 2 else "/root/pbs-reprise"
w = lambda p: "/mnt/" + str(p)[0].lower() + str(p)[2:].replace("\\", "/")
t.WORK = e.BUILD / "mtx_reprise"; t.WORK.mkdir(parents=True, exist_ok=True); KO = 0
def ok(c, m): global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {m}", flush=True)
def images():
    try: return int(re.search(rb'"frames":(\d+)', urllib.request.urlopen(f"http://127.0.0.1:{PORT}/status.json", timeout=2).read())[1])
    except OSError: return -1
sec = {k: t.rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 24), ("SRT_PASSPHRASE", 32), ("SRT_READ_PASSPHRASE", 32))}
V = R / "emitter/build/pbs-reprise/une-tranche.h264"          # une unité par image, comme PBS sur la PS4
if not V.exists(): subprocess.run(["wsl", "-d", "Ubuntu", "-u", "root", "-e", "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60", "-frames:v", "900", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-b:v", "6M", "-x264-params", "slices=1:keyint=60:min-keyint=60:scenecut=0:bframes=0", w(V)], check=True)
serveur = t.Server(Path(sys.argv[1]), t.write_mtx_config(sec)); serveur.start(); prog = pbs = None
try:
    pbs = subprocess.Popen(["wsl", "-d", "Ubuntu", "-u", "root", "-e", "python3", w(R / "pbs-reprise/test_reprise.py"), dossier, w(V), str(PORT), "80a70009"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ok(e.wait_for(lambda: images() >= 0, 60), "fausse console prête")
    ini, stop = e.write_ini("reprise", sec, PORT); prog = e.Prog(e.build(), ini, "reprise")
    ok(e.wait_for(lambda: "is publishing to path 'live'" in serveur.text(), 10), "direct publié")
    debut = images(); avant, arret, trous, fin, n = debut, None, [], time.time() + 40, 0
    while time.time() < fin:
        n = images()
        if n == avant: arret = arret or time.time()
        elif arret:
            if time.time() - arret > 1: trous.append(round(time.time() - arret, 1))
            arret = None
        avant = n; time.sleep(.1)
    ok(n > 1200 and len(trous) == 2, f"deux fins de jeu, deux reprises (images {n}, pauses {trous} s)")
    ok(prog.p.poll() is None, "émetteur toujours en marche")
    ok(serveur.text().count("is publishing to path 'live'") == 1, f"le direct n'a pas été coupé (publications : {serveur.text().count(chr(39) + 'live' + chr(39))})")
    code = prog.stop(stop); l = prog.text(); ok(code == 0, f"arrêt propre ({code})"); env = int(re.search(r"images envoyées (\d+)", l)[1]); du = 1200 + n - debut; ok(abs(env - du) < du * .05, f"images envoyées {env}, attendues environ {du}")   # 600 avant chaque panne ; PBS repart de 0
    ok(not any(v in l for v in sec.values()), "aucun secret dans le journal")
finally:
    try: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/stop", method="POST"), timeout=3).read()
    except OSError: pass
    if prog and prog.p.poll() is None: prog.p.kill()
    serveur.stop()
    if pbs:
        try: pbs.wait(15)
        except subprocess.TimeoutExpired: pbs.kill()
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
