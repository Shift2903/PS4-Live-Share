#!/usr/bin/env python3
"""Test de bout en bout de l'émetteur contre un vrai MediaMTX, sur le PC.

La config MediaMTX est celle du serveur (cloud/mediamtx.template.yml), avec des secrets
aléatoires tirés à chaque lancement et quelques adaptations au PC : adresses locales,
ports décalés, WebRTC coupé, RTSP local ouvert pour relire le flux publié.

Scénarios :
  1. publication chiffrée (AES-128) pendant 12 s, relue en RTSP : images identiques à la
     source (framemd5), 1280x720, ~60 i/s, aucune erreur de décodage ;
  2. mauvaise passphrase : refusée, rien publié ;
  3. mauvais mot de passe de publication : refusé ;
  4. AES-256 accepté ;
  5. 3 % de pertes sur le réseau (proxy UDP) : retransmissions sur NAK, flux relu intact ;
  6. serveur arrêté 7 s en plein direct : reconnexion automatique (1, 2, 4 s), reprise
     sur un IDR, nouveau flux relu sans erreur ;
  7. débordement du numéro de paquet (31 bits). L'horodatage (32 bits, 71,6 min) est
     vérifié à part par test_srt_long.py.
Les secrets de test ne sont jamais affichés ni passés en argument ; ils vivent dans
emitter/build/ (ignoré par Git) le temps du test, puis sont effacés.
Ces essais tournent sur Windows : ils ne disent rien du comportement sur la console.

Usage : python test_srt_mediamtx.py [chemin\\mediamtx.exe]   (ou variable MEDIAMTX)
"""
from __future__ import annotations

import json
import os
import random
import re
import secrets
import socket
import string
import subprocess
import sys
import threading
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
EMITTER = HERE.parent
REPO = EMITTER.parent
BUILD = EMITTER / "build" / "host"
WORK = BUILD / "mtx"
GCC = Path(r"C:\msys64\ucrt64\bin\gcc.exe")
SRT_PORT, RTSP_PORT, PROXY_PORT = 18890, 18554, 18891

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  [OK]     " if cond else "  [ECHEC]  ") + msg, flush=True)
    if not cond:
        fails += 1


def rnd(n: int) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def build() -> Path:
    exe = BUILD / "send_file.exe"
    src = [HERE / "send_file.c"] + [EMITTER / "src" / f"{m}.c" for m in
                                     ("emitter", "srt", "crypto", "plat", "config", "h264", "tsmux")]
    # SRT_TEST_HOOKS : variables d'environnement de test (débordements) ; absent du programme console
    env = dict(os.environ, PATH=str(GCC.parent) + os.pathsep + os.environ.get("PATH", ""))
    r = subprocess.run([str(GCC), "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                        "-DSRT_TEST_HOOKS", *map(str, src), "-lws2_32", "-lbcrypt", "-lwinmm", "-o", str(exe)],
                       capture_output=True, text=True, env=env)
    if r.returncode:
        sys.exit("échec de compilation :\n" + r.stderr)
    return exe


def write_mtx_config(sec: dict) -> Path:
    t = (REPO / "cloud" / "mediamtx.template.yml").read_text(encoding="utf-8")
    for k in ("PUBLISH_PASS", "VIEWER_TOKEN", "SRT_PASSPHRASE", "SRT_READ_PASSPHRASE"):
        t = t.replace(f"__{k}__", sec[k])
    t = t.replace("__PUBLIC_IP__", "127.0.0.1")
    subst = {
        "srtAddress": f"127.0.0.1:{SRT_PORT}",
        "webrtc": "no",
        "rtsp": "yes",
    }
    for key, val in subst.items():
        t, n = re.subn(rf"^{key}:.*$", f"{key}: {val}", t, flags=re.M)
        assert n == 1, key
    t += f"\nrtspAddress: 127.0.0.1:{RTSP_PORT}\nprotocols: [tcp]\n"
    # Test seulement : lecture RTSP sans mot de passe depuis 127.0.0.1, pour ne pas mettre
    # de jeton dans les arguments de ffmpeg (visibles dans la liste des processus).
    t = t.replace("authInternalUsers:\n", "authInternalUsers:\n  - user: any\n    pass:\n"
                  "    ips: ['127.0.0.1']\n    permissions:\n      - action: read\n        path: live\n", 1)
    WORK.mkdir(parents=True, exist_ok=True)
    p = WORK / "mediamtx.yml"
    p.write_text(t, encoding="utf-8")
    return p


def write_ini(name: str, port: int, publish: str, phrase: str, key_len: int = 16) -> Path:
    p = WORK / name
    p.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={port}\nPUBLISH_PASS={publish}\n"
                 f"SRT_PASSPHRASE={phrase}\nSRT_KEY_LEN={key_len}\nSRT_LATENCY_MS=200\n", encoding="utf-8")
    return p


class Server:
    def __init__(self, exe: Path, cfg: Path):
        self.exe, self.cfg, self.proc, self.log = exe, cfg, None, WORK / "mediamtx.log"
        self.log.write_text("")

    def start(self) -> None:
        f = open(self.log, "a", encoding="utf-8")
        self.proc = subprocess.Popen([str(self.exe), str(self.cfg)], stdout=f, stderr=subprocess.STDOUT,
                                     cwd=str(WORK))
        for _ in range(50):
            if "listener opened" in self.text() and f"{SRT_PORT}" in self.text():
                return
            time.sleep(0.1)
        sys.exit("MediaMTX ne démarre pas :\n" + self.text()[-800:])

    def stop(self) -> None:
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc = None

    def text(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")


def send(exe: Path, ini: Path, src: Path, seconds: float, env: dict | None = None) -> tuple[dict, str]:
    r = subprocess.run([str(exe), str(ini), str(src), str(seconds)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=seconds + 30,
                       env=dict(os.environ, **(env or {})))
    try:
        stats = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        stats = {}
    return stats, r.stderr


def record(url: str, out: Path, seconds: float) -> subprocess.Popen:
    return subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-rtsp_transport", "tcp",
                             "-i", url, "-t", str(seconds), "-c", "copy", "-f", "mpegts", str(out)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)


def framemd5(path: Path) -> list[str]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [ln.split(",")[-1].strip() for ln in r.stdout.splitlines() if ln and not ln.startswith("#")]


def decode_errors(path: Path) -> str:
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
                          capture_output=True, text=True).stderr.strip()


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,width,height,has_b_frames", "-of", "json", str(path)],
                       capture_output=True, text=True)
    return (json.loads(r.stdout or "{}").get("streams") or [{}])[0]


def matches_reference(got: list[str], ref: list[str]) -> tuple[bool, int]:
    """Les images relues forment-elles une suite contiguë de la source (rejouée en boucle) ?"""
    if not got:
        return False, 0
    try:
        start = ref.index(got[0])
    except ValueError:
        return False, 0
    ok = all(got[i] == ref[(start + i) % len(ref)] for i in range(len(got)))
    return ok, len(got)


class LossyProxy(threading.Thread):
    """Relais UDP qui jette une part des paquets de données (premières émissions seulement)."""

    def __init__(self, listen: int, target: int, loss: float):
        super().__init__(daemon=True)
        self.a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.a.bind(("127.0.0.1", listen))
        self.b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.b.connect(("127.0.0.1", target))
        self.loss, self.peer, self.dropped, self.running = loss, None, 0, True
        self.rng = random.Random(1234)

    def run(self) -> None:
        import select
        while self.running:
            r, _, _ = select.select([self.a, self.b], [], [], 0.2)
            for s in r:
                try:
                    d, addr = s.recvfrom(2048)
                except OSError:
                    continue
                if s is self.a:
                    self.peer = addr
                    is_data = not d[0] & 0x80
                    first_tx = len(d) > 4 and not d[4] & 0x04
                    if is_data and first_tx and self.rng.random() < self.loss:
                        self.dropped += 1
                        continue
                    self.b.send(d)
                elif self.peer:
                    self.a.sendto(d, self.peer)

    def stop(self) -> None:
        self.running = False


def main() -> int:
    mtx = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MEDIAMTX", ""))
    if not mtx.is_file():
        sys.exit("Indique le chemin de mediamtx.exe (argument ou variable MEDIAMTX).")
    ref = BUILD / "ref" / "spec.h264"
    if not ref.exists():
        sys.exit("Lance d'abord test_h264_ts.py (il crée le flux de référence).")
    exe = build()
    sec = {k: rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 20), ("SRT_PASSPHRASE", 32),
                                   ("SRT_READ_PASSPHRASE", 32))}
    server = Server(mtx, write_mtx_config(sec))
    rtsp = f"rtsp://127.0.0.1:{RTSP_PORT}/live"
    ref_md5 = framemd5(ref)
    good = write_ini("good.ini", SRT_PORT, sec["PUBLISH_PASS"], sec["SRT_PASSPHRASE"])
    server.start()
    try:
        print("1. Publication chiffrée AES-128, relue en RTSP")
        rec = WORK / "rec1.ts"
        rp = None

        def start_rec():
            nonlocal rp
            time.sleep(3)
            rp = record(rtsp, rec, 7)
        th = threading.Thread(target=start_rec)
        th.start()
        stats, log = send(exe, good, ref, 12)
        th.join()
        rp.wait(timeout=20)
        check(stats.get("connects") == 1 and stats.get("disconnects") == 0, "connecté du premier coup, aucune coupure")
        check(stats.get("frames_dropped") == 0 and stats.get("frames_sent", 0) >= 700, f"{stats.get('frames_sent')} images envoyées, 0 perdue")
        check(stats.get("b_frames") == 0, "aucune image B dans la source")
        check("is publishing to path 'live', 1 track (H264)" in server.text(), "MediaMTX : « publishing to path 'live', 1 track (H264) »")
        p = probe(rec)
        check((p.get("codec_name"), p.get("width"), p.get("height")) == ("h264", 1280, 720), "flux relu : H.264 1280x720")
        check(decode_errors(rec) == "", "flux relu décodé sans erreur")
        ok, n = matches_reference(framemd5(rec), ref_md5)
        # 7 s d'enregistrement, moins l'attente du prochain IDR (jusqu'à 1 s) et le démarrage
        # de la lecture RTSP : au moins 5 s d'images, soit 300.
        check(ok and n >= 300, f"{n} images relues, identiques à la source et dans l'ordre (≈ 60 i/s, ≥ 300 attendues)")

        print("\n2. Mauvaise passphrase")
        before = server.text().count("is publishing")
        bad = write_ini("bad_phrase.ini", SRT_PORT, sec["PUBLISH_PASS"], rnd(32))
        stats, log = send(exe, bad, ref, 4)
        check(stats.get("connects") == 0 and server.text().count("is publishing") == before, "refusée : aucune publication")
        check("échec" in log and stats.get("last_error") in (-2, -3), f"l'émetteur le signale ({log.strip().splitlines()[1] if len(log.splitlines()) > 1 else log.strip()})")

        print("\n3. Mauvais mot de passe de publication")
        bad = write_ini("bad_pass.ini", SRT_PORT, rnd(24), sec["SRT_PASSPHRASE"])
        stats, log = send(exe, bad, ref, 4)
        check(stats.get("connects") == 0 and server.text().count("is publishing") == before, "refusé : aucune publication")

        print("\n4. Clé AES-256")
        k32 = write_ini("aes256.ini", SRT_PORT, sec["PUBLISH_PASS"], sec["SRT_PASSPHRASE"], 32)
        stats, log = send(exe, k32, ref, 4)
        check(stats.get("connects") == 1 and stats.get("frames_dropped") == 0, "AES-256 accepté, aucune image perdue")

        print("\n5. 3 % de paquets perdus sur le réseau")
        time.sleep(3)
        proxy = LossyProxy(PROXY_PORT, SRT_PORT, 0.03)
        proxy.start()
        lossy = write_ini("lossy.ini", PROXY_PORT, sec["PUBLISH_PASS"], sec["SRT_PASSPHRASE"])
        rec = WORK / "rec5.ts"
        th = threading.Thread(target=start_rec)
        th.start()
        stats, log = send(exe, lossy, ref, 12)
        th.join()
        rp.wait(timeout=20)
        proxy.stop()
        check(proxy.dropped > 50 and stats.get("naks", 0) > 0 and stats.get("retransmitted", 0) >= proxy.dropped * 0.9,
              f"{proxy.dropped} paquets jetés, {stats.get('naks')} NAK reçus, {stats.get('retransmitted')} retransmis")
        check(decode_errors(rec) == "", "flux relu décodé sans erreur malgré les pertes")
        ok, n = matches_reference(framemd5(rec), ref_md5)
        check(ok and n >= 380, f"{n} images relues, identiques à la source")

        print("\n6. Serveur arrêté 7 s en plein direct")
        time.sleep(3)
        out: dict = {}

        def run_sender():
            out["stats"], out["log"] = send(exe, good, ref, 30)
        th = threading.Thread(target=run_sender)
        th.start()
        time.sleep(6)
        server.stop()
        t_cut = time.time()
        time.sleep(7)
        server.start()
        time.sleep(9)
        rec = WORK / "rec6.ts"
        rp = record(rtsp, rec, 5)
        th.join()
        rp.wait(timeout=20)
        stats, log = out["stats"], out["log"]
        delays = [int(x) for x in re.findall(r"nouvel essai dans (\d+) s", log)]
        check(stats.get("connects") == 2 and stats.get("disconnects") == 1, f"une coupure détectée, reconnecté ({stats.get('connects')} connexions)")
        check(delays[:3] == [1, 2, 4], f"délais entre essais : {delays} (spec : 1, 2, 4, 8, 10)")
        check(server.text().count("is publishing to path 'live'") >= 1, "MediaMTX relancé reçoit de nouveau le flux")
        check(stats.get("keyframe_requests") == 2, "un IDR demandé à chaque connexion")
        check(decode_errors(rec) == "" and len(framemd5(rec)) >= 250, "flux après reconnexion relu sans erreur")

        print("\n7. Débordement du numéro de paquet (2^31 - 1 puis 0)")
        time.sleep(3)
        rec = WORK / "rec7.ts"
        th = threading.Thread(target=start_rec)
        th.start()
        stats, log = send(exe, good, ref, 12, {"SRT_TEST_FIRST_SEQ": str(2**31 - 2000)})
        th.join()
        rp.wait(timeout=20)
        check(stats.get("connects") == 1 and stats.get("disconnects") == 0 and stats.get("srt_sent", 0) > 4000,
              f"numéro de paquet passé par 2^31 vers t+2,5 s : {stats.get('srt_sent')} paquets, aucune coupure")
        check(decode_errors(rec) == "", "flux relu sans erreur de part et d'autre du débordement")
        ok, n = matches_reference(framemd5(rec), ref_md5)
        check(ok and n >= 380, f"{n} images relues, identiques à la source")
    finally:
        server.stop()
        # Les secrets de test ne survivent pas au test.
        for f in WORK.glob("*.ini"):
            f.unlink()
        (WORK / "mediamtx.yml").unlink(missing_ok=True)

    print("\nRésultat : aucun échec." if fails == 0 else f"\nRésultat : {fails} échec(s).")
    return fails


if __name__ == "__main__":
    sys.exit(main())
