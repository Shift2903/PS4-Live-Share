#!/usr/bin/env python3
"""PS4 Live Share — contrôle statique du dépôt (aucun réseau, aucune dépendance).

Vérifie que les fichiers restent cohérents entre eux et qu'aucun secret n'est versionné :
  - marqueurs du modèle MediaMTX <-> init-secrets.sh <-> banc de test local ;
  - origine CORS, adresse WHEP, CSP : mêmes domaines partout ;
  - ports : docker-compose <-> pare-feu iptables <-> docs/SERVEUR-LOUE.md ;
  - services inutiles de MediaMTX coupés, lecture SRT fermée ;
  - en-têtes de sécurité du site (_headers pour Cloudflare Pages) ;
  - fins de ligne Unix pour ce qui part sur la VM ;
  - aucun fichier de secrets suivi par Git, aucune chaîne qui ressemble à un secret.

Usage (depuis la racine du dépôt ou ailleurs) :
    python tests/static/check_config.py
Code de sortie : nombre d'échecs (0 = tout va bien).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
SITE_ORIGIN = "https://live.ondewave.fr"
STREAM_HOST = "stream.ondewave.fr"

fails = 0


def ok(msg: str) -> None:
    print(f"  [OK]     {msg}")


def fail(msg: str) -> None:
    global fails
    fails += 1
    print(f"  [ECHEC]  {msg}")


def check(cond: bool, good: str, bad: str) -> None:
    ok(good) if cond else fail(bad)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8-sig")


def section(title: str) -> None:
    print(f"\n{title}")


# ---------------------------------------------------------------------------
section("1. Marqueurs de secrets")
template = read("cloud/mediamtx.template.yml")
markers = set(re.findall(r"__[A-Z_]+__", template))
check(len(markers) == 5, f"{len(markers)} marqueurs dans le modèle : {', '.join(sorted(markers))}",
      f"nombre de marqueurs inattendu : {sorted(markers)}")
init = read("cloud/init-secrets.sh")
local = read("tests/local/prepare-local-test.ps1")
for m in sorted(markers):
    check(f"s|{m}|" in init, f"init-secrets.sh remplace {m}", f"init-secrets.sh ne remplace pas {m}")
    check(f"'{m}'" in local, f"prepare-local-test.ps1 remplace {m}", f"prepare-local-test.ps1 ne remplace pas {m}")
check("SRT_READ_PASSPHRASE=" not in init.split("cat > secrets.txt", 1)[1],
      "la passphrase de lecture SRT n'est pas écrite dans secrets.txt",
      "la passphrase de lecture SRT est écrite dans secrets.txt")

# ---------------------------------------------------------------------------
section("2. Domaines (CORS, WHEP, CSP, Caddy)")
m = re.search(r"webrtcAllowOrigin:\s*'([^']*)'", template)
check(bool(m) and m.group(1) == SITE_ORIGIN, f"CORS MediaMTX limité à {SITE_ORIGIN}",
      f"webrtcAllowOrigin = {m.group(1) if m else 'absent'}, attendu {SITE_ORIGIN}")
player = read("website/player.js")
m = re.search(r"whepUrl:\s*'([^']*)'", player)
check(bool(m) and m.group(1) == f"https://{STREAM_HOST}/live/whep", f"player.js -> https://{STREAM_HOST}/live/whep",
      f"whepUrl = {m.group(1) if m else 'absent'}")
caddy = read("cloud/Caddyfile")
check(re.search(rf"^{re.escape(STREAM_HOST)}\s*\{{", caddy, re.M) is not None,
      f"Caddy sert {STREAM_HOST}", f"Caddyfile ne déclare pas {STREAM_HOST}")
check("path /live/whep /live/whep/*" in caddy and 'respond "Not found" 404' in caddy,
      "Caddy n'expose que /live/whep, 404 ailleurs", "Caddy expose plus que /live/whep")
check("max_size" in caddy, "taille des requêtes WHEP limitée", "pas de limite de taille sur WHEP")
for url, where in ((SITE_ORIGIN, "init-secrets.sh (lien spectateur)"),
                   (f"srt://{STREAM_HOST}:8890", "init-secrets.sh (URL SRT)")):
    check(url in init, f"{where} : {url}", f"{where} n'utilise pas {url}")

# ---------------------------------------------------------------------------
section("3. MediaMTX : surface minimale")
for key in ("api", "metrics", "pprof", "playback", "rtsp", "rtmp", "hls"):
    check(re.search(rf"^{key}:\s*no\b", template, re.M) is not None, f"{key}: no", f"{key} n'est pas désactivé")
check(re.search(r"^\s*overridePublisher:\s*no\b", template, re.M) is not None,
      "overridePublisher: no (une 2e source ne coupe pas la 1re)", "overridePublisher n'est pas à no")
check("srtReadPassphrase: __SRT_READ_PASSPHRASE__" in template, "lecture SRT fermée par une passphrase aléatoire",
      "srtReadPassphrase absent")
check(re.search(r"^webrtcIPsFromInterfaces:\s*no\b", template, re.M) is not None,
      "IP internes Docker non annoncées", "webrtcIPsFromInterfaces n'est pas à no")
paths = re.findall(r"^  (\w+):\s*$", template.split("\npaths:", 1)[1], re.M)
check(paths == ["live"], "un seul chemin : live", f"chemins déclarés : {paths}")
perms = re.findall(r"action:\s*(\w+)\s*\n\s*path:\s*(\w+)", template)
check(sorted(perms) == [("publish", "live"), ("read", "live")], "droits : ps4 publie, viewer lit, sur live seulement",
      f"droits inattendus : {perms}")

# ---------------------------------------------------------------------------
section("4. Ports")
compose = read("cloud/docker-compose.yml")
published = set()
for host, cont, proto in re.findall(r'-\s*"(\d+):(\d+)(?:/(udp|tcp))?"', compose):
    published.add((proto or "tcp", int(host)))
expected = {("tcp", 80), ("tcp", 443), ("udp", 8890), ("udp", 8189), ("tcp", 8189)}
check(published == expected, "docker-compose publie exactement 80, 443, 8890/udp, 8189/udp+tcp",
      f"ports publiés : {sorted(published)}")
fw = read("cloud/open-firewall.sh")
fw_rules = {(p, int(n)) for p, n in re.findall(r'"(tcp|udp):(\d+):', fw)}
check(fw_rules == expected, "open-firewall.sh ouvre les mêmes ports", f"open-firewall.sh : {sorted(fw_rules)}")
readme = read("docs/SERVEUR-LOUE.md")
rows = {(p.lower(), int(n)) for p, n in re.findall(r"^\|\s*(TCP|UDP)\s*\|\s*(\d+)\s*\|", readme, re.M)}
check(rows == expected, "tableau Security List du guide identique", f"guide : {sorted(rows)}")
check(re.search(r'"(?:[\d.]+:)?8889:', compose) is None, "8889 (WHEP en clair) n'est pas publié sur l'hôte",
      "le port 8889 est publié sur l'hôte")
check(compose.count("no-new-privileges:true") == 2, "no-new-privileges sur les deux conteneurs",
      "no-new-privileges manquant")
check(re.search(r"image:\s*bluenviron/mediamtx:1\.9\.3\b", compose) is not None,
      "MediaMTX figé en 1.9.3 (clés de config testées)", "version de MediaMTX non figée sur 1.9.3")

# ---------------------------------------------------------------------------
section("5. Site : en-têtes (Cloudflare Pages)")
headers = read("website/_headers")
check(not (ROOT / "website/.htaccess").exists(), "pas de .htaccess (inutile sur Pages)", ".htaccess présent")
check(re.search(r"^/\*\s*$", headers, re.M) is not None, "règles appliquées à tout le site (/*)", "bloc /* absent")
csp = re.search(r"Content-Security-Policy:\s*(.+)", headers)
csp = csp.group(1) if csp else ""
for frag in ("default-src 'self'", "script-src 'self'", f"connect-src https://{STREAM_HOST}",
             "frame-ancestors 'none'", "base-uri 'none'"):
    check(frag in csp, f"CSP : {frag}", f"CSP sans « {frag} »")
check("unsafe-inline" not in csp and "unsafe-eval" not in csp, "CSP sans unsafe-inline/unsafe-eval", "CSP trop permissive")
for h in ("X-Frame-Options: DENY", "X-Content-Type-Options: nosniff", "X-Robots-Tag: noindex",
          "Referrer-Policy: no-referrer", "Strict-Transport-Security:", "Permissions-Policy:"):
    check(h in headers, h, f"en-tête manquant : {h}")
check(re.search(r"^\s*!\s*Access-Control-Allow-Origin\s*$", headers, re.M) is not None,
      "CORS par défaut de Pages retiré", "« ! Access-Control-Allow-Origin » manquant")
index = read("website/index.html")
check(re.search(r"<script(?![^>]*\bsrc=)[^>]*>", index) is None
      and re.search(r"<[^>]+\son[a-z]+\s*=", index, re.I) is None
      and re.search(r"<style\b|\sstyle\s*=", index, re.I) is None,
      "aucun script ni style en ligne dans index.html (compatible CSP)", "script ou style en ligne dans index.html")
check('name="robots" content="noindex' in index, "meta robots noindex", "meta robots noindex absente")

# ---------------------------------------------------------------------------
section("6. Fins de ligne (fichiers envoyés sur la VM)")
for rel in ("cloud/init-secrets.sh", "cloud/open-firewall.sh", "cloud/docker-compose.yml",
            "cloud/mediamtx.template.yml", "cloud/Caddyfile"):
    data = (ROOT / rel).read_bytes()
    check(b"\r\n" not in data, f"{rel} en LF", f"{rel} contient des CRLF (bash\\r sur la VM)")

# ---------------------------------------------------------------------------
section("7. Secrets")
try:
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True,
                             check=True).stdout.split()
except (OSError, subprocess.CalledProcessError):
    tracked = []
    print("  [--]     git indisponible : contrôle des fichiers suivis ignoré")
bad_names = [f for f in tracked if re.search(r"(^|/)(mediamtx\.yml|secrets[^/]*\.txt|\.env.*|id_(rsa|ed25519|ecdsa)[^/]*|[^/]*\.(pem|key|p12|pfx|ppk|zip))$", f)]
check(not bad_names, "aucun fichier de secrets suivi par Git", f"fichiers sensibles suivis : {bad_names}")
gitignore = read(".gitignore")
for pat in ("**/mediamtx.yml", "**/secrets.txt", "tests/local/out/", "*.zip"):
    check(pat in gitignore, f".gitignore couvre {pat}", f".gitignore ne couvre pas {pat}")
suspects = []
pattern = re.compile(
    r"(?:pass(?:word|phrase)?|token|secret)\s*[:=]\s*['\"]?([A-Za-z0-9+/]{16,})"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|#token=([A-Za-z0-9]{12,})", re.I)
for rel in tracked:
    p = ROOT / rel
    if not p.is_file() or p.stat().st_size > 1_000_000:
        continue
    try:
        text = p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        continue
    for mm in pattern.finditer(text):
        val = next((g for g in mm.groups() if g), mm.group(0))
        if re.fullmatch(r"X+|[A-Z_]+|.*(?:PASS|TOKEN|PASSPHRASE).*", val) or val.startswith("plscheck"):
            continue
        suspects.append(f"{rel}: {val[:6]}…")
check(not suspects, "aucune valeur ressemblant à un secret dans les fichiers suivis",
      "valeurs suspectes : " + ", ".join(suspects))

print()
print("Résultat : aucun échec." if fails == 0 else f"Résultat : {fails} échec(s).")
sys.exit(fails)
