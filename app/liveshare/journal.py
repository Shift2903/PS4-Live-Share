"""Journal de diagnostic : un fichier par jour dans le dossier de données, les mots de passe toujours masqués."""
import logging
import re
import time

_SECRETS = set()


def cacher(*valeurs):
    """Déclare des valeurs à ne jamais écrire."""
    _SECRETS.update(v for v in valeurs if v and len(v) >= 6)


def masquer(texte):
    for s in sorted(_SECRETS, key=len, reverse=True):
        texte = texte.replace(s, "***")
    return re.sub(r"(?i)(authorization: *basic) +\S+", r"\1 ***", texte)


class _Filtre(logging.Filter):
    def filter(self, r):
        r.msg, r.args = masquer(r.getMessage()), None
        return True


def ouvrir(dossier):
    d = dossier / "journaux"
    d.mkdir(exist_ok=True)
    for vieux in sorted(d.glob("application-*.log"))[:-14]:      # deux semaines gardées
        vieux.unlink(missing_ok=True)
    j = logging.getLogger("liveshare")
    if not j.handlers:
        h = logging.FileHandler(d / time.strftime("application-%Y-%m-%d.log"), encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
        h.addFilter(_Filtre())
        j.addHandler(h)
        j.setLevel(logging.INFO)
    return d


journal = logging.getLogger("liveshare")
