"""Tout ce qui parle à la console, et seulement quand l'utilisateur le demande par un bouton.

Trois échanges possibles, tous sur le réseau local :
- la recherche (UDP 987), la même question que posent les applications officielles de Sony ;
- le test de deux ports : 2121 (FTP de GoldHEN) et 7520 (capture PBS) ;
- l'envoi de config.ini par FTP.
Le port 9090 (BinLoader) n'est JAMAIS testé : une connexion vide le bloque jusqu'au redémarrage de la console.
Aucun programme n'est envoyé ni lancé sur la console."""
import ftplib
import io
import json
import socket
import time

from .reglages import DOSSIER_CONSOLE, Erreur
from .systeme import est_prive

PORT_RECHERCHE, PORT_FTP, PORT_PBS = 987, 2121, 7520
QUESTION = b"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00020020\n"


def lire_reponse(paquet):
    """Réponse d'une console à la recherche, ou None. L'identifiant matériel reçu est volontairement ignoré."""
    t = paquet[:2048].decode("utf-8", "replace").replace("\r", "").split("\n")
    d = dict(l.split(":", 1) for l in t[1:] if ":" in l)
    if not t[0].startswith("HTTP/1.1 ") or d.get("host-type") != "PS4":
        return None
    v = d.get("system-version", "")
    return {"nom": d.get("host-name", "PS4")[:40], "etat": "repos" if " 620 " in t[0] + " " else "allumee",
            "firmware": f"{int(v[:2])}.{v[2:4]}" if len(v) == 8 and v.isdigit() else "inconnu"}


def rechercher(ip_pc, secondes=3.0, cibles=None, port=PORT_RECHERCHE):
    """Consoles qui répondent sur le réseau local. Rend une liste de dictionnaires avec leur adresse."""
    if cibles is None:
        if not ip_pc:
            raise Erreur("Ce PC n'est pas connecté à un réseau local.")
        cibles = ["255.255.255.255", ip_pc.rsplit(".", 1)[0] + ".255"]
    trouvees, fin, prochain = {}, time.monotonic() + secondes, 0.0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind((ip_pc or "", 0))                          # la bonne carte réseau, même avec un VPN
        s.settimeout(0.2)
        while time.monotonic() < fin:
            if time.monotonic() >= prochain:
                prochain = time.monotonic() + 1
                for c in cibles:
                    try:
                        s.sendto(QUESTION, (c, port))
                    except OSError:
                        pass
            try:
                paquet, (ip, _) = s.recvfrom(4096)
            except OSError:
                continue
            r = lire_reponse(paquet)
            if r:
                trouvees[ip] = {"ip": ip, **r}
    return list(trouvees.values())


def _port(ip, port, delai=3.0):
    """'ouvert', 'ferme' (la console répond non) ou 'muet' (rien ne répond)."""
    try:
        socket.create_connection((ip, port), delai).close()
        return "ouvert"
    except ConnectionRefusedError:
        return "ferme"
    except OSError:
        return "muet"


def _capture(ip, port, delai=3.0):
    """Compteurs de la capture PBS, ou None."""
    try:
        with socket.create_connection((ip, port), delai) as s:
            s.settimeout(delai)
            s.sendall(b"GET /status.json HTTP/1.1\r\nHost: ps4\r\nConnection: close\r\n\r\n")
            d = b""
            while len(d) < 65536 and (m := s.recv(4096)):
                d += m
        j = json.loads(d.split(b"\r\n\r\n", 1)[1])
        return {"images": int(j["frames"]), "fps": float(j.get("fps", 0))}
    except (OSError, ValueError, IndexError, KeyError, TypeError):
        return None


def tester(ip, port_ftp=PORT_FTP, port_pbs=PORT_PBS, autoriser=est_prive):
    """Diagnostic de la liaison avec la console : ports, capture, et quoi faire."""
    if not autoriser(ip):
        raise Erreur("Ce n'est pas une adresse de ton réseau local. Exemple : 192.168.1.20.")
    ftp = _port(ip, port_ftp)
    avant = _capture(ip, port_pbs)
    pbs = "ouvert" if avant else _port(ip, port_pbs)
    if avant:
        time.sleep(1)
        apres = _capture(ip, port_pbs)
        avance = bool(apres and apres["images"] > avant["images"])
    conseils = []
    if ftp == pbs == "muet":
        conseils.append("Rien ne répond à cette adresse. Vérifie que la console est allumée, sur la même box que ce PC, "
                        "et que l'adresse est la bonne : Paramètres > Réseau > Afficher l'état de la connexion.")
    else:
        if ftp != "ouvert":
            conseils.append("Le serveur FTP de GoldHEN est fermé. Il sert seulement à envoyer les réglages : "
                            "active-le dans le menu de GoldHEN le temps de l'envoi.")
        if not avant:
            conseils.append("La capture ne tourne pas. C'est normal tant que Live Share n'est pas ouvert sur la console.")
        elif not avance:
            conseils.append("La capture répond, mais l'image n'avance plus. Rouvre Live Share sur la console.")
    return {"ip": ip, "ftp": ftp, "capture": "active" if avant and avance else "figee" if avant else pbs, "conseils": conseils}


def envoyer_reglages(ip, texte, port=PORT_FTP, autoriser=est_prive):
    """Dépose config.ini sur la console. L'ancien fichier est gardé ; rien n'est remplacé si la relecture diffère."""
    if not autoriser(ip):
        raise Erreur("Les réglages contiennent des mots de passe : ils ne partent que vers ton réseau local.")
    d, neuf, final, avant = texte.encode(), *(f"{DOSSIER_CONSOLE}/{n}.ini" for n in ("config.neuf", "config", "config.avant"))
    f = ftplib.FTP()
    try:
        f.connect(ip, port, timeout=20)
        f.login()
        try:
            f.mkd(DOSSIER_CONSOLE)
        except ftplib.error_perm:
            pass                                           # le dossier existe déjà
        f.storbinary("STOR " + neuf, io.BytesIO(d))
        relu = bytearray()
        f.retrbinary("RETR " + neuf, relu.extend)
        if bytes(relu) != d:
            raise Erreur("La console n'a pas reçu les réglages entiers. Rien n'a été changé : recommence.")
        for action in (lambda: f.delete(avant), lambda: f.rename(final, avant)):
            try:
                action()
            except ftplib.error_perm:
                pass                                       # premier envoi : pas d'ancien fichier
        f.rename(neuf, final)
    except (OSError, EOFError, ftplib.Error) as e:
        raise Erreur(f"La console ne répond pas au FTP ({type(e).__name__}). Active le serveur FTP dans GoldHEN, puis recommence.") from None
    finally:
        f.close()
