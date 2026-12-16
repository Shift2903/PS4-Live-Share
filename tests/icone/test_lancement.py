"""Logique de l'icône PS4 contre une fausse console, sous Linux/WSL : python3 tests/icone/test_lancement.py"""
import socket, subprocess, sys, tempfile, threading, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; KO = 0
DEM, COURS, ARRET, GOLD, REDEM, EMET, INTER, FICH = range(8)
class Console:
    """PBS + chargeur GoldHEN. Le chargeur se bloque pour de bon si on s'y connecte sans rien envoyer, comme le vrai."""
    def __init__(s, pbs=False, fige=False, emetteur=0, pbs_demarre=True, chargeur=True, lent=False, emetteur_marche=True, reprise=True):
        s.__dict__.update(pbs=pbs, fige=fige, emetteur=emetteur, pbs_demarre=pbs_demarre, lent=lent, dates=[], emetteur_marche=emetteur_marche, reprise=reprise); s.recu, s.vides, s.reprises, s.n, s.maxi = [], 0, 0, 100, emetteur
        s.l9 = s.ecoute() if chargeur else None; s.p9 = s.l9.getsockname()[1] if chargeur else 1
        t = s.ecoute(); s.p7 = t.getsockname()[1]; t.close(); s.l7 = None
        if chargeur: threading.Thread(target=s.charge, daemon=True).start()
        if pbs: s.ouvre()
    def ecoute(s, port=0):
        x = socket.socket(); x.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); x.bind(("127.0.0.1", port)); x.listen(); return x
    def ouvre(s): s.l7 = s.ecoute(s.p7); s.pbs = True; threading.Thread(target=s.sert, daemon=True).start()
    def ferme(s):
        s.pbs = False
        if s.l7: s.l7.shutdown(2) if sys.platform != "win32" else None; s.l7.close(); s.l7 = None
    def charge(s):
        while True:
            c, _ = s.l9.accept(); s.dates.append(time.time()); d = b""; time.sleep(.6 if s.lent else 0)
            while (b := c.recv(65536)): d += b
            c.close()
            if not d: s.vides += 1; return
            s.recu.append((d[:1].decode(), len(d)))
            if d[:1] == b"P" and s.pbs_demarre: threading.Timer(.6, s.ouvre).start()
            if d[:1] == b"E" and s.emetteur_marche: s.emetteur += 1; s.maxi = max(s.maxi, s.emetteur)
            if d[:1] == b"S": s.emetteur = 0
    def sert(s):
        l = s.l7
        while True:
            try: c, _ = l.accept()
            except OSError: return
            q = c.recv(4096).decode()
            if q.startswith("POST /capture/restart"): s.reprises += 1; s.fige = s.fige and not s.reprise
            if not s.fige: s.n += 7
            b = '{"backend":"h264","frames":%d,"clients":%d}' % (s.n, 1 + s.emetteur)
            c.sendall(f"HTTP/1.1 200 OK\r\nContent-Length: {len(b)}\r\n\r\n".encode()); time.sleep(.005); c.sendall(b.encode()); c.close()
def essai(t, actions, attendu, envois, verif=lambda c: True, exe="", **k):
    global KO; c = Console(**k); r = subprocess.run([EXE + exe, str(c.p7), str(c.p9), actions], capture_output=True, text=True, timeout=40); e = [int(x) for x in r.stdout.split()]; time.sleep(.1)
    tailles = all(n == {"P": 6000000, "E": 70000, "S": 5000}[x] for x, n in c.recu); ok = e == attendu and "".join(x for x, _ in c.recu) == envois and tailles and c.vides == 0 and c.maxi <= 1 and all(b - a > .45 for a, b in zip(c.dates, c.dates[1:])) and verif(c) and r.returncode == 0
    KO += not ok; print(f"  [{'OK' if ok else 'ECHEC'}] {t}" + ("" if ok else f" : écrans {e}, envois {c.recu}, vides {c.vides}, reprises {c.reprises} {r.stderr[:200]}"), flush=True)
with tempfile.TemporaryDirectory() as T:
    EXE = T + "/essai"; compiler = lambda nom, *plus: subprocess.run(["clang", *plus, "-std=gnu11", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-I", R / "icone-ps4/src", R / "icone-ps4/src/lancement.c", R / "tests/icone/essai.c", "-o", EXE + nom], check=True); compiler(""); compiler("-ps4", "-DLS_MSG=0x40")   # 0x40 : envoi sans attente, la panne vue sur la console le 16/12
    essai("rien ne tourne : PBS puis l'émetteur, une fois chacun", "d", [COURS], "PSE")
    essai("tout tourne déjà : rien n'est renvoyé", "d", [COURS], "", pbs=True, emetteur=1)
    essai("PBS tourne, émetteur arrêté : émetteur seul", "d", [COURS], "SE", pbs=True)
    essai("image figée : reprise demandée à PBS, sans le relancer", "d", [COURS], "SE", lambda c: c.reprises == 1, pbs=True, fige=True)
    essai("image figée sans reprise possible : redémarrer la console", "d", [REDEM], "", lambda c: c.reprises == 1, pbs=True, fige=True, reprise=False)
    essai("PBS ne démarre pas : redémarrer la console, émetteur non lancé", "d", [REDEM], "P", pbs_demarre=False)
    essai("GoldHEN absent : expliqué", "d", [GOLD], "", chargeur=False)
    essai("chargeur lent à lire : programmes reçus entiers", "d", [COURS], "PSE", lent=True)
    essai("envoi sans attente, comme sur la PS4 : programmes reçus entiers", "d", [COURS], "PSE", exe="-ps4", lent=True)
    essai("émetteur qui ne prend pas la vidéo : signalé", "d", [EMET], "SE", pbs=True, emetteur_marche=False)
    essai("arrêt puis reprise : PBS jamais relancé", "dad", [COURS, ARRET, COURS], "PSESSE")
    essai("arrêt quand rien ne tourne : seul l'arrêt est envoyé", "a", [ARRET], "S")
    essai("surveillance : tout va bien", "dss", [COURS, COURS, COURS], "PSE")
    essai("PBS mort, ancien émetteur encore là : jamais deux émetteurs", "d", [COURS], "PSE", emetteur=1)
    essai("surveillance : émetteur disparu", "s", [EMET], "", pbs=True)
    essai("surveillance : PBS disparu", "s", [INTER], "")
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
