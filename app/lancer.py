"""Lance l'application depuis les sources : python app/lancer.py  (option --navigateur : sans fenêtre WebView2)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from liveshare.application import main  # noqa: E402

sys.exit(main())
