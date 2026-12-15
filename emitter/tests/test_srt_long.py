#!/usr/bin/env python3
"""Test long (≈ 74 min) : une seule session SRT qui dépasse 71 min 35 s, moment où
l'horodatage SRT 32 bits (microsecondes) repart de zéro.

Le récepteur (MediaMTX/gosrt) détecte ce passage et décale sa base de temps ; ce test
vérifie que le flux continue sans coupure ni image perdue de part et d'autre.
On relit 90 s de flux en RTSP autour du passage (de 70 min 50 s à 72 min 20 s).
Ports distincts des autres tests : peut tourner en parallèle.
Usage : python test_srt_long.py chemin\\mediamtx.exe"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_srt_mediamtx as T  # noqa: E402

T.SRT_PORT, T.RTSP_PORT = 28890, 28554
T.WORK = T.BUILD / "mtx_long"
WRAP_S = 2**32 / 1e6          # 4294,97 s
DURATION = 74 * 60
REC_START, REC_LEN = WRAP_S - 45, 90


def main() -> int:
    mtx = Path(sys.argv[1])
    import shutil
    exe = T.BUILD / "send_file_long.exe"       # copie : les autres tests peuvent recompiler
    shutil.copy(T.build(), exe)
    sec = {k: T.rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 20), ("SRT_PASSPHRASE", 32),
                                     ("SRT_READ_PASSPHRASE", 32))}
    server = T.Server(mtx, T.write_mtx_config(sec))
    good = T.write_ini("good.ini", T.SRT_PORT, sec["PUBLISH_PASS"], sec["SRT_PASSPHRASE"])
    ref = T.BUILD / "ref" / "spec.h264"
    server.start()
    rec = T.WORK / "wrap.ts"
    try:
        t0 = time.time()

        def recorder():
            time.sleep(REC_START)
            T.record(f"rtsp://127.0.0.1:{T.RTSP_PORT}/live", rec, REC_LEN).wait()
        th = threading.Thread(target=recorder, daemon=True)
        th.start()
        stats, log = T.send(exe, good, ref, DURATION)
        th.join(timeout=60)
        print(f"Session de {time.time() - t0:.0f} s")
        wrapped = "TSBPD wrapping" in server.text()  # absent en niveau info : indicatif seulement
        T.check(stats.get("connects") == 1 and stats.get("disconnects") == 0,
                f"une seule connexion sur {DURATION // 60} min, aucune coupure ({stats.get('srt_sent')} paquets)")
        T.check(server.text().count("is publishing to path 'live'") == 1, "MediaMTX : une seule publication, jamais interrompue")
        T.check(rec.exists() and T.decode_errors(rec) == "", "90 s relues autour du débordement, sans erreur de décodage")
        ok, n = T.matches_reference(T.framemd5(rec), T.framemd5(ref))
        T.check(ok and n >= 90 * 60 * 0.97, f"{n} images relues (≈ 5400 attendues), identiques à la source et dans l'ordre")
        _ = wrapped
    finally:
        server.stop()
        for f in T.WORK.glob("*.ini"):
            f.unlink()
        (T.WORK / "mediamtx.yml").unlink(missing_ok=True)
    print("\nRésultat : aucun échec." if T.fails == 0 else f"\nRésultat : {T.fails} échec(s).")
    return T.fails


if __name__ == "__main__":
    sys.exit(main())
