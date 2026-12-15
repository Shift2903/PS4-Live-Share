#!/usr/bin/env python3
"""Test du programme complet de l'émetteur (src/main.c) sur le PC :
faux PBS (fake_pbs.py) -> ps4-live-share.exe -> MediaMTX 1.9.3 (config du serveur).

Scénarios :
  1. nominal : flux relu en RTSP identique à la source, images clés demandées ~1/s,
     une seule publication ;
  2. PBS sur un autre port (7520 pris par autre chose, 7521 fermé) : trouvé par balayage ;
  3. PBS coupe le flux (redémarrage d'encodeur) : relecture, SRT reste connecté, flux sans erreur ;
  4. PBS répond 503 (places prises) : nouveaux essais puis lecture ;
  5. PBS absent au départ puis lancé ; 6. PBS figé 7 s : détecté, nouvelle connexion ;
  7. serveur SRT redémarré : reconnexion SRT, image clé demandée aussitôt ;
  8. arrêt propre par fichier d'arrêt : code 0, session SRT fermée (pas d'attente du délai) ;
  9. réglages invalides : refus clair, code 2 ;
 10. aucun secret dans le journal ni dans les arguments.
Ces essais tournent sur Windows : ils ne disent rien du comportement sur la console.

Usage : python test_pbs_e2e.py [chemin\\mediamtx.exe]
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_srt_mediamtx as t  # noqa: E402
from fake_pbs import FakePBS  # noqa: E402

EMITTER = HERE.parent
BUILD = EMITTER / "build" / "host"
t.WORK = BUILD / "mtx_pbs"
t.SRT_PORT, t.RTSP_PORT = 48890, 48554
PBS_BASE = 47520
check = t.check


def build(defines: tuple[str, ...] = (), name: str = "ps4-live-share.exe") -> Path:
    if os.environ.get("PLS_EXE") and not defines:   # programme déjà construit (ex. UBSan)
        return Path(os.environ["PLS_EXE"])
    exe = BUILD / name
    env = dict(os.environ, PATH=str(t.GCC.parent) + os.pathsep + os.environ.get("PATH", ""))
    src = sorted((EMITTER / "src").glob("*.c"))
    r = subprocess.run([str(t.GCC), "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                        *defines, *map(str, src), "-lws2_32", "-lbcrypt", "-lwinmm", "-o", str(exe)],
                       capture_output=True, text=True, env=env)
    if r.returncode:
        sys.exit("échec de compilation :\n" + r.stderr)
    return exe


class Prog:
    def __init__(self, exe: Path, ini: Path, name: str):
        self.log = t.WORK / f"{name}.out"
        self.f = open(self.log, "w", encoding="utf-8")
        self.p = subprocess.Popen([str(exe), str(ini)], stdout=self.f, stderr=subprocess.STDOUT, cwd=str(t.WORK))

    def text(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")

    def stop(self, stop_file: Path, timeout: float = 10) -> int | None:
        stop_file.write_text("stop")
        try:
            return self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
            return None
        finally:
            self.f.close()


def write_ini(name: str, sec: dict, pbs_port: int, extra: str = "") -> tuple[Path, Path]:
    stop = t.WORK / f"{name}.stop"
    p = t.WORK / f"{name}.ini"
    p.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={t.SRT_PORT}\nPUBLISH_PASS={sec['PUBLISH_PASS']}\n"
                 f"SRT_PASSPHRASE={sec['SRT_PASSPHRASE']}\nPBS_HOST=127.0.0.1\nPBS_PORT={pbs_port}\n"
                 f"KEYFRAME_MS=1000\nLOG_FILE={t.WORK / (name + '.log')}\nSTOP_FILE={stop}\n{extra}",
                 encoding="utf-8")
    return p, stop


def wait_for(pred, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.1)
    return pred()


def dummy_http(port: int) -> socket.socket:
    """Un autre service sur le port de base : répond 404 (ce n'est pas PBS)."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(4)

    def run():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            try:
                c.recv(4096)
                c.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            finally:
                c.close()
    threading.Thread(target=run, daemon=True).start()
    return s


def main() -> int:
    mtx = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MEDIAMTX", ""))
    if not mtx.is_file():
        sys.exit("donne le chemin de mediamtx.exe")
    src = BUILD / "ref" / "spec.h264"
    if not src.is_file():
        sys.exit("source de référence absente : lance d'abord test_h264_ts.py")
    t.WORK.mkdir(parents=True, exist_ok=True)
    exe = build()
    ref_md5 = t.framemd5(src)
    ref_set = set(ref_md5)
    sec = {k: t.rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 24),
                                     ("SRT_PASSPHRASE", 32), ("SRT_READ_PASSPHRASE", 32))}
    server = t.Server(mtx, t.write_mtx_config(sec))
    rtsp = f"rtsp://127.0.0.1:{t.RTSP_PORT}/live"
    logs: list[str] = []
    try:
        server.start()

        print("\n1. Nominal : PBS -> émetteur -> MediaMTX, relu en RTSP")
        pbs = FakePBS(src, PBS_BASE)
        pbs.start()
        ini, stop = write_ini("nominal", sec, PBS_BASE)
        prog = Prog(exe, ini, "nominal")
        ok = wait_for(lambda: "is publishing to path 'live'" in server.text(), 10)
        check(ok, "MediaMTX : publication reçue")
        rec = t.WORK / "rec_nominal.ts"
        rp = t.record(rtsp, rec, 7)
        rp.wait(timeout=30)
        time.sleep(4)
        kf_window = [k for k in pbs.keyframes if k > time.monotonic() - 10]
        code = prog.stop(stop)
        logs.append(prog.text())
        p = t.probe(rec)
        check((p.get("codec_name"), p.get("width"), p.get("height")) == ("h264", 1280, 720), "flux relu : H.264 1280x720")
        check(t.decode_errors(rec) == "", "flux relu décodé sans erreur")
        okm, n = t.matches_reference(t.framemd5(rec), ref_md5)
        check(okm and n >= 300, f"{n} images relues, identiques à la source et dans l'ordre")
        check(9 <= len(kf_window) <= 12, f"images clés demandées à PBS : {len(kf_window)} en 10 s (≈ 1/s)")
        check(server.text().count("is publishing to path 'live'") == 1, "une seule publication")
        check(code == 0, f"arrêt par fichier d'arrêt : code {code}")
        out = prog.text()
        check("fermeture de la session SRT" in out and "fin :" in out, "arrêt propre journalisé (session SRT fermée)")
        check("source : 1280x720" in out, "définition de la source vérifiée au départ (SPS)")
        pbs.stop()
        time.sleep(1.0)
        closed = [ln for ln in server.text().splitlines() if "closed" in ln.lower() and "srt" in ln.lower()]
        check(bool(closed), "MediaMTX a vu la fermeture de la session SRT")

        print("\n2. PBS sur un autre port (balayage des 10 ports)")
        dummy = dummy_http(PBS_BASE + 10)
        pbs = FakePBS(src, PBS_BASE + 12)
        pbs.start()
        ini, stop = write_ini("scan", sec, PBS_BASE + 10)
        prog = Prog(exe, ini, "scan")
        ok = wait_for(lambda: f"127.0.0.1:{PBS_BASE + 12}/video.h264" in prog.text(), 10)
        check(ok, f"flux trouvé sur le port {PBS_BASE + 12} (base {PBS_BASE + 10} = autre service, +1 fermé)")
        check("ce n'est pas PBS" in prog.text(), "réponse 404 du port de base reconnue comme « pas PBS »")
        prog.stop(stop)
        logs.append(prog.text())
        pbs.stop()
        dummy.close()

        print("\n3. PBS coupe le flux (encodeur relancé), puis 4. PBS occupé (503)")
        pbs = FakePBS(src, PBS_BASE)
        pbs.start()
        ini, stop = write_ini("cut", sec, PBS_BASE)
        prog = Prog(exe, ini, "cut")
        wait_for(lambda: "srt: connecté" in prog.text() and pbs.streams_opened, 10)
        time.sleep(2)
        rec = t.WORK / "rec_cut.ts"
        rp = t.record(rtsp, rec, 8)
        time.sleep(2)
        pbs.busy(3)
        pbs.cut()
        rp.wait(timeout=30)
        check(pbs.streams_opened == 2, f"flux PBS rouvert après la coupure ({pbs.streams_opened} ouvertures)")
        check(pbs.busy_replies == 3, f"3 réponses 503 reçues puis lecture reprise ({pbs.busy_replies})")
        errs = t.decode_errors(rec)
        got = t.framemd5(rec)
        check(errs == "", "enregistrement à travers la coupure décodé sans erreur" + (f" ({errs[:120]})" if errs else ""))
        # 8 s enregistrées, moins le trou de la coupure : 3 refus 503 (0,25 + 0,5 + 1 s), attente
        # du prochain IDR (≤ 1 s) et attente du premier IDR par le lecteur RTSP (≤ 1 s).
        check(len(got) >= 180 and set(got) <= ref_set,
              f"{len(got)} images relues (≥ 180 attendues), toutes issues de la source : {set(got) <= ref_set}")
        out = prog.text()
        check(out.count("srt: connecté") == 1, "session SRT gardée pendant la coupure PBS (1 connexion)")
        check("503" in out, "occupation de PBS journalisée")
        prog.stop(stop)
        logs.append(prog.text())

        print("\n5. PBS absent au départ, lancé 4 s plus tard ; 6. PBS figé 7 s")
        pbs.stop()
        pbs = FakePBS(src, PBS_BASE)
        ini, stop = write_ini("late", sec, PBS_BASE)
        prog = Prog(exe, ini, "late")
        time.sleep(4)
        check(pbs.streams_opened == 0 and "flux PBS ouvert" not in prog.text(), "pas de flux tant que PBS est absent")
        pbs.start()
        ok = wait_for(lambda: "flux PBS ouvert" in prog.text(), 6)
        check(ok, "PBS trouvé dès son lancement (nouvel essai toutes les 2 s au plus)")
        time.sleep(2)
        pbs.stall(7)
        ok = wait_for(lambda: "ne répond plus" in prog.text(), 9)
        check(ok, "PBS figé détecté (aucun octet pendant 5 s)")
        ok = wait_for(lambda: pbs.streams_opened >= 2, 6)
        check(ok, "nouvelle connexion au flux après le blocage")

        print("\n7. Serveur SRT arrêté 5 s")
        server.stop()
        time.sleep(5)
        server.start()
        ok = wait_for(lambda: prog.text().count("srt: connecté") >= 2, 25)
        check(ok, "reconnexion SRT automatique")
        tcon = time.monotonic()
        ok = wait_for(lambda: any(k >= tcon - 1.0 for k in pbs.keyframes), 3)
        check(ok, "image clé demandée à PBS juste après la reconnexion")
        ok = wait_for(lambda: "is publishing to path 'live'" in server.text(), 10)
        check(ok, "MediaMTX : publication reprise")
        code = prog.stop(stop)
        logs.append(prog.text())
        check(code == 0, f"arrêt propre : code {code}")
        pbs.stop()

        print("\n9b. Réponses invalides sur le port de PBS (robustesse du lecteur)")
        import random
        rng = random.Random(99)
        garbage = [b"", b"HTTP/1.1 200 OK\r\n", b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n<html>",
                   b"X" * 5000, b"HTTP/1.1 200 OK\r\nContent-Type: video/h264\r\n\r\n" + rng.randbytes(300000),
                   b"\r\n\r\n" * 100, b"HTTP/1.0 503\r\n\r\n", rng.randbytes(4096)]
        served = []
        gsrv = socket.socket()
        gsrv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        gsrv.bind(("127.0.0.1", PBS_BASE + 20))
        gsrv.listen(8)

        def serve_garbage():
            while True:
                try:
                    c, _ = gsrv.accept()
                except OSError:
                    return
                try:
                    c.settimeout(2)
                    c.recv(4096)
                    g = garbage[len(served) % len(garbage)]
                    served.append(len(g))
                    c.sendall(g)
                except OSError:
                    pass
                finally:
                    c.close()
        threading.Thread(target=serve_garbage, daemon=True).start()
        ini, stop = write_ini("garbage", sec, PBS_BASE + 20)
        prog = Prog(exe, ini, "garbage")
        time.sleep(25)
        alive = prog.p.poll() is None
        code = prog.stop(stop)
        gsrv.close()
        logs.append(prog.text())
        check(alive and code == 0, f"{len(served)} réponses invalides encaissées sans plantage, arrêt propre (code {code})")

        print("\n9. Réglages invalides")
        bad = t.WORK / "bad.ini"
        bad.write_text(f"SERVER_HOST=127.0.0.1\nPUBLISH_PASS={sec['PUBLISH_PASS']}\n", encoding="utf-8")
        r = subprocess.run([str(exe), str(bad)], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=10)
        check(r.returncode == 2 and "SRT_PASSPHRASE" in r.stdout, f"passphrase absente : refus, code {r.returncode}")
        logs.append(r.stdout + r.stderr)
        r = subprocess.run([str(exe), str(t.WORK / "absent.ini")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10)
        check(r.returncode == 2, "fichier de réglages absent : refus, code 2")
        # Comme sur la console : lancé sans argument, réglages introuvables -> l'erreur doit
        # arriver dans le journal de secours (le chargeur n'affiche pas la sortie standard).
        fb = t.WORK / "secours.log"
        fb.unlink(missing_ok=True)
        cfgp = (t.WORK / "absent-console.ini").as_posix()
        vexe = build((f'-DPLS_DEFAULT_CONFIG="{cfgp}"', f'-DPLS_FALLBACK_LOG="{fb.as_posix()}"'),
                     "ps4-live-share-secours.exe")
        r = subprocess.run([str(vexe)], capture_output=True, timeout=10)
        txt = fb.read_text(encoding="utf-8", errors="replace") if fb.exists() else ""
        check(r.returncode == 2 and "réglages" in txt and "illisible" in txt,
              "sans argument et sans réglages : erreur écrite dans le journal de secours")

        print("\n10. Secrets")
        everything = "\n".join(logs)
        for f in t.WORK.glob("*.log"):
            if f.name != "mediamtx.log":
                everything += f.read_text(encoding="utf-8", errors="replace")
        leaked = [k for k in ("PUBLISH_PASS", "SRT_PASSPHRASE") if sec[k] in everything]
        check(not leaked, "journaux de l'émetteur (console et fichier) : aucun secret, aucun streamid")
        check(sec["SRT_PASSPHRASE"] not in server.text() and sec["PUBLISH_PASS"] not in server.text(),
              "journal de MediaMTX : aucun secret")
        check(all(sec[k] not in " ".join(map(str, [exe, ini])) for k in sec), "aucun secret dans les arguments")
    finally:
        server.stop()
        for f in list(t.WORK.glob("*.ini")) + [t.WORK / "mediamtx.yml"]:
            try:
                f.unlink()
            except FileNotFoundError:
                pass
    print(f"\nRésultat : {'aucun échec' if not t.fails else str(t.fails) + ' échec(s)'}.")
    return 1 if t.fails else 0


if __name__ == "__main__":
    sys.exit(main())
