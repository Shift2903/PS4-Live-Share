#!/usr/bin/env python3
"""Lance tous les tests de l'émetteur sur le PC, dans l'ordre :
  1. crypto : vecteurs officiels (AES, CTR, Key Wrap, SHA-1, HMAC, PBKDF2) ;
  2. H.264 + MPEG-TS : flux ffmpeg de référence (crée aussi le flux utilisé ensuite) ;
  3. SRT de bout en bout contre MediaMTX (si son chemin est donné).
Usage : python run_all.py [chemin\\mediamtx.exe]   (ou variable MEDIAMTX)
Code de sortie = nombre de suites en échec."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMITTER = HERE.parent
BUILD = EMITTER / "build" / "host"
GCC = Path(r"C:\msys64\ucrt64\bin\gcc.exe")


def run(title, cmd, env=None):
    print(f"\n===== {title} =====", flush=True)
    return subprocess.run(cmd, env=env).returncode == 0


def main():
    BUILD.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=str(GCC.parent) + os.pathsep + os.environ.get("PATH", ""))
    exe = BUILD / "test_crypto.exe"
    built = subprocess.run([str(GCC), "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                            str(HERE / "test_crypto.c"), str(EMITTER / "src" / "crypto.c"), "-o", str(exe)],
                           env=env).returncode == 0
    results = [built and run("Crypto", [str(exe)], env)]
    results.append(run("H.264 et MPEG-TS", [sys.executable, str(HERE / "test_h264_ts.py")]))
    mtx = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MEDIAMTX", "")
    if mtx:
        results.append(run("SRT contre MediaMTX", [sys.executable, str(HERE / "test_srt_mediamtx.py"), mtx]))
    else:
        print("\n(SRT contre MediaMTX non lancé : donne le chemin de mediamtx.exe)")
    failed = results.count(False)
    print(f"\n===== {len(results) - failed}/{len(results)} suites réussies =====")
    return failed


if __name__ == "__main__":
    sys.exit(main())
