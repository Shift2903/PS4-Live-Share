"""Point d'entrée : une fenêtre (WebView2 de Windows) qui affiche l'interface servie sur 127.0.0.1.

L'interface n'est joignable que depuis ce PC, et seulement avec le jeton tiré au hasard à chaque lancement :
une page web ouverte ailleurs dans un navigateur ne peut pas la piloter."""
import ctypes
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import winreg
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import VERSION, chemins, console_ps4, progression, reseau, systeme
from .journal import cacher, journal, ouvrir
from . import pour_console
from .reglages import Erreur, Reglages
from .serveur import Direct

MEDIAMTX_SHA256 = "ea4990b3082ac4fef9c1aca21f4da1933de9ef1816412c71f9c79812ebed2c7e"     # MediaMTX 1.22.1 windows amd64


def mediamtx():
    for p in (chemins.PROGRAMME / "mediamtx" / "mediamtx.exe", chemins.PROGRAMME.parent / "emitter/build/v0.3/mediamtx-1.22.1/mediamtx.exe"):
        if p.exists():
            return p
    return chemins.PROGRAMME / "mediamtx" / "mediamtx.exe"


def empreinte_fichier(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def webview2():
    """Version du moteur WebView2 installé, ou None."""
    cle = r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for racine, c in ((winreg.HKEY_LOCAL_MACHINE, cle), (winreg.HKEY_CURRENT_USER, cle.replace("WOW6432Node\\", ""))):
        try:
            with winreg.OpenKey(racine, c) as k:
                v = winreg.QueryValueEx(k, "pv")[0]
                if v and v != "0.0.0.0":
                    return v
        except OSError:
            pass
    return None


class Controle:
    """Toutes les actions des boutons. Chaque méthode rend un dictionnaire pour l'interface."""

    def __init__(self, donnees=None):
        self.donnees = donnees or chemins.donnees()
        self.dossier_journaux = ouvrir(self.donnees)
        self.reglages = Reglages(self.donnees)
        cacher(*(self.reglages[s] for s in ("mot_de_passe", "phrase", "code_spectateur")))
        self.direct = Direct(self.reglages, mediamtx(), chemins.INTERFACE / "spectateur", self.dossier_journaux)
        self.diag = {"etat": "rien"}
        self.dernier_contact = time.time()
        journal.info("application %s ouverte", VERSION)

    # -------------------------------------------------------------- informations
    def ip_pc(self):
        return self.reglages["ip_pc"] or systeme.adresse_locale()

    def etat(self, _=None):
        self.dernier_contact = time.time()
        return {"version": VERSION, "direct": self.direct.lire_etat(), "reglages": self.reglages.publics(),
                "ip_pc": self.ip_pc(), "prepare": bool(self.reglages["ip_pc"] or self.reglages["console_a_distance"]),
                "avis": self.reglages.avis, "diagnostic": self.diag}

    def avancement(self, _=None):
        return progression.calculer(chemins.PROGRESSION)

    # -------------------------------------------------------------- préparer et vérifier
    def preparer(self, _=None):
        ip = systeme.adresse_locale()
        if not ip:
            raise Erreur("Ce PC n'est connecté à aucune box. Connecte-le, puis recommence.")
        if not self.reglages["console_a_distance"]:
            self.reglages.changer(ip_pc=ip)
        elif not self.reglages["hote_public"]:
            pub = systeme.adresse_publique()
            if not pub:
                raise Erreur("Adresse Internet de ta box introuvable. Tape-la dans l'onglet Réglages, puis recommence.")
            self.reglages.changer(hote_public=pub)
        f = self.donnees / "config.ini"
        f.write_text(self.reglages.config_console(ip), encoding="utf-8", newline="\n")
        journal.info("réglages de la console écrits dans config.ini")
        return {"fichier": str(f), "message": "Projet prêt. Les réglages de la console sont dans config.ini "
                "(bouton « Envoyer à la console » ou copie à la main dans /data/ps4-live-share/)."}

    def verifier(self, _=None):
        r, L = self.reglages, []

        def ajouter(nom, etat, detail, solution=""):
            L.append({"nom": nom, "etat": etat, "detail": detail, "solution": solution})
        maj, build = systeme.version_windows()
        ajouter("Windows 10 ou 11", "ok" if maj >= 10 else "erreur", f"version {maj}, build {build}",
                "" if maj >= 10 else "Il faut Windows 10 ou 11.")
        m = mediamtx()
        if not m.exists():
            ajouter("Serveur vidéo (MediaMTX)", "erreur", "fichier absent", "Réinstalle l'application.")
        else:
            bon = empreinte_fichier(m) == MEDIAMTX_SHA256
            ajouter("Serveur vidéo (MediaMTX)", "ok" if bon else "erreur", "1.22.1, intact" if bon else "fichier modifié ou abîmé",
                    "" if bon else "Réinstalle l'application : ce fichier ne correspond pas à la version vérifiée.")
        v = webview2()
        ajouter("Moteur d'affichage (WebView2)", "ok" if v else "attention", v or "non trouvé",
                "" if v else "Le lecteur s'ouvrira dans ton navigateur à la place.")
        ip = self.ip_pc()
        ajouter("PC connecté à une box", "ok" if ip else "erreur", ip or "aucune adresse locale",
                "" if ip else "Connecte le PC au Wi-Fi ou au câble de ta box.")
        if r["ip_pc"] and r["ip_pc"] not in systeme.adresses():
            ajouter("Adresse du PC inchangée", "erreur", f"la console envoie vers {r['ip_pc']}, le PC a maintenant {ip}",
                    "Clique sur « Préparer » puis renvoie les réglages à la console. Pour éviter que ça revienne : "
                    "réserve l'adresse du PC dans la box (bail fixe / DHCP statique).")
        box = systeme.adresse_box()
        p = reseau.Ping()
        try:
            t_box = p(box) if box else None
            t_net = p(reseau.INTERNET)
        finally:
            p.fermer()
        ajouter("Box joignable", "ok" if t_box is not None else "attention", f"{t_box} ms" if t_box is not None else "pas de réponse",
                "" if t_box is not None else "Certaines box ne répondent pas aux pings : ce n'est grave que si rien ne marche.")
        ajouter("Internet joignable", "ok" if t_net is not None else "attention", f"{t_net} ms" if t_net is not None else "pas de réponse",
                "" if t_net is not None else "Sans Internet, seul le mode local (même box) marche.")
        if not (self.direct.mtx and self.direct.mtx.poll() is None):
            occupes = [f"{n} {q}" for n, q, u in (("SRT (UDP)", r["port_srt"], True), ("page (TCP)", r["port_page"], False),
                                                   ("vidéo (UDP)", r["port_video"], True)) if not systeme.port_libre("0.0.0.0", q, u)]
            ajouter("Ports libres", "erreur" if occupes else "ok", ", ".join(occupes) or "SRT, page et vidéo libres",
                    "Un autre programme utilise ces ports : ferme-le ou change les ports dans les réglages." if occupes else "")
        if r["console_a_distance"] or r["spectateurs_a_distance"]:
            pub = systeme.adresse_publique()
            ajouter("Adresse Internet de la box", "ok" if pub else "erreur", "trouvée" if pub else "introuvable",
                    "" if pub else "Vérifie la connexion Internet.")
            if r["console_a_distance"]:
                h = r["hote_public"]
                try:
                    vise = socket.gethostbyname(h) if h else None
                except OSError:
                    vise = None
                bon = bool(pub and vise == pub)
                ajouter("La console vise bien cette box", "ok" if bon else "attention", "oui" if bon else "adresse différente ou non réglée",
                        "" if bon else "Mets l'adresse Internet de ta box dans les réglages, puis renvoie-les à la console. "
                        "Si ta box change d'adresse, utilise un nom (DNS dynamique).")
                ajouter("Redirection UDP sur la box", "attention", f"UDP {r['port_srt']} vers {ip}",
                        "À faire une fois dans l'interface de ta box. L'application ne peut pas la vérifier depuis l'intérieur : "
                        "le seul vrai test est l'arrivée de l'image.")
            if r["spectateurs_a_distance"]:
                ajouter("Redirections pour les spectateurs", "attention",
                        f"TCP {r['port_page']} et UDP+TCP {r['port_video']} vers {ip}",
                        "À faire une fois dans ta box. Sans elles, seuls les appareils de ta maison peuvent regarder.")
        journal.info("vérification : %s", ", ".join(f"{x['nom']}={x['etat']}" for x in L))
        return {"liste": L}

    # -------------------------------------------------------------- console
    def detecter(self, _=None):
        ip = systeme.adresse_locale()
        trouvees = console_ps4.rechercher(ip)
        journal.info("recherche de console : %d trouvée(s)", len(trouvees))
        if trouvees and not self.reglages["ip_console"]:
            self.reglages.changer(ip_console=trouvees[0]["ip"])
        return {"consoles": trouvees, "explication": "" if trouvees else (
            "Aucune PS4 n'a répondu. Causes possibles : console éteinte ou en mode repos profond, pas sur la même box que ce PC, "
            "réseau invité ou « isolation Wi-Fi » activée sur la box, ou un pare-feu qui bloque. Tu peux taper son adresse à la main : "
            "sur la PS4, Paramètres > Réseau > Afficher l'état de la connexion > Adresse IP.")}

    def tester(self, d):
        ip = (d or {}).get("ip") or self.reglages["ip_console"]
        if not ip:
            raise Erreur("Tape d'abord l'adresse de la console.")
        r = console_ps4.tester(ip)
        self.reglages.changer(ip_console=ip)
        journal.info("test de la console : FTP %s, capture %s", r["ftp"], r["capture"])
        return r

    def envoyer_reglages(self, d):
        ip = (d or {}).get("ip") or self.reglages["ip_console"]
        if not ip:
            raise Erreur("Tape d'abord l'adresse de la console.")
        texte = self.reglages.config_console(self.ip_pc())
        console_ps4.envoyer_reglages(ip, texte)
        journal.info("réglages envoyés à la console")
        return {"message": "Réglages envoyés. Ils serviront au prochain lancement de Live Share sur la console."}

    def changer_reglages(self, d):
        permis = {"console_a_distance", "spectateurs_a_distance", "ip_console", "hote_public", "delai_ms", "max_spectateurs",
                  "port_srt", "port_page", "port_video"}
        self.reglages.changer(**{k: v for k, v in (d or {}).items() if k in permis})
        return {"message": "Réglages enregistrés. Pense à les renvoyer à la console si l'adresse ou le délai a changé."}

    def importer(self, d):
        self.reglages.importer((d or {}).get("texte", ""))
        cacher(self.reglages["mot_de_passe"], self.reglages["phrase"])
        return {"message": "Ancien config.ini repris : la console n'a rien à changer."}

    # -------------------------------------------------------------- direct
    def demarrer(self, _=None):
        ip = self.reglages["ip_pc"] if not self.reglages["console_a_distance"] and self.reglages["ip_pc"] else systeme.adresse_locale()
        if not ip:
            raise Erreur("Ce PC n'est connecté à aucune box.")
        hotes = []
        if self.reglages["spectateurs_a_distance"]:
            hotes = [h for h in (self.reglages["hote_public"] or systeme.adresse_publique(),) if h]
        try:
            self.direct.demarrer(ip, hotes)
        except RuntimeError as e:
            raise Erreur(str(e)) from None
        systeme.garder_eveille(True)
        return self.direct.lire_etat()

    def arreter(self, _=None):
        self.direct.arreter()
        systeme.garder_eveille(False)
        return self.direct.lire_etat()

    def lien_spectateur(self, _=None):
        r = self.reglages
        hote = (r["hote_public"] or systeme.adresse_publique() or "ADRESSE-DE-TA-BOX") if r["spectateurs_a_distance"] else "127.0.0.1"
        return {"lien": f"http://{hote}:{r['port_page']}/#token={r['code_spectateur']}", "local": f"http://{self.ip_pc()}:{r['port_page']}/",
                "attention": "Ce lien contient le code d'accès : ne le donne qu'aux personnes qui doivent regarder."}

    # -------------------------------------------------------------- diagnostic réseau
    def diagnostic(self, d):
        if self.diag.get("etat") == "en_cours":
            raise Erreur("Un diagnostic est déjà en cours.")
        approfondi = (d or {}).get("mode") == "approfondi"
        self.diag = {"etat": "en_cours", "progres": 0, "etape": "Latence et stabilité"}
        threading.Thread(target=self._diagnostic, args=(approfondi,), daemon=True).start()
        return self.diag

    def _diagnostic(self, approfondi):
        try:
            box = systeme.adresse_box()
            ip_console = self.reglages["ip_console"]
            cibles = {"box": box, "internet": reseau.INTERNET}
            if ip_console:
                cibles["console"] = ip_console       # simple ping, comme la commande ping de Windows
            duree = 120 if approfondi else 15

            def progres(x):
                self.diag["progres"] = round(60 * x)
            r = reseau.latence(cibles, duree, progres=progres)
            for sens, f, pct in (("descendant", reseau.debit_descendant, 80), ("montant", reseau.debit_montant, 100)):
                self.diag.update(etape=f"Débit {sens}")
                try:
                    r[sens] = f(12 if approfondi else 6)
                except OSError:
                    r[sens] = None
                self.diag["progres"] = pct
            note, phrases = reseau.avis(r, self.reglages["max_spectateurs"] if self.reglages["spectateurs_a_distance"] else 1)
            self.diag = {"etat": "fini", "progres": 100, "resultats": r, "note": note, "avis": phrases,
                         "mode": "approfondi" if approfondi else "rapide", "heure": time.strftime("%H:%M")}
            journal.info("diagnostic %s : note %s, %s", self.diag["mode"], note, json.dumps(r))
        except Exception as e:                       # le fil ne doit jamais mourir sans le dire
            journal.exception("diagnostic")
            self.diag = {"etat": "erreur", "message": f"Le diagnostic a échoué : {e}"}

    def lire_langue(self):
        """Langue choisie au dernier lancement ("" : celle de Windows)."""
        try:
            c = (self.donnees / "langue.txt").read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError):
            return ""
        return c if c in LANGUES else ""

    def langue(self, d):
        c = d.get("code")
        if c not in LANGUES:
            raise Erreur("Langue inconnue.")
        (self.donnees / "langue.txt").write_text(c, encoding="ascii")
        return {"code": c}

    def ouvrir_journaux(self, _=None):
        os.startfile(self.dossier_journaux)
        return {"message": "Dossier des journaux ouvert."}

    def pour_la_console(self, _=None):
        """Console chez quelqu'un d'autre : dossier avec config.ini et les instructions, à lui envoyer."""
        if self.reglages["console_a_distance"] and not self.reglages["hote_public"]:
            self.preparer()
        d = pour_console.ecrire(self.donnees / "pour-la-console", self.reglages.config_console(self.ip_pc()))
        self.ouvrir(d)
        journal.info("dossier pour la console écrit")
        return {"dossier": str(d), "message": "Dossier prêt : envoie-le à la personne qui a la console, en privé "
                "(il contient les mots de passe du direct). Elle suit A-LIRE.txt, READ-ME.txt ou LEEME.txt."}

    def ouvrir(self, dossier):
        os.startfile(dossier)

    def ouvrir_donnees(self, _=None):
        os.startfile(self.donnees)
        return {"message": "Dossier des données ouvert."}

    def fermer(self):
        self.direct.arreter()
        systeme.garder_eveille(False)
        journal.info("application fermée")


ACTIONS = {"etat": "etat", "avancement": "avancement", "preparer": "preparer", "verifier": "verifier", "detecter": "detecter",
           "tester": "tester", "envoyer": "envoyer_reglages", "reglages": "changer_reglages", "importer": "importer",
           "demarrer": "demarrer", "arreter": "arreter", "lien": "lien_spectateur", "diagnostic": "diagnostic",
           "journaux": "ouvrir_journaux", "donnees": "ouvrir_donnees", "langue": "langue",
           "pour_console": "pour_la_console"}
LANGUES = ("fr", "en", "es")


class Interface(BaseHTTPRequestHandler):
    server_version, sys_version = "PS4LiveShare", ""

    def _repondre(self, code, corps, type_="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if type_.startswith("text/html"):
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-src http://127.0.0.1:* http://localhost:*; "
                             "img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(corps)

    def _hote_ok(self):
        return self.headers.get("Host", "") == f"127.0.0.1:{self.server.server_port}"     # contre le « DNS rebinding »

    def do_GET(self):
        if not self._hote_ok():
            return self._repondre(403, b"{}")
        chemin = self.path.split("?")[0]
        fichiers = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css"),
                    "/logo.svg": ("logo.svg", "image/svg+xml"), "/langue.js": ("langue.js", "text/javascript")}
        fichiers.update({f"/langues/{c}.json": (f"langues/{c}.json", "application/json") for c in LANGUES if c != "fr"})
        if chemin not in fichiers:
            return self._repondre(404, b"{}")
        nom, t = fichiers[chemin]
        d = (chemins.INTERFACE / nom).read_bytes()
        if nom == "index.html":
            d = d.replace(b"__JETON__", self.server.jeton.encode()).replace(b"__LANGUE__", self.server.controle.lire_langue().encode())
        self._repondre(200, d, t + "; charset=utf-8")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= 1 << 16:
            return self._repondre(413, b"{}")
        corps = self.rfile.read(n)                 # toujours lu : sinon Windows coupe la connexion avant la réponse
        if not self._hote_ok() or not secrets.compare_digest(self.headers.get("X-Jeton", ""), self.server.jeton):
            return self._repondre(403, b'{"erreur": "refus"}')
        action = ACTIONS.get(self.path.removeprefix("/api/"))
        if not action:
            return self._repondre(404, b"{}")
        try:
            donnees = json.loads(corps or b"{}")
            if not isinstance(donnees, dict):
                raise Erreur("Demande illisible.")
            r, code = getattr(self.server.controle, action)(donnees), 200
        except Erreur as e:
            r, code = {"erreur": str(e)}, 400
        except Exception as e:
            journal.exception("action %s", action)
            r, code = {"erreur": f"Erreur inattendue ({type(e).__name__}). Le détail est dans les journaux."}, 500
        self._repondre(code, json.dumps(r, ensure_ascii=False).encode())

    def log_message(self, *a):
        pass


def servir(controle, port=0):
    s = ThreadingHTTPServer(("127.0.0.1", port), Interface)
    s.daemon_threads = True
    s.controle, s.jeton = controle, secrets.token_urlsafe(24)
    threading.Thread(target=s.serve_forever, daemon=True, name="interface").start()
    return s


def une_seule_fois():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, False, "Local\\PS4LiveShare-une-seule-fenetre")
    return h if ctypes.get_last_error() != 183 else None       # 183 : existe déjà


def message(texte):
    ctypes.WinDLL("user32").MessageBoxW(None, texte, "PS4 Live Share", 0x40)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    verrou = une_seule_fois()
    if not verrou:
        message("PS4 Live Share est déjà ouvert.")
        return 1
    c = Controle()
    s = servir(c)
    url = f"http://127.0.0.1:{s.server_port}/"
    try:
        if "--navigateur" in argv or not webview2():
            raise ImportError
        import webview
        webview.create_window("PS4 Live Share", url, width=1180, height=820, min_size=(900, 640), background_color="#0b0d12")
        webview.start(private_mode=True)
    except ImportError:
        os.startfile(url)                         # sans WebView2 : le navigateur, et l'arrêt quand l'onglet se tait
        while time.time() - c.dernier_contact < 60:
            time.sleep(2)
    finally:
        c.fermer()
        s.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
