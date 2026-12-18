"""Vérifie qu'aucune donnée privée ne part sur GitHub : python tools/verifier_publication.py [--dist]

1. Motifs génériques dans les fichiers suivis par git (et dans dist/ avec --dist) : clés privées, jetons,
   mots de passe écrits en clair dans des réglages, chemins Windows avec un nom d'utilisateur, adresses publiques.
2. Valeurs privées de CE PC, lues dans un fichier HORS du dépôt (une par ligne) :
   %USERPROFILE%\\.ps4-live-share\\prive.txt  (adresse de la console, nom du Wi-Fi, nom DNS, adresse publique…).
   Ces valeurs ne sont jamais affichées : seul le fichier où elles apparaissent est cité.
Code de sortie : 0 si rien, 1 sinon."""
import ipaddress
import re
import subprocess
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[1]
PRIVE = Path.home() / ".ps4-live-share/prive.txt"
MOTIFS = {
    "clé privée": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "jeton GitHub": re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    "jeton Cloudflare/API": re.compile(rb"(?i)(api[_-]?token|bearer)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{30,}"),
    "secret dans un réglage": re.compile(rb"(?im)^\s*(PUBLISH_PASS|SRT_PASSPHRASE|mot_de_passe|phrase|code_spectateur|password|passphrase)\s*[:=]\s*['\"]?(?!EXEMPLE|exemple|__|\$|<|CHANGE|xxx|\*)[A-Za-z0-9_\-]{12,}"),
    "chemin avec nom d'utilisateur": re.compile(rb"(?i)c:[\\/]+users[\\/]+(?!public|<|%|nom|utilisateur|toi|user\b)[A-Za-z0-9._-]+"),
}
IGNORES = {"tools/verifier_publication.py"}
BINAIRES = {".png", ".jpg", ".pkg", ".exe", ".dll", ".pyd", ".zip", ".ico", ".elf", ".bin", ".h264", ".ts", ".sprx", ".prx"}


def fichiers(dist):
    suivis = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=R, capture_output=True, text=True, check=True).stdout.split("\n")
    out = [R / f for f in suivis if f]
    if dist:
        out += [p for p in (R / "dist").rglob("*") if p.is_file()]
    return [p for p in out if p.exists()]


def adresses_publiques(t):
    for m in re.finditer(rb"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])", t):
        try:
            a = ipaddress.IPv4Address(m.group(1).decode())
        except ValueError:
            continue
        if a.is_global and not str(a).startswith(("1.1.1.", "1.0.0.", "8.8.", "9.9.9.")) and a.version == 4:
            yield str(a)


def main():
    dist = "--dist" in sys.argv
    prive = [l.strip().encode() for l in PRIVE.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")] if PRIVE.exists() else []
    if not prive:
        print(f"Attention : {PRIVE} absent ou vide, seuls les motifs génériques sont cherchés.")
    trouve = 0
    for p in fichiers(dist):
        rel = p.relative_to(R).as_posix()
        if rel in IGNORES:
            continue
        d = p.read_bytes()
        binaire = p.suffix.lower() in BINAIRES
        for i, v in enumerate(prive):
            court = len(v) < 6                     # valeur courte (prénom…) : mot entier, casse exacte
            if court and binaire:
                continue                           # 3 lettres se retrouvent par hasard dans des données compressées
            if (re.search(rb"(?<![A-Za-z0-9])" + re.escape(v) + rb"(?![A-Za-z0-9])", d) if court else v.lower() in d.lower()):
                print(f"PRIVÉ   {rel} : valeur privée n° {i + 1}"); trouve += 1
        if p.suffix.lower() in BINAIRES:
            continue
        for nom, m in MOTIFS.items():
            if m.search(d):
                print(f"MOTIF   {rel} : {nom}"); trouve += 1
        pub = sorted(set(adresses_publiques(d)))
        if pub and not rel.startswith(("emitter/build/", "tests/")) and not rel.endswith(".deps.json"):   # .deps.json : numéros de version .NET
            print(f"ADRESSE {rel} : {len(pub)} adresse(s) publique(s) à vérifier"); trouve += 1
    print(f"\n{trouve} point(s) à vérifier." if trouve else "\nRien trouvé.")
    return 1 if trouve else 0


if __name__ == "__main__":
    sys.exit(main())
