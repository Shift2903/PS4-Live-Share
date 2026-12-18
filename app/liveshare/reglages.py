"""Réglages de l'application : lecture, contrôle, écriture sûre, et fichier config.ini destiné à la console."""
import ipaddress
import json
import os
import re
import secrets
import time

from .systeme import est_prive

DOSSIER_CONSOLE = "/data/ps4-live-share"
DEFAUT = {
    "console_a_distance": True,     # la console est-elle derrière une autre box ? Oui par défaut : c'est le cas le plus courant
    "spectateurs_a_distance": False,  # quelqu'un regarde-t-il depuis un autre réseau ?
    "ip_console": "",               # adresse de la console sur le réseau local
    "ip_pc": "",                    # vide : trouvée automatiquement
    "hote_public": "",              # adresse ou nom de la box de ce PC, vu d'Internet
    "delai_ms": 3000,
    "max_spectateurs": 4,
    "port_srt": 8890, "port_page": 8088, "port_video": 8189,
    "certificat": "", "cle": "",    # facultatif : HTTPS pour la page des spectateurs
}
SECRETS = ("mot_de_passe", "phrase", "code_spectateur")
NOM = re.compile(r"(?=.{4,200}$)([a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}")


class Erreur(Exception):
    """Problème à expliquer à l'utilisateur, en français simple."""


def hote_valide(h):
    if NOM.fullmatch(h):
        return True
    try:
        return ipaddress.IPv4Address(h).is_global
    except ValueError:
        return False


def verifier(r):
    """Contrôle un jeu de réglages complet. Lève Erreur avec une phrase claire."""
    for c in ("console_a_distance", "spectateurs_a_distance"):
        if not isinstance(r[c], bool):
            raise Erreur("Réglage illisible : " + c)
    if r["ip_console"] and not est_prive(r["ip_console"]):
        raise Erreur("L'adresse de la console doit être celle de ton réseau local, par exemple 192.168.1.20.")
    if r["ip_pc"] and not est_prive(r["ip_pc"]):
        raise Erreur("L'adresse du PC doit être celle de ton réseau local.")
    if r["hote_public"] and not hote_valide(r["hote_public"]):
        raise Erreur("L'adresse Internet doit être une adresse publique ou un nom, par exemple direct.exemple.fr.")
    if r["delai_ms"] not in (1000, 2000, 3000) or isinstance(r["delai_ms"], bool):
        raise Erreur("Le délai doit être de 1, 2 ou 3 secondes.")
    if type(r["max_spectateurs"]) is not int or not 1 <= r["max_spectateurs"] <= 20:
        raise Erreur("Le nombre de spectateurs va de 1 à 20.")
    ports = [r["port_srt"], r["port_page"], r["port_video"]]
    if any(type(p) is not int or not 1024 <= p <= 65535 for p in ports) or len(set(ports)) != 3:
        raise Erreur("Les ports doivent être trois nombres différents, entre 1024 et 65535.")
    if bool(r["certificat"]) != bool(r["cle"]):
        raise Erreur("Pour le HTTPS, il faut le certificat et sa clé.")
    for s in SECRETS:
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,64}", r[s]):
            raise Erreur("Mot de passe illisible : il faut 10 à 64 lettres ou chiffres.")
    return r


class Reglages:
    """Fichier reglages.json du dossier de données. Contient les mots de passe : ne jamais le partager."""

    def __init__(self, dossier):
        self.fichier = dossier / "reglages.json"
        self.avis = None            # message à montrer si l'ancien fichier était abîmé
        self.valeurs = self._lire()

    def _lire(self):
        neuf = {**DEFAUT, **{s: secrets.token_hex(16) for s in SECRETS}}
        if not self.fichier.exists():
            self._ecrire(neuf)
            return neuf
        try:
            lu = json.loads(self.fichier.read_text(encoding="utf-8"))
            return verifier({**neuf, **{k: v for k, v in lu.items() if k in neuf}})
        except (ValueError, TypeError, AttributeError, KeyError, Erreur):
            cote = self.fichier.with_name(time.strftime("reglages-abimes-%Y%m%d-%H%M%S.json"))
            os.replace(self.fichier, cote)
            self.avis = ("Le fichier de réglages était abîmé. De nouveaux mots de passe ont été créés : "
                         "il faut renvoyer les réglages à la console. L'ancien fichier est gardé à côté.")
            self._ecrire(neuf)
            return neuf

    def _ecrire(self, v):
        t = self.fichier.with_suffix(".tmp")
        with open(t, "w", encoding="utf-8", newline="\n") as f:
            json.dump(v, f, indent=1, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(t, self.fichier)                        # jamais de fichier à moitié écrit

    def __getitem__(self, k):
        return self.valeurs[k]

    def changer(self, **neuf):
        inconnus = set(neuf) - set(self.valeurs)
        if inconnus:
            raise Erreur("Réglage inconnu : " + ", ".join(sorted(inconnus)))
        v = verifier({**self.valeurs, **neuf})
        self._ecrire(v)
        self.valeurs = v

    def publics(self):
        """Réglages sans les mots de passe, pour l'interface."""
        return {k: v for k, v in self.valeurs.items() if k not in SECRETS}

    def importer(self, texte):
        """Reprend l'adresse, le délai et les mots de passe d'un config.ini existant."""
        c = lire_ini(texte)
        manque = [k for k in ("PUBLISH_PASS", "SRT_PASSPHRASE") if not c.get(k)]
        if manque:
            raise Erreur("Ce fichier n'est pas un config.ini de PS4 Live Share : il manque " + ", ".join(manque) + ".")
        hote = c.get("SERVER_HOST", "")
        neuf = {"mot_de_passe": c["PUBLISH_PASS"], "phrase": c["SRT_PASSPHRASE"]}
        if est_prive(hote):
            neuf.update(console_a_distance=False, ip_pc=hote)
        elif hote_valide(hote):
            neuf.update(console_a_distance=True, hote_public=hote)
        try:
            neuf["port_srt"] = int(c.get("SERVER_PORT", self["port_srt"]))
            d = int(c.get("SRT_LATENCY_MS", self["delai_ms"]))
        except ValueError:
            raise Erreur("Ce config.ini contient un nombre illisible.") from None
        neuf["delai_ms"] = min((1000, 2000, 3000), key=lambda x: (abs(x - d), -x))   # à égalité, le plus sûr
        self.changer(**neuf)

    def config_console(self, ip_pc):
        """Texte du config.ini de la console : mêmes clés que le fichier déjà validé avec l'émetteur 0.3."""
        hote = self["hote_public"] if self["console_a_distance"] else ip_pc
        if not hote:
            raise Erreur("Il manque l'adresse de ta box vue d'Internet (onglet À distance)." if self["console_a_distance"]
                         else "Adresse du PC introuvable : vérifie qu'il est connecté à ta box.")
        v = {"SERVER_HOST": hote, "SERVER_PORT": self["port_srt"], "PUBLISH_PASS": self["mot_de_passe"],
             "SRT_PASSPHRASE": self["phrase"], "SRT_KEY_LEN": 16, "SRT_LATENCY_MS": self["delai_ms"],
             "PBS_HOST": "127.0.0.1", "PBS_PORT": 7520, "KEYFRAME_MS": 1000,
             "LOG_FILE": DOSSIER_CONSOLE + "/emitter.log", "STOP_FILE": DOSSIER_CONSOLE + "/stop"}
        return "# PS4 Live Share. Contient des mots de passe : ne l'envoie à personne.\n" + "".join(f"{k}={x}\n" for k, x in v.items())


def lire_ini(texte):
    lignes = (l.strip() for l in texte.lstrip("﻿").splitlines())
    return {a.strip(): b.strip() for a, b in (l.split("=", 1) for l in lignes if "=" in l and not l.startswith("#"))}
