"""Démo de l'interface dans un navigateur, avec une fausse console : python tests/app/demo_interface.py [port]. Ctrl+C arrête."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outils  # noqa: E402

d = outils.environnement_test()
from liveshare import application  # noqa: E402

c = application.Controle(d)
srt, page, video = outils.ports_libres(3)
c.reglages.changer(port_srt=srt, port_page=page, port_video=video)
s = application.servir(c, int(sys.argv[1]) if len(sys.argv) > 1 else 0)
src = outils.Source(d, "127.0.0.1", srt, c.reglages["mot_de_passe"], c.reglages["phrase"])
c.reglages.valeurs["ip_pc"] = ""
application.systeme.adresse_locale = lambda: "127.0.0.1"      # la fausse console publie sur 127.0.0.1
print(f"http://127.0.0.1:{s.server_port}/", flush=True)
src.lancer()
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    src.fermer()
    c.fermer()
