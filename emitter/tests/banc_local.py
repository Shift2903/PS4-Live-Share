#!/usr/bin/env python3
"""Banc local : simule toute la chaîne sur le PC, serveur distant compris.

    faux PBS (port 7520) -> ps4-live-share.exe -> MediaMTX local (config du serveur)
                                                  -> site local (lecteur WebRTC)

Il s'appuie sur tests/local/prepare-local-test.ps1, qui produit dans tests/local/out/ :
  - la config MediaMTX du serveur, n'écoutant que sur 127.0.0.1 ;
  - une copie du site pointée sur ce MediaMTX ;
  - des secrets de TEST aléatoires (jamais ceux du serveur).
Ce banc y ajoute out/emetteur.ini, les réglages de l'émetteur pour ces secrets de test.

Usage :
  python banc_local.py chemin\\mediamtx.exe [--duree 120]
      lance tout, affiche l'adresse du lecteur et s'arrête au bout de --duree secondes
      ou sur Ctrl+C (arrêt propre de l'émetteur par son fichier d'arrêt) ;
  python banc_local.py --console <ip-du-pc>
      prépare seulement, pour le premier essai avec la vraie console sur le même réseau :
      out/mediamtx.lan.yml (MediaMTX écoutant sur toutes les interfaces, port 8890) et
      out/config-console.ini (SERVER_HOST = ip du PC). Ne lance rien. Au premier lancement
      de MediaMTX en mode réseau, Windows demandera d'autoriser le pare-feu : c'est à
      l'utilisateur de répondre.
Les secrets de test ne sont jamais affichés : ils restent dans tests/local/out/ (ignoré par Git).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMITTER = HERE.parent
REPO = EMITTER.parent
LOCAL = REPO / "tests" / "local"
OUT = LOCAL / "out"
sys.path.insert(0, str(HERE))


def prepare() -> dict:
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(LOCAL / "prepare-local-test.ps1")], capture_output=True, text=True)
    if r.returncode:
        sys.exit("échec de prepare-local-test.ps1 :\n" + r.stderr[-800:])
    text = (OUT / "commands.txt").read_text(encoding="utf-8")
    sec = {}
    for k in ("PUBLISH_PASS", "SRT_PASSPHRASE", "VIEWER_TOKEN"):
        m = re.search(rf"^{k}=(\S+)$", text, re.M)
        if not m:
            sys.exit(f"{k} introuvable dans commands.txt")
        sec[k] = m.group(1)
    return sec


def write_ini(path: Path, sec: dict, host: str, extra: str = "") -> None:
    path.write_text(f"SERVER_HOST={host}\nSERVER_PORT=8890\nPUBLISH_PASS={sec['PUBLISH_PASS']}\n"
                    f"SRT_PASSPHRASE={sec['SRT_PASSPHRASE']}\nSRT_KEY_LEN=16\nSRT_LATENCY_MS=200\n"
                    f"PBS_HOST=127.0.0.1\nPBS_PORT=7520\nKEYFRAME_MS=1000\n{extra}", encoding="utf-8")


def console(ip: str) -> int:
    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip):
        sys.exit("donne l'adresse IPv4 du PC sur le réseau local, par exemple 192.168.1.20")
    sec = prepare()
    cfg = (OUT / "mediamtx.local.yml").read_text(encoding="utf-8")
    cfg, n = re.subn(r"(?m)^srtAddress: 127\.0\.0\.1:8890", "srtAddress: :8890", cfg)
    if n != 1:
        sys.exit("srtAddress introuvable dans la config locale")
    (OUT / "mediamtx.lan.yml").write_text(cfg, encoding="utf-8")
    write_ini(OUT / "config-console.ini", sec, ip,
              "LOG_FILE=/data/ps4-live-share/emitter.log\nSTOP_FILE=/data/ps4-live-share/stop\n")
    print(f"Prêt (rien n'a été lancé) :\n  {OUT / 'mediamtx.lan.yml'}  (SRT sur toutes les interfaces, port 8890)\n"
          f"  {OUT / 'config-console.ini'}  (à déposer en /data/ps4-live-share/config.ini)\n"
          f"Lecteur : voir la ligne « Navigateur » de {OUT / 'commands.txt'}")
    return 0


def run(mtx: Path, duree: float) -> int:
    import test_pbs_e2e as e2e
    from fake_pbs import FakePBS
    src = EMITTER / "build" / "host" / "ref" / "spec.h264"
    if not src.is_file():
        sys.exit("source de référence absente : lance d'abord test_h264_ts.py")
    sec = prepare()
    ini, stop = OUT / "emetteur.ini", OUT / "emetteur.stop"
    log = OUT / "emetteur.log"
    write_ini(ini, sec, "127.0.0.1", f"LOG_FILE={log}\nSTOP_FILE={stop}\n")
    exe = e2e.build()
    procs = []
    mlog = open(OUT / "mediamtx.log", "w", encoding="utf-8")
    procs.append(subprocess.Popen([str(mtx), str(OUT / "mediamtx.local.yml")], stdout=mlog, stderr=subprocess.STDOUT))
    procs.append(subprocess.Popen([sys.executable, "-m", "http.server", "8080", "--bind", "127.0.0.1",
                                   "--directory", str(OUT / "www")], stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL))
    time.sleep(1.5)
    pbs = FakePBS(src, 7520)
    pbs.start()
    elog = open(OUT / "emetteur.out", "w", encoding="utf-8")
    em = subprocess.Popen([str(exe), str(ini)], stdout=elog, stderr=subprocess.STDOUT)
    print("Banc lancé : faux PBS :7520 -> émetteur -> MediaMTX 127.0.0.1:8890 -> site http://localhost:8080")
    print(f"Lecteur : ligne « Navigateur » de {OUT / 'commands.txt'} (contient le jeton de test)")
    print(f"Journaux : {OUT / 'emetteur.out'}, {OUT / 'mediamtx.log'}")
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < duree and em.poll() is None:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.write_text("stop")
        try:
            code = em.wait(timeout=10)
        except subprocess.TimeoutExpired:
            em.kill()
            code = None
        pbs.stop()
        for p in procs:
            p.kill()
            p.wait()
        elog.close()
        mlog.close()
        ini.unlink(missing_ok=True)
    print(f"Arrêt : émetteur code {code}")
    return 0 if code == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mediamtx", nargs="?")
    ap.add_argument("--duree", type=float, default=120)
    ap.add_argument("--console", metavar="IP_DU_PC")
    a = ap.parse_args()
    if a.console:
        return console(a.console)
    if not a.mediamtx or not Path(a.mediamtx).is_file():
        sys.exit("donne le chemin de mediamtx.exe")
    return run(Path(a.mediamtx), a.duree)


if __name__ == "__main__":
    sys.exit(main())
