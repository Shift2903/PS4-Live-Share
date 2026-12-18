"""Diagnostic du réseau de ce PC : latence, gigue, pertes, stabilité, débits.

Ce que ces mesures NE disent PAS : la qualité du Wi-Fi de la console. Elles mesurent le PC et sa box.
Les débits viennent du service de test public de Cloudflare (speed.cloudflare.com) : aucun compte, aucune donnée
personnelle envoyée, seulement des octets de remplissage."""
import ctypes
import socket
import statistics
import struct
import threading
import time
import urllib.request

INTERNET = "1.0.0.1"          # pas 1.1.1.1 : certaines box y répondent elles-mêmes
DEBIT_VIDEO = 4.5             # Mb/s, docs/SPEC-SOURCE.md
CLIENT = {"User-Agent": "PS4LiveShare/1.0"}     # nom générique : sans lui, le service refuse (403)


class Ping:
    """Ping ICMP par l'API de Windows (pas de fenêtre, pas de droits administrateur)."""

    def __init__(self):
        self.d = ctypes.WinDLL("iphlpapi")
        self.d.IcmpCreateFile.restype = ctypes.c_void_p
        self.d.IcmpSendEcho.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint16,
                                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        self.d.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
        self.h = self.d.IcmpCreateFile()
        self.tampon = ctypes.create_string_buffer(256)

    def __call__(self, ip, delai_ms=1000):
        """Temps en ms, ou None si pas de réponse."""
        a = struct.unpack("<I", socket.inet_aton(ip))[0]
        ok = self.d.IcmpSendEcho(self.h, a, b"x" * 32, 32, None, self.tampon, 256, delai_ms)
        return struct.unpack_from("<I", self.tampon, 8)[0] if ok and struct.unpack_from("<I", self.tampon, 4)[0] == 0 else None

    def fermer(self):
        self.d.IcmpCloseHandle(self.h)


def resumer(mesures, duree):
    """Statistiques d'une liste de temps (None = perdu)."""
    bons = [m for m in mesures if m is not None]
    r = {"envoyes": len(mesures), "perdus_pct": round(100 * (len(mesures) - len(bons)) / len(mesures), 1) if mesures else None}
    if bons:
        ecarts = [abs(a - b) for a, b in zip(bons, bons[1:])]
        r.update(mediane_ms=statistics.median(bons), p95_ms=sorted(bons)[int(len(bons) * .95) - (len(bons) >= 20)],
                 max_ms=max(bons), gigue_ms=round(statistics.mean(ecarts), 1) if ecarts else 0.0)
    trous, cours = 0, 0                                  # coupures : au moins 3 pertes ou lenteurs de suite
    for m in mesures:
        cours = cours + 1 if m is None or m > 500 else 0
        trous += cours == 3
    r["coupures"], r["duree_s"] = trous, duree
    return r


def latence(cibles, secondes, pas=0.2, arret=None, ping=None, progres=None):
    """Pings parallèles vers chaque cible. Rend {nom: résumé}."""
    ping_ = ping or Ping
    res = {n: [] for n in cibles}

    def boucle(nom, ip):
        p = ping_() if ping is None else ping
        fin = time.monotonic() + secondes
        while time.monotonic() < fin and not (arret and arret.is_set()):
            t = time.monotonic()
            res[nom].append(p(ip) if ip else None)
            time.sleep(max(0, t + pas - time.monotonic()))
        if ping is None:
            p.fermer()

    fils = [threading.Thread(target=boucle, args=(n, ip), daemon=True) for n, ip in cibles.items()]
    for f in fils:
        f.start()
    debut = time.monotonic()
    while any(f.is_alive() for f in fils):
        if progres:
            progres(min(1.0, (time.monotonic() - debut) / secondes))
        time.sleep(0.25)
    return {n: resumer(m, secondes) for n, m in res.items()}


def debit_descendant(secondes=6, url="https://speed.cloudflare.com/__down?bytes=25000000", arret=None):
    """Mb/s reçus en téléchargeant, sur plusieurs connexions, pendant au plus `secondes`."""
    return _flux(secondes, lambda: urllib.request.urlopen(urllib.request.Request(url, headers=CLIENT), timeout=10), lambda r: len(r.read(65536)), arret)


def debit_montant(secondes=6, url="https://speed.cloudflare.com/__up", arret=None):
    bloc = b"0" * 65536

    def envoyer():
        fin = time.monotonic() + secondes
        n = [0]

        class Corps:
            def __iter__(self):
                while time.monotonic() < fin and not (arret and arret.is_set()):
                    n[0] += len(bloc)
                    yield bloc
        req = urllib.request.Request(url, data=Corps(), method="POST", headers={**CLIENT, "Content-Type": "application/octet-stream"})
        return req, n
    return _flux_montant(secondes, envoyer)


def _flux(secondes, ouvrir, lire, arret, connexions=4):
    total, verrou, fin = [0], threading.Lock(), time.monotonic() + secondes
    erreurs = []

    def un():
        try:
            r = ouvrir()
            while time.monotonic() < fin and not (arret and arret.is_set()):
                n = lire(r)
                if not n:
                    r = ouvrir()
                with verrou:
                    total[0] += n
        except OSError as e:
            erreurs.append(e)
    debut = time.monotonic()
    fils = [threading.Thread(target=un, daemon=True) for _ in range(connexions)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(secondes + 15)
    if not total[0] and erreurs:
        raise OSError("serveur de test injoignable")
    return round(total[0] * 8 / max(0.1, time.monotonic() - debut) / 1e6, 1)


def _flux_montant(secondes, envoyer, connexions=4):
    comptes, erreurs = [], []

    def un():
        req, n = envoyer()
        comptes.append(n)
        try:
            urllib.request.urlopen(req, timeout=secondes + 15).read()
        except OSError as e:
            erreurs.append(e)
    debut = time.monotonic()
    fils = [threading.Thread(target=un, daemon=True) for _ in range(connexions)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(secondes + 20)
    total = sum(n[0] for n in comptes)
    if len(erreurs) == connexions:
        raise OSError("serveur de test injoignable")
    return round(total * 8 / max(0.1, time.monotonic() - debut) / 1e6, 1)


def avis(r, spectateurs_distants=1):
    """Lecture simple des résultats pour un débutant. Rend (note sur 100, [phrases])."""
    note, dire = 100, []
    box, net = r.get("box") or {}, r.get("internet") or {}
    if box.get("perdus_pct") is None:
        dire.append("La box ne répond pas aux pings : impossible de juger le Wi-Fi du PC.")
    elif box["perdus_pct"] >= 100:
        note -= 60; dire.append("La box ne répond pas : soit le PC est mal connecté, soit la box refuse les pings.")
    elif box["perdus_pct"] > 1 or box.get("coupures"):
        note -= 30; dire.append(f"Le Wi-Fi du PC perd des paquets ({box['perdus_pct']} %, {box['coupures']} coupure(s)). "
                                "Rapproche le PC de la box ou utilise un câble.")
    elif box.get("p95_ms", 0) > 50:
        note -= 15; dire.append(f"Le Wi-Fi du PC a des pics de latence ({box['p95_ms']} ms). Ça peut causer de petits gels.")
    else:
        dire.append("Le Wi-Fi (ou le câble) du PC est stable.")
    if net.get("perdus_pct") is not None and net["perdus_pct"] >= 100:
        note -= 40; dire.append("Internet ne répond pas. Le mode local marche quand même.")
    elif net.get("perdus_pct", 0) > 2 or net.get("gigue_ms", 0) > 30:
        note -= 20; dire.append(f"La connexion Internet est irrégulière (pertes {net.get('perdus_pct')} %, gigue {net.get('gigue_ms')} ms). "
                                "Le délai de 3 s est conseillé.")
    elif net.get("mediane_ms") is not None:
        dire.append(f"Internet répond en {net['mediane_ms']} ms en général : correct.")
    bas, haut = r.get("descendant"), r.get("montant")
    if bas is None or haut is None:
        note -= 10; dire.append("Débits non mesurés : le service de test n'a pas répondu. Réessaie plus tard.")
    if bas is not None:
        if bas < DEBIT_VIDEO * 1.5:
            note -= 25; dire.append(f"Débit descendant faible ({bas} Mb/s) : regarder un direct depuis ce PC risque de saccader.")
        else:
            dire.append(f"Débit descendant {bas} Mb/s : assez pour regarder ({DEBIT_VIDEO} Mb/s nécessaires).")
    if haut is not None:
        besoin = DEBIT_VIDEO * max(1, spectateurs_distants) * 1.3
        if haut < besoin:
            note -= 25; dire.append(f"Débit montant {haut} Mb/s : trop juste pour envoyer le direct à {spectateurs_distants} personne(s) "
                                    f"à distance (il faut environ {besoin:.0f} Mb/s).")
        else:
            dire.append(f"Débit montant {haut} Mb/s : assez pour {spectateurs_distants} spectateur(s) à distance.")
    dire.append("Rappel : ces mesures concernent ce PC. Le Wi-Fi de la console peut être moins bon : elle n'est pas mesurée ici.")
    return max(0, note), dire
