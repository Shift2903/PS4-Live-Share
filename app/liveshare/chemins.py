"""Où sont les fichiers. Rien n'est écrit dans le dossier du programme : tout va dans le dossier de données."""
import os
import sys
from pathlib import Path

PROGRAMME = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))   # dossier extrait par PyInstaller, ou app/
INTERFACE = PROGRAMME / "interface"
MODELE_MEDIAMTX = PROGRAMME / "mediamtx.modele.yml"
PROGRESSION = PROGRAMME / "progression.json"


def donnees():
    """Dossier de données. La variable LIVESHARE_DONNEES le déplace (utile pour les tests)."""
    d = os.environ.get("LIVESHARE_DONNEES") or os.path.join(os.environ.get("LOCALAPPDATA", str(Path.home())), "PS4LiveShare")
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    return d
