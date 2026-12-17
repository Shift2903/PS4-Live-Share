"""Reprise de la capture après 80a70009, sur une copie de PBS et une fausse source Avcap (Linux/WSL).
Usage : python3 test_reprise.py <dossier PBS> <vidéo .h264>. La vraie reprise sur PS4 n'est pas prouvée par ce test."""
import os, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
P, V = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); S = P / "payload/src"; KO, PORT = 0, 18390
def compiler(T, rapide=True):
    subprocess.run([sys.executable, P / "payload/embed_assets.py"], check=True, stdout=subprocess.DEVNULL)
    mock = (P / "tests/ps4/capture/mock_avcap.c").read_text(); a = "  const nal_t *frame = &nals[next_nal++ % nal_count];"; assert mock.count(a) == 1
    # Panne injectée : après APRES images d'une ouverture, l'erreur CODE ; plus jamais après FOIS pannes.
    mock = mock.replace(a, '''  { static unsigned ouverture, images, pannes; if (ouverture != open_count) { ouverture = open_count; images = 0; }
    if (pannes < strtoul(getenv("FOIS"), 0, 10) && images++ >= strtoul(getenv("APRES"), 0, 10)) { ++pannes; return (int32_t)strtoul(getenv("CODE"), 0, 16); } }
''' + a); (T / "mock.c").write_text(mock)
    c = ["clang", "-std=gnu11", "-g", "-fsanitize=address,undefined", "-pthread", "-w", *(["-DPBS_REPRISE_SAINE_MS=800", "-DPBS_REPRISE_PAUSE_MS=100"] if rapide else []), f"-I{P}/tests/stubs", f"-I{S}", f"-I{P}/payload/build/generated", f'-DPBS_PS4_DATA_ROOT="{T}/data"']
    subprocess.run([*c, "-DPBS_PS4_REMOTE_AVCAP=1", "-Dmain=pbs_ps4_entry", "-c", S / "platform/ps4/main.c", "-o", T / "e.o"], check=True)
    subprocess.run([*c, T / "e.o", T / "mock.c", S / "common/http/server.c", S / "common/input/controller.c", S / "common/diagnostics/problem_log.c", "-o", T / "pbs"], check=True)
def essai(T, titre, code, apres, fois, duree, attendu, arret=False):
    global KO, PORT; PORT += 1; (T / "data/ps4").mkdir(parents=True, exist_ok=True); u = f"http://127.0.0.1:{PORT}"
    e = {**os.environ, "PBS_MOCK_H264": str(V), "PBS_MOCK_REQUIRE_PRESTART_INFO": "1", "PBS_MOCK_EXPECT_READ_FLAGS": "1", "CODE": code, "APRES": str(apres), "FOIS": str(fois)}
    p = subprocess.Popen([T / "pbs", "avserve", str(PORT)], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True); fin = time.time() + duree
    while time.time() < fin and p.poll() is None: time.sleep(.05)
    vivant = p.poll() is None; n = []
    if vivant:
        for _ in range(2): n.append(int(re.search(rb'"frames":(\d+)', urllib.request.urlopen(u + "/status.json", timeout=3).read())[1])); time.sleep(.4)
        urllib.request.urlopen(urllib.request.Request(u + "/stop", method="POST"), timeout=3).read()
    err = p.communicate(timeout=15)[1]; j = (T / "data/ps4/capture.txt").read_text(); m = re.search(r"MOCK totals open=(\d+) stop=(\d+) close=(\d+) term=(\d+)", j); o = [int(x) for x in m.groups()] if m else []
    ok = vivant == attendu[0] and len(o) == 4 and o[0] == attendu[1] and o[0] == o[1] == o[2] and o[3] == 1 and "Sanitizer" not in err and "runtime error" not in err and (not vivant or n[1] > n[0])
    KO += not ok; print(f"  [{'OK' if ok else 'ECHEC'}] {titre} (en vie {vivant}, ouvertures/arrêts/fermetures/fin {o}, images {n})" + ("" if ok else " " + err[:300]), flush=True)
with tempfile.TemporaryDirectory() as t:
    T = Path(t); seul = len(sys.argv) > 3; compiler(T, not seul)
    if seul:                                               # <port> <code> : fausse console seule, vraie pause, 2 pannes, pour test_chaine.py
        (T / "data/ps4").mkdir(parents=True); e = {**os.environ, "PBS_MOCK_H264": str(V), "CODE": sys.argv[4], "APRES": "600", "FOIS": "2"}
        sys.exit(subprocess.run([T / "pbs", "avserve", sys.argv[3]], env=e).returncode)
    essai(T, "jeu quitté une fois : la capture reprend", "80a70009", 60, 1, 5, (True, 2))
    essai(T, "six jeux dans la soirée : elle reprend six fois", "80a70009", 60, 6, 13, (True, 7))
    essai(T, "erreur permanente : abandon propre après 3 reprises", "80a70009", 0, 999, 8, (False, 4))
    essai(T, "autre erreur : arrêt immédiat, comme l'original", "80a70001", 60, 1, 5, (False, 1))
    essai(T, "aucune erreur : rien ne change", "80a70009", 0, 0, 3, (True, 1))
    v = T / "data/ps4/capture-precedent.txt"; ok = v.exists() and "MOCK totals" in v.read_text(); KO += not ok   # journal de l'essai d'avant
    print(f"  [{'OK' if ok else 'ECHEC'}] le journal du lancement précédent est gardé", flush=True)
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
