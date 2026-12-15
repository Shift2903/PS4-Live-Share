#!/usr/bin/env python3
"""Mesures de mémoire et de processeur de l'émetteur, SUR LE PC (Windows, x86-64).

Ce ne sont PAS des mesures PS4 : processeur, système, allocateur et pile réseau diffèrent.
Elles servent à repérer une fuite (mémoire qui grossit avec le temps), un coût processeur
anormal, ou une fuite de descripteurs, avant tout essai sur la console.

Chaîne mesurée : faux PBS (60 i/s, débit réel) -> ps4-live-share.exe -> MediaMTX 1.9.3.
Échantillon toutes les secondes : mémoire de travail, mémoire privée, temps processeur,
nombre de handles. Une coupure du serveur (8 s) est faite à mi-parcours pour mesurer aussi
la mémoire après reconnexion.

Usage : python mesure_pc.py chemin\\mediamtx.exe [--duree 300]
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as w
import json
import platform
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_srt_mediamtx as t  # noqa: E402
import test_pbs_e2e as e2e  # noqa: E402
from fake_pbs import FakePBS  # noqa: E402

t.WORK = e2e.BUILD / "mtx_mesure"
# TCP sous 49152 : au-dessus, Windows réserve des plages pour WSL/Hyper-V (WinError 10013).
t.SRT_PORT, t.RTSP_PORT = 50890, 37554
PBS_PORT = 37520


class PMC(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t), ("PrivateUsage", ctypes.c_size_t)]


k32 = ctypes.WinDLL("kernel32", use_last_error=True)


def sample(h) -> dict:
    pmc = PMC()
    pmc.cb = ctypes.sizeof(pmc)
    k32.K32GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
    c, e, kt, ut = w.FILETIME(), w.FILETIME(), w.FILETIME(), w.FILETIME()
    k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut))
    ft = lambda f: ((f.dwHighDateTime << 32) | f.dwLowDateTime) / 1e7  # noqa: E731
    hc = w.DWORD()
    k32.GetProcessHandleCount(h, ctypes.byref(hc))
    return dict(t=time.monotonic(), ws=pmc.WorkingSetSize, peak_ws=pmc.PeakWorkingSetSize,
                private=pmc.PrivateUsage, cpu=ft(kt) + ft(ut), handles=hc.value)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mediamtx")
    ap.add_argument("--duree", type=float, default=300)
    a = ap.parse_args()
    src = e2e.BUILD / "ref" / "spec.h264"
    t.WORK.mkdir(parents=True, exist_ok=True)
    exe = e2e.build()
    sec = {k: t.rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 24),
                                     ("SRT_PASSPHRASE", 32), ("SRT_READ_PASSPHRASE", 32))}
    server = t.Server(Path(a.mediamtx), t.write_mtx_config(sec))
    pbs = FakePBS(src, PBS_PORT)
    samples = []
    try:
        server.start()
        pbs.start()
        stop = t.WORK / "mesure.stop"
        ini = t.WORK / "mesure.ini"
        ini.write_text(f"SERVER_HOST=127.0.0.1\nSERVER_PORT={t.SRT_PORT}\nPUBLISH_PASS={sec['PUBLISH_PASS']}\n"
                       f"SRT_PASSPHRASE={sec['SRT_PASSPHRASE']}\nPBS_HOST=127.0.0.1\nPBS_PORT={PBS_PORT}\n"
                       f"LOG_FILE={t.WORK / 'mesure.log'}\nSTOP_FILE={stop}\n", encoding="utf-8")
        prog = e2e.Prog(exe, ini, "mesure")
        h = k32.OpenProcess(0x1000 | 0x0010, False, prog.p.pid)
        t0 = time.monotonic()
        cut_at = a.duree / 2
        cut_done = False
        while time.monotonic() - t0 < a.duree:
            samples.append(sample(h))
            if not cut_done and time.monotonic() - t0 >= cut_at:
                server.stop()
                time.sleep(8)
                server.start()
                cut_done = True
            time.sleep(1)
        samples.append(sample(h))
        code = prog.stop(stop)
        k32.CloseHandle(h)
        out = prog.text()
    finally:
        pbs.stop()
        server.stop()
        for f in list(t.WORK.glob("*.ini")) + [t.WORK / "mediamtx.yml"]:
            f.unlink(missing_ok=True)

    def at(sec_: float) -> dict:
        return min(samples, key=lambda s: abs(s["t"] - t0 - sec_))
    first, last = at(30), samples[-1]
    span = last["t"] - first["t"]
    mib = 1 / 1048576
    res = {
        "machine": f"{platform.processor()} / {platform.platform()}",
        "duree_s": round(last["t"] - t0),
        "memoire_travail_pic_mio": round(max(s["peak_ws"] for s in samples) * mib, 2),
        "memoire_privee_30s_mio": round(first["private"] * mib, 2),
        "memoire_privee_fin_mio": round(last["private"] * mib, 2),
        "memoire_privee_max_mio": round(max(s["private"] for s in samples) * mib, 2),
        "croissance_privee_ko_par_min": round((last["private"] - first["private"]) / 1024 / (span / 60), 1),
        "processeur_pct_d_un_coeur": round(100 * (last["cpu"] - first["cpu"]) / span, 2),
        "handles_30s": first["handles"], "handles_fin": last["handles"],
        "handles_max": max(s["handles"] for s in samples),
        "connexions": out.count("srt: connecté"),
        "code_arret": code,
    }
    stats = [ln for ln in out.splitlines() if "fin :" in ln]
    res["bilan_emetteur"] = stats[-1].split("fin : ", 1)[-1] if stats else ""
    print("MESURES SUR PC WINDOWS — PAS DES MESURES PS4")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    (e2e.BUILD / "mesure_pc.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = res["croissance_privee_ko_par_min"] < 64 and res["handles_fin"] <= res["handles_30s"] + 4 and code == 0
    print("Résultat :", "pas de fuite détectée" if ok else "À EXAMINER")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
