"""Construit la version distribuable de l'application Windows : python outils-dev/construire_app.py

Sortie : dist/PS4LiveShare-<version>-windows/ (dossier prêt à lancer) et le .zip correspondant, avec son empreinte SHA-256.
Rien n'est publié. MediaMTX 1.22.1 est inclus tel quel (licence MIT), vérifié par son empreinte."""
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "app"))
from liveshare import VERSION  # noqa: E402
from liveshare.application import MEDIAMTX_SHA256  # noqa: E402

MTX = R / "emitter/build/v0.3/mediamtx-1.22.1"
NOM = f"PS4LiveShare-{VERSION}-windows"
TRAVAIL = R / "build/pyinstaller"
SORTIE = R / "dist" / NOM


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def icone():
    """Icône .ico dessinée à partir des couleurs du logo (dégradé bleu-rouge), sans fichier externe."""
    from PIL import Image, ImageDraw
    f = TRAVAIL / "icone.ico"
    t = 256
    im = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, t - 1, t - 1), 56, fill=(20, 24, 33, 255))
    for i in range(52, 0, -1):            # disque en dégradé
        k = i / 52
        c = (int(61 * k + 255 * (1 - k)), int(123 * k + 59 * (1 - k)), int(255 * k + 78 * (1 - k)), 255)
        d.ellipse((128 - i, 128 - i, 128 + i, 128 + i), fill=c)
    d.ellipse((44, 44, 212, 212), outline=(110, 100, 200, 150), width=10)
    im.save(f, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return f


def main():
    if sha(MTX / "mediamtx.exe") != MEDIAMTX_SHA256:
        sys.exit("mediamtx.exe ne correspond pas à la version vérifiée : arrêt.")
    shutil.rmtree(TRAVAIL, ignore_errors=True)
    TRAVAIL.mkdir(parents=True)
    shutil.rmtree(SORTIE, ignore_errors=True)
    sep = ";"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "PS4LiveShare",
                    "--icon", str(icone()), "--distpath", str(TRAVAIL / "dist"), "--workpath", str(TRAVAIL / "w"), "--specpath", str(TRAVAIL),
                    "--add-data", f"{R / 'app/interface'}{sep}interface", "--add-data", f"{R / 'app/progression.json'}{sep}.",
                    "--add-binary", f"{MTX / 'mediamtx.exe'}{sep}mediamtx", "--add-data", f"{MTX / 'LICENSE'}{sep}mediamtx",
                    "--collect-data", "webview", "--exclude-module", "tkinter", "--exclude-module", "cryptography", "--exclude-module", "setuptools", str(R / "app/lancer.py")], check=True)
    shutil.copytree(TRAVAIL / "dist/PS4LiveShare", SORTIE)
    shutil.copy(R / "LICENSE", SORTIE / "LICENCE-GPL-3.0.txt")
    for f in ("LISEZMOI.txt", "README.txt", "LEEME.txt"):
        shutil.copy(R / "app" / f, SORTIE / f)
    shutil.copy(R / "app/LICENCES-TIERS.txt", SORTIE / "LICENCES-TIERS.txt")
    z = SORTIE.parent / (NOM + ".zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
        for p in sorted(SORTIE.rglob("*")):
            f.write(p, Path(NOM) / p.relative_to(SORTIE))
    (z.parent / (z.name + ".sha256")).write_text(f"{sha(z)}  {z.name}\n", encoding="utf-8", newline="\n")
    print(f"Fini : {SORTIE}\n{z} ({z.stat().st_size // 1024 // 1024} Mo)\nSHA-256 {sha(z)}")


if __name__ == "__main__":
    main()
