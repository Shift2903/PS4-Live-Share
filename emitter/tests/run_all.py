#!/usr/bin/env python3
"""Lance tous les tests de l'émetteur sur le PC, dans l'ordre :
  1. crypto : vecteurs officiels (AES, CTR, Key Wrap, SHA-1, HMAC, PBKDF2) ;
  2. crypto différentielle : 5 700 cas aléatoires comparés à OpenSSL/hashlib ;
  3. H.264 + MPEG-TS : flux ffmpeg de référence (crée aussi le flux utilisé ensuite) ;
  4. compilation pour la PS4 (cible x86_64-scie-ps4, en-têtes du SDK) si PS4_SDK_SRC est donné ;
  5. SRT de bout en bout contre MediaMTX, comparaison avec ffmpeg/libsrt, puis programme
     complet (faux PBS -> émetteur -> MediaMTX)
     (si le chemin de mediamtx.exe est donné). Le test long (74 min) se lance à part :
     test_srt_long.py.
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
    results.append(run("Crypto différentielle (OpenSSL)", [sys.executable, str(HERE / "test_crypto_diff.py")]))
    results.append(run("H.264 et MPEG-TS", [sys.executable, str(HERE / "test_h264_ts.py")]))
    sdk = os.environ.get("PS4_SDK_SRC", "")
    clang = GCC.parent / "clang.exe"
    if sdk and clang.exists():
        res = subprocess.run([str(clang), "-print-resource-dir"], capture_output=True, text=True).stdout.strip()
        inc = Path(sdk) / "include"
        results.append(run("Compilation pour la PS4 (syntaxe, en-têtes du SDK)",
                           [str(clang), "-target", "x86_64-scie-ps4", "-std=c11", "-fsyntax-only", "-nostdinc",
                            "-fno-stack-protector", "-femulated-tls", "-isystem", str(inc / "freebsd-9.3"),
                            "-isystem", str(inc), "-isystem", str(Path(res) / "include"), "-Wall", "-Wextra",
                            "-Wpedantic", "-Wshadow", "-Werror", *map(str, sorted((EMITTER / "src").glob("*.c")))]))
    else:
        print("\n(compilation PS4 non lancée : PS4_SDK_SRC = dossier des sources du SDK ps4-payload-dev, et clang MSYS2)")
    mtx = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MEDIAMTX", "")
    if mtx:
        results.append(run("SRT contre MediaMTX", [sys.executable, str(HERE / "test_srt_mediamtx.py"), mtx]))
        results.append(run("Interopérabilité avec ffmpeg/libsrt", [sys.executable, str(HERE / "test_srt_interop.py"), mtx]))
        results.append(run("Programme complet avec faux PBS", [sys.executable, str(HERE / "test_pbs_e2e.py"), mtx]))
        results.append(run("Coupures et réseau dégradé", [sys.executable, str(HERE / "test_reseau.py"), mtx]))
    else:
        print("\n(SRT contre MediaMTX non lancé : donne le chemin de mediamtx.exe)")
    failed = results.count(False)
    print(f"\n===== {len(results) - failed}/{len(results)} suites réussies =====")
    return failed


if __name__ == "__main__":
    sys.exit(main())
