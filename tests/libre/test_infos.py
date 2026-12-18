"""Touche Triangle de Live Share Libre (libre/src/infos.c), testée sur PC.

Sous Windows : python tests/libre/test_infos.py
  1. compile le pilote dans WSL (gcc) et vérifie lecture des réglages, adresse locale, refus des mauvaises réponses,
     et le test de connexion contre un vrai serveur SRT (ffmpeg + libsrt, dans WSL) ;
  2. envoie le paquet fabriqué par le code C au vrai MediaMTX 1.22.1 du projet (sur 127.0.0.1) et fait juger
     sa réponse par le code C. Rien n'est envoyé à la console."""
import socket, subprocess, sys, tempfile, time
from pathlib import Path

R = Path(__file__).resolve().parents[2]; KO = 0
MTX = R / "emitter/build/v0.3/mediamtx-1.22.1/mediamtx.exe"


def ok(c, t, plus=""):
    global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {t}" + ("" if c else f" : {plus}"))


def wsl_chemin(p):
    p = str(p).replace("\\", "/"); return f"/mnt/{p[0].lower()}{p[2:]}"


def wsl(cmd, timeout=60):
    r = subprocess.run(["wsl.exe", "-e", "bash", "-c", cmd], capture_output=True, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip(), r.stderr.decode("utf-8", "replace").strip()


SRC, ESSAI, EXE = wsl_chemin(R / "libre/src"), wsl_chemin(R / "tests/libre/essai_infos.c"), "/tmp/essai_infos"
code, _, err = wsl(f"gcc -std=gnu11 -O2 -Wall -Wextra -Werror -I'{SRC}' '{SRC}/infos.c' '{ESSAI}' -o {EXE}")
ok(code == 0, "le code compile sans avertissement (gcc, -Werror)", err)
if code:
    sys.exit(1)
pilote = lambda *a, timeout=30: wsl(" ".join([EXE] + [f"'{x}'" for x in a]), timeout)[1]

print("Réglages")
for nom, texte, attendu in (
        ("fichier de l'application", "# PS4 Live Share\nSERVER_HOST=93.184.216.34\nSERVER_PORT=8890\nPUBLISH_PASS=abc\nSRT_PASSPHRASE=x\n", "93.184.216.34 8890"),
        ("fin de ligne Windows et espaces", "SERVER_HOST=direct.exemple.fr \r\nSERVER_PORT= 9000\r\n".replace("= ", "="), "direct.exemple.fr 9000"),
        ("port manquant", "SERVER_HOST=1.2.3.4\n", "ERREUR"),
        ("port impossible", "SERVER_HOST=1.2.3.4\nSERVER_PORT=70000\n", "ERREUR"),
        ("adresse vide", "SERVER_HOST=\nSERVER_PORT=8890\n", "ERREUR"),
        ("fichier vide", "", "ERREUR")):
    f = Path(tempfile.mkdtemp()) / "config.ini"; f.write_bytes(texte.encode())
    lu = pilote("config", wsl_chemin(f)); ok(lu == attendu, f"config.ini : {nom}", lu)

print("Adresse de la console")
ip = pilote("ip"); ok(ip.count(".") == 3 and not ip.startswith("127."), "adresse locale trouvée sans envoyer de paquet", ip)

print("Réponses refusées")
h = pilote("paquet", "1234"); ok(len(h) == 128 and h.startswith("80000000"), "paquet d'induction de 64 octets", h)
bonne = "80000000" + "00" * 8 + "000004d2" + "00000005" + "0000" + "4a17" + "00" * 12 + "00000001" + "00" * 24
ok(pilote("reponse", "1234", bonne) == "1", "réponse adressée au bon identifiant : acceptée")
ok(pilote("reponse", "999", bonne) == "0", "autre identifiant : refusée")
ok(pilote("reponse", "1234", bonne[:120]) == "0", "réponse trop courte : refusée")
ok(pilote("reponse", "1234", "00000000" + bonne[8:]) == "0", "paquet de données : refusé")

print("Test de connexion (ffmpeg + libsrt dans WSL)")
port = 21000 + int(time.time()) % 2000
serveur = subprocess.Popen(["wsl.exe", "-e", "bash", "-c",
                            f"exec timeout 25 ffmpeg -hide_banner -loglevel error -i 'srt://127.0.0.1:{port}?mode=listener&passphrase=0123456789abcdefXY&pbkeylen=16' -f null -"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(3)
try:
    ok(pilote("tester", "127.0.0.1", str(port), "800", "3") == "0", "serveur SRT avec mot de passe : PC joignable")
    ok(pilote("tester", "127.0.0.1", str(port + 1), "500", "2") == "3", "port fermé : pas de réponse")
    ok(pilote("tester", "nom-qui-n-existe-pas.invalid", str(port), "500", "1") == "1", "nom introuvable : expliqué")
    ok(pilote("tester", "", str(port), "500", "1") == "1", "adresse vide : expliquée")
finally:
    serveur.kill()
# faux serveur qui répond n'importe quoi
code, sortie, _ = wsl(f"python3 - <<'E'\nimport socket,subprocess,threading\ns=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind(('127.0.0.1',0));p=s.getsockname()[1]\n"
                      f"def r():\n  while True:\n    d,a=s.recvfrom(2000);s.sendto(b'\\x80'+d[1:12]+b'\\0\\0\\0\\0'+d[16:],a)\n"
                      f"threading.Thread(target=r,daemon=True).start()\nprint(subprocess.run(['{EXE}','tester','127.0.0.1',str(p),'400','2'],capture_output=True,text=True).stdout.strip())\nE")
ok(sortie == "3", "réponse qui n'est pas pour nous : ignorée", sortie)

print("Test contre le vrai MediaMTX 1.22.1 (Windows, 127.0.0.1)")
if not MTX.exists():
    ok(False, "MediaMTX présent", str(MTX))
else:
    d = Path(tempfile.mkdtemp()); p2 = 22000 + int(time.time()) % 2000
    (d / "m.yml").write_text(f"logLevel: info\nrtsp: no\nrtmp: no\nhls: no\nwebrtc: no\napi: no\nsrt: yes\nsrtAddress: 127.0.0.1:{p2}\n"
                             "paths:\n  live:\n    srtPublishPassphrase: 0123456789abcdefXY\n", encoding="utf-8")
    m = subprocess.Popen([str(MTX), str(d / "m.yml")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
        s.sendto(bytes.fromhex(pilote("paquet", "4321")), ("127.0.0.1", p2))
        try:
            rep = s.recv(2000).hex()
        except OSError:
            rep = ""
        ok(bool(rep), "MediaMTX répond au paquet du code C", "aucune réponse")
        ok(pilote("reponse", "4321", rep) == "1", "le code C reconnaît la réponse de MediaMTX", rep[:80])
        ok(pilote("reponse", "4322", rep) == "0", "et la refuse pour un autre identifiant")
    finally:
        m.kill()

print(f"\nRésultat : {KO} échec(s)."); sys.exit(min(KO, 100))
