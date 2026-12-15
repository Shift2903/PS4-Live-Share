#!/usr/bin/env python3
"""Test différentiel de emitter/src/crypto.c contre OpenSSL (paquet Python « cryptography »)
et hashlib/hmac, sur des milliers d'entrées aléatoires (graine fixe, reproductible).

Couvre ce que les vecteurs officiels ne couvrent pas : toutes les valeurs de la S-box,
toutes les tailles de clé, des longueurs quelconques (SHA-1 découpé en morceaux
irréguliers, CTR non multiple de 16), Key Wrap de 16/24/32 octets sous KEK de
16/24/32 octets, PBKDF2 avec des sels et longueurs variés.
Code de sortie = nombre d'échecs."""
import hashlib
import hmac
import os
import random
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.keywrap import aes_key_wrap

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
EMITTER = HERE.parent
BUILD = EMITTER / "build" / "host"
GCC = Path(r"C:\msys64\ucrt64\bin\gcc.exe")
rng = random.Random(20261215)


def rb(n):
    return bytes(rng.getrandbits(8) for _ in range(n))


def ecb(key, block):
    e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return e.update(block) + e.finalize()


def ctr_srt(key, iv, data):
    """Référence : compteur sur les 16 bits de poids faible, comme SRT."""
    out, ctr = bytearray(), bytearray(iv)
    for off in range(0, len(data), 16):
        ks = ecb(key, bytes(ctr))
        out += bytes(a ^ b for a, b in zip(data[off:off + 16], ks))
        v = (int.from_bytes(ctr[14:], "big") + 1) & 0xFFFF
        ctr[14:] = v.to_bytes(2, "big")
    return bytes(out)


def h(b):
    return b.hex() if b else "-"


def main():
    BUILD.mkdir(parents=True, exist_ok=True)
    exe = BUILD / "crypto_cli.exe"
    env = dict(os.environ, PATH=str(GCC.parent) + os.pathsep + os.environ.get("PATH", ""))
    r = subprocess.run([str(GCC), "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", str(HERE / "crypto_cli.c"),
                        str(EMITTER / "src" / "crypto.c"), "-o", str(exe)], env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)

    cases = []  # (famille, commande, attendu)
    for i in range(3000):                       # AES : 3 tailles de clé
        k = rb((16, 24, 32)[i % 3]); p = rb(16)
        cases.append(("AES", f"aes {h(k)} {h(p)}", ecb(k, p).hex()))
    for i in range(256):                        # chaque octet de la S-box au moins une fois en entrée
        k = rb(16); p = bytes([i]) * 16
        cases.append(("AES", f"aes {h(k)} {h(p)}", ecb(k, p).hex()))
    for i in range(600):                        # CTR SRT, longueurs quelconques ≤ 1316
        k = rb((16, 24, 32)[i % 3]); iv = rb(14) + b"\0\0"; d = rb(rng.randint(1, 1316))
        cases.append(("CTR", f"ctr {h(k)} {h(iv)} {h(d)}", ctr_srt(k, iv, d).hex()))
    for i in range(30):                         # CTR avec retenue au-delà de 16 bits (sans propagation)
        k = rb(16); iv = rb(14) + b"\xff\xfe"; d = rb(100)
        cases.append(("CTR", f"ctr {h(k)} {h(iv)} {h(d)}", ctr_srt(k, iv, d).hex()))
    for i in range(900):                        # Key Wrap : 3 KEK x 3 clés
        kek = rb((16, 24, 32)[i % 3]); key = rb((16, 24, 32)[(i // 3) % 3])
        cases.append(("Key Wrap", f"wrap {h(kek)} {h(key)}", aes_key_wrap(kek, key).hex()))
    for i in range(400):                        # SHA-1 de 0 à 4000 octets
        d = rb(rng.choice([0, 1, 55, 56, 63, 64, 65, 119, 120, 128]) if i < 50 else rng.randint(0, 4000))
        cases.append(("SHA-1", f"sha1 {h(d)}", hashlib.sha1(d).hexdigest()))
    for i in range(400):                        # HMAC : clés de 0 à 200 octets
        k = rb(rng.randint(0, 200)); m = rb(rng.randint(0, 600))
        cases.append(("HMAC", f"hmac {h(k)} {h(m)}", hmac.new(k, m, hashlib.sha1).hexdigest()))
    for i in range(120):                        # PBKDF2
        p = rb(rng.randint(10, 79)); s = rb(rng.choice([8, 8, 8, 4, 16, 32])); it = rng.choice([1, 2, 7, 2048])
        ln = rng.choice([16, 24, 32, 20, 40, 1])
        cases.append(("PBKDF2", f"pbkdf2 {h(p)} {h(s)} {it} {ln}", hashlib.pbkdf2_hmac("sha1", p, s, it, ln).hex()))
    # PBKDF2 avec un sel trop long : doit refuser, pas écrire n'importe quoi
    cases.append(("PBKDF2", f"pbkdf2 {h(b'passphrase-test')} {h(rb(65))} 1 16", "ERR"))

    proc = subprocess.run([str(exe)], input="\n".join(c[1] for c in cases) + "\n", capture_output=True, text=True)
    got = proc.stdout.splitlines()
    fails = 0
    stats = {}
    for (fam, _, want), g in zip(cases, got + [""] * (len(cases) - len(got))):
        ok = g == want
        s = stats.setdefault(fam, [0, 0])
        s[0] += ok
        s[1] += 1
        fails += not ok
    for fam, (ok, n) in stats.items():
        print(f"  [{'OK    ' if ok == n else 'ECHEC '}] {fam} : {ok}/{n} identiques à OpenSSL/hashlib")
    print("\nRésultat : aucun échec." if not fails else f"\nRésultat : {fails} échec(s).")
    return fails


if __name__ == "__main__":
    sys.exit(main())
