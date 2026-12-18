"""Tests de l'application Windows, sans console ni Internet : python -m unittest tests/app/test_app.py -v"""
import http.client
import http.server
import threading
import json
import secrets
import socket
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outils  # noqa: E402

outils.environnement_test()
from liveshare import application, console_ps4, journal, progression, reglages, reseau, serveur, systeme  # noqa: E402
from liveshare.reglages import Erreur, Reglages  # noqa: E402


def attendre(cond, secondes, pas=0.25):
    fin = time.time() + secondes
    while time.time() < fin:
        v = cond()
        if v:
            return v
        time.sleep(pas)
    return cond()


class TestReglages(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_creation_secrets_neufs(self):
        a, b = Reglages(self.d), Reglages(Path(tempfile.mkdtemp()))
        self.assertEqual(len(a["mot_de_passe"]), 32)
        self.assertNotEqual(a["phrase"], b["phrase"])
        self.assertEqual(Reglages(self.d)["phrase"], a["phrase"], "relu à l'identique")

    def test_fichier_abime_garde_et_remplace(self):
        Reglages(self.d)
        (self.d / "reglages.json").write_text("{pas du json", encoding="utf-8")
        r = Reglages(self.d)
        self.assertTrue(r.avis)
        self.assertEqual(len(list(self.d.glob("reglages-abimes-*.json"))), 1)

    def test_valeurs_refusees(self):
        r = Reglages(self.d)
        for k, v in [("ip_console", "8.8.8.8"), ("delai_ms", 5000), ("hote_public", "192.168.1.1"), ("max_spectateurs", 0),
                     ("port_srt", 80), ("port_page", r["port_srt"]), ("hote_public", "pas un nom"), ("delai_ms", True)]:
            with self.assertRaises(Erreur, msg=f"{k}={v}"):
                r.changer(**{k: v})
        with self.assertRaises(Erreur):
            r.changer(inconnu=1)
        self.assertEqual(r["delai_ms"], 3000, "rien n'a changé après un refus")

    def test_console_a_distance_par_defaut(self):
        self.assertTrue(Reglages(self.d)["console_a_distance"])

    def test_config_console_cles_de_l_emetteur(self):
        r = Reglages(self.d)
        r.changer(console_a_distance=False)
        t = r.config_console("192.168.1.50")
        c = reglages.lire_ini(t)
        self.assertEqual(c["SERVER_HOST"], "192.168.1.50")
        self.assertEqual(c["SRT_LATENCY_MS"], "3000")
        self.assertEqual(set(c), {"SERVER_HOST", "SERVER_PORT", "PUBLISH_PASS", "SRT_PASSPHRASE", "SRT_KEY_LEN", "SRT_LATENCY_MS",
                                  "PBS_HOST", "PBS_PORT", "KEYFRAME_MS", "LOG_FILE", "STOP_FILE"})
        r.changer(console_a_distance=True)
        with self.assertRaises(Erreur):
            r.config_console("192.168.1.50")
        r.changer(hote_public="direct.exemple.fr")
        self.assertEqual(reglages.lire_ini(r.config_console("192.168.1.50"))["SERVER_HOST"], "direct.exemple.fr")

    def test_importer_ancien_config(self):
        r = Reglages(self.d)
        r.importer("﻿SERVER_HOST=192.168.1.10\r\nSERVER_PORT=8890\r\nPUBLISH_PASS=abcdefabcdef12\r\nSRT_PASSPHRASE=0123456789abcdef\r\nSRT_LATENCY_MS=2500\r\n")
        self.assertEqual((r["mot_de_passe"], r["ip_pc"], r["delai_ms"]), ("abcdefabcdef12", "192.168.1.10", 3000))
        with self.assertRaises(Erreur):
            r.importer("bonjour")


class TestJournal(unittest.TestCase):
    def test_secrets_masques(self):
        journal.cacher("motdepasse-tres-secret")
        self.assertEqual(journal.masquer("x motdepasse-tres-secret y"), "x *** y")
        self.assertNotIn("dmlld2Vy", journal.masquer("Authorization: Basic dmlld2VyOmNvZGU="))


class TestConsole(unittest.TestCase):
    def test_reponse_ps4(self):
        r = console_ps4.lire_reponse(b"HTTP/1.1 620 Server Standby\nhost-type:PS4\nhost-name:Salon\nsystem-version:14008011\n")
        self.assertEqual(r, {"nom": "Salon", "etat": "repos", "firmware": "14.00"})
        self.assertIsNone(console_ps4.lire_reponse(b"HTTP/1.1 200 Ok\nhost-type:PS5\n"))
        self.assertIsNone(console_ps4.lire_reponse(b"\xff\xfe n'importe quoi"))

    def test_recherche(self):
        f = outils.FaussePS4()
        try:
            r = console_ps4.rechercher("127.0.0.1", 1.5, ["127.0.0.1"], f.port)
            self.assertEqual([(x["ip"], x["firmware"]) for x in r], [("127.0.0.1", "14.00")])
            self.assertEqual(console_ps4.rechercher("127.0.0.1", 1, ["127.0.0.1"], outils.port_libre(True)), [])
        finally:
            f.fermer()

    def test_ports(self):
        ftp = socket.create_server(("127.0.0.1", 0))
        libre = outils.port_libre()
        r = console_ps4.tester("127.0.0.1", ftp.getsockname()[1], libre, autoriser=lambda ip: True)
        self.assertEqual((r["ftp"], r["capture"]), ("ouvert", "ferme"))
        self.assertTrue(any("capture" in c for c in r["conseils"]))
        ftp.close()
        with self.assertRaises(Erreur):
            console_ps4.tester("8.8.8.8")

    def test_capture_active_et_figee(self):
        pbs = outils.fake_pbs.FakePBS(outils.HOTE / "ref/spec.h264", outils.port_libre())
        etat = {"frames": 100}

        class S(http.server.BaseHTTPRequestHandler):
            def do_GET(s):
                b = json.dumps({**etat, "fps": 60}).encode()
                etat["frames"] += 60 * avance[0]
                s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)

            def log_message(s, *a):
                pass
        avance = [1]
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), S)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        p = srv.server_port
        self.assertEqual(console_ps4.tester("127.0.0.1", outils.port_libre(), p, autoriser=lambda ip: True)["capture"], "active")
        avance[0] = 0
        self.assertEqual(console_ps4.tester("127.0.0.1", outils.port_libre(), p, autoriser=lambda ip: True)["capture"], "figee")
        srv.shutdown()
        pbs.stop()

    def test_jamais_le_port_9090(self):
        src = Path(console_ps4.__file__).read_text(encoding="utf-8")
        code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#") and "9090" in l and "JAMAIS" not in l)
        self.assertEqual(code, "", "aucune connexion au BinLoader")

    def test_envoi_ftp(self):
        f = outils.Ftp({"/data/ps4-live-share/config.ini": b"ancien"})
        console_ps4.envoyer_reglages("127.0.0.1", "SERVER_HOST=1\n", f.port, autoriser=lambda ip: True)
        self.assertEqual(f.f["/data/ps4-live-share/config.ini"], b"SERVER_HOST=1\n")
        self.assertEqual(f.f["/data/ps4-live-share/config.avant.ini"], b"ancien")
        t = outils.Ftp({"/data/ps4-live-share/config.ini": b"ancien"}, tronque=True)
        with self.assertRaises(Erreur):
            console_ps4.envoyer_reglages("127.0.0.1", "SERVER_HOST=1\n", t.port, autoriser=lambda ip: True)
        self.assertEqual(t.f["/data/ps4-live-share/config.ini"], b"ancien", "relecture fausse : rien remplacé")
        with self.assertRaises(Erreur):
            console_ps4.envoyer_reglages("127.0.0.1", "x", outils.port_libre(), autoriser=lambda ip: True)
        with self.assertRaises(Erreur):
            console_ps4.envoyer_reglages("203.0.113.5", "x")


class TestReseau(unittest.TestCase):
    def test_resume(self):
        r = reseau.resumer([10, 12, None, 11, None, None, None, 900, 13], 2)
        self.assertEqual((r["perdus_pct"], r["coupures"], r["mediane_ms"]), (44.4, 1, 12))

    def test_avis_honnete(self):
        bon = {"envoyes": 100, "perdus_pct": 0, "mediane_ms": 3, "p95_ms": 6, "gigue_ms": 1, "coupures": 0}
        note, phrases = reseau.avis({"box": bon, "internet": {**bon, "mediane_ms": 20}, "descendant": 49, "montant": 3}, 2)
        self.assertLess(note, 100)
        self.assertTrue(any("console" in p and "pas mesurée" in p for p in phrases))
        self.assertTrue(any("montant" in p and "trop juste" in p for p in phrases))
        note, _ = reseau.avis({"box": {**bon, "perdus_pct": 100}, "internet": {**bon, "perdus_pct": 100}})
        self.assertLessEqual(note, 10)

    def test_debits_non_mesures_pas_100(self):
        bon = {"envoyes": 100, "perdus_pct": 0, "mediane_ms": 3, "p95_ms": 6, "gigue_ms": 1, "coupures": 0}
        note, phrases = reseau.avis({"box": bon, "internet": bon, "descendant": None, "montant": None})
        self.assertLess(note, 100)
        self.assertTrue(any("non mesuré" in p for p in phrases))

    def test_latence_ping_simule(self):
        vu = []
        r = reseau.latence({"a": "x", "b": None}, 1, pas=0.1, ping=lambda ip: vu.append(ip) or 5)
        self.assertEqual(r["a"]["mediane_ms"], 5)
        self.assertEqual(r["b"]["perdus_pct"], 100)

    def test_ping_windows_local(self):
        p = reseau.Ping()
        try:
            self.assertIsNotNone(p("127.0.0.1"))
        finally:
            p.fermer()


class TestProgression(unittest.TestCase):
    def test_pas_100(self):
        r = progression.calculer(outils.R / "app/progression.json")
        self.assertLess(r["pourcentage"], 100)
        self.assertTrue(any(f["etat"] == "a_faire" and f["nom"] == "Son" for f in r["fonctions"]))

    def test_refuse_un_etat_inconnu(self):
        f = Path(tempfile.mkdtemp()) / "p.json"
        f.write_text(json.dumps({"version": "x", "fonctions": [{"nom": "a", "poids": 1, "etat": "parfait"}]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            progression.calculer(f)


class Banc:
    """Application réelle (Controle) + fausse console qui publie en SRT."""

    def __init__(self, **reg):
        self.d = Path(tempfile.mkdtemp(prefix="banc-"))
        self.c = application.Controle(self.d)
        srt, page, video = outils.ports_libres(3)
        self.c.reglages.changer(port_srt=srt, port_page=page, port_video=video, **reg)
        self.r = self.c.reglages
        self.src = outils.Source(self.d, "127.0.0.1", srt, self.r["mot_de_passe"], self.r["phrase"])

    def demarrer(self):
        self.c.direct.demarrer("127.0.0.1", ["127.0.0.1"])

    def phase(self):
        return self.c.direct.lire_etat()["phase"]

    def fermer(self):
        self.src.fermer()
        self.c.fermer()


class TestDirect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = Banc()
        cls.b.demarrer()

    @classmethod
    def tearDownClass(cls):
        cls.b.fermer()

    def test_1_attente_puis_direct(self):
        b = self.b
        self.assertTrue(attendre(lambda: b.phase() == "attente", 5))
        b.src.lancer()
        self.assertTrue(attendre(lambda: b.phase() == "direct", 15), b.c.direct.lire_etat())
        e = attendre(lambda: (x := b.c.direct.lire_etat())["debit"] > 1 and x, 5)
        self.assertTrue(e and 1 < e["debit"] < 20, e)

    def test_2_whep_code(self):
        b = self.b
        p = b.r["port_page"]

        def post(code):
            c = http.client.HTTPConnection("127.0.0.1", p, timeout=10)
            import base64
            c.request("POST", "/live/whep", b"v=0\r\n", {"Content-Type": "application/sdp",
                      "Authorization": "Basic " + base64.b64encode(f"viewer:{code}".encode()).decode()})
            return c.getresponse().status
        self.assertIn(post("mauvais-code"), (401, 403))
        self.assertEqual(urllib.request.urlopen(f"http://127.0.0.1:{p}/", timeout=5).status, 200)
        for chemin in ("/../reglages.json", "/mediamtx.log", "/v3/paths/list"):
            with self.assertRaises(urllib.error.HTTPError, msg=chemin):
                urllib.request.urlopen(f"http://127.0.0.1:{p}{chemin}", timeout=5)

    def test_3_lecture_navigateur(self):
        b = self.b
        b.src.lancer() if not b.src.p else None
        attendre(lambda: b.phase() == "direct", 15)
        nav = outils.Navigateur()
        try:
            o = nav.onglet(f"http://127.0.0.1:{b.r['port_page']}/voir")
            n = attendre(lambda: o.images()[0] > 120 and o.images(), 25)
            self.assertTrue(n, f"pas d'image dans le lecteur : {o.images()}")
            self.assertTrue(attendre(lambda: b.c.direct.lire_etat()["spectateurs"] == 1, 5))
            o.fermer()
        finally:
            nav.fermer()

    def test_4_coupure_puis_reprise(self):
        b = self.b
        b.src.arreter(brutal=True)
        self.assertTrue(attendre(lambda: b.phase() in ("attente", "fige"), 20))
        b.src.lancer()
        self.assertTrue(attendre(lambda: b.phase() == "direct", 20))


class TestRefus(unittest.TestCase):
    def test_mauvais_secrets_refuses(self):
        b = Banc()
        try:
            b.demarrer()
            b.src.lancer(PUBLISH_PASS=secrets.token_hex(16))
            time.sleep(6)
            self.assertEqual(b.phase(), "attente")
            b.src.arreter()
            b.src.lancer(SRT_PASSPHRASE=secrets.token_hex(16))
            time.sleep(6)
            self.assertEqual(b.phase(), "attente")
        finally:
            b.fermer()
        log = (b.d / "journaux/mediamtx.log").read_text(encoding="utf-8", errors="replace")
        for s in ("mot_de_passe", "phrase", "code_spectateur"):
            self.assertNotIn(b.r[s], log)

    def test_port_occupe_explique(self):
        b = Banc()
        gene = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        gene.bind(("127.0.0.1", b.r["port_srt"]))
        try:
            with self.assertRaises(RuntimeError) as e:
                b.demarrer()
            self.assertIn("Port déjà utilisé", str(e.exception))
            self.assertEqual(b.phase(), "arrete")
        finally:
            gene.close()
            b.fermer()

    def test_arret_brutal_mediamtx(self):
        b = Banc()
        try:
            b.demarrer()
            b.c.direct.mtx.kill()
            self.assertTrue(attendre(lambda: b.phase() == "erreur", 5))
            self.assertTrue(attendre(lambda: b.c.direct.mtx is None, 10))
            b.demarrer()
            self.assertTrue(attendre(lambda: b.phase() == "attente", 5), "relance possible après l'erreur")
        finally:
            b.fermer()

    def test_echec_apres_lancement_ne_laisse_rien(self):
        b = Banc()
        vrai = serveur.ThreadingHTTPServer

        def panne(*a, **k):
            raise OSError("port pris entre-temps")
        serveur.ThreadingHTTPServer = panne
        try:
            with self.assertRaises(OSError):
                b.demarrer()
            self.assertIsNone(b.c.direct.mtx, "MediaMTX ne doit pas rester lancé")
            self.assertEqual(b.phase(), "arrete")
        finally:
            serveur.ThreadingHTTPServer = vrai
            b.fermer()

    def test_aucun_processus_apres_arret(self):
        avant = {p.pid for p in outils.processus_enfants()}
        for _ in range(3):
            b = Banc()
            b.demarrer()
            pid = b.c.direct.mtx.pid
            b.fermer()
            self.assertNotIn(pid, {p.pid for p in outils.processus_enfants()})
        self.assertEqual({p.pid for p in outils.processus_enfants()} - avant, set())


class TestInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = application.Controle(Path(tempfile.mkdtemp()))
        cls.c.reglages.changer(hote_public="direct.exemple.fr")     # pas de recherche sur Internet pendant les tests
        cls.s = application.servir(cls.c)
        cls.p = cls.s.server_port

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.c.fermer()

    def appel(self, action, donnees=None, jeton=None, hote=None):
        c = http.client.HTTPConnection("127.0.0.1", self.p, timeout=30)
        h = {"X-Jeton": self.s.jeton if jeton is None else jeton, "Content-Type": "application/json"}
        if hote:
            h["Host"] = hote
        c.request("POST", "/api/" + action, json.dumps(donnees or {}), h)
        r = c.getresponse()
        return r.status, json.loads(r.read() or b"{}")

    def test_jeton_obligatoire(self):
        self.assertEqual(self.appel("etat", jeton="faux")[0], 403)
        self.assertEqual(self.appel("etat", hote="malveillant.exemple:80")[0], 403)
        self.assertEqual(self.appel("etat")[0], 200)
        self.assertEqual(self.appel("inconnu")[0], 404)

    def test_page_avec_jeton(self):
        t = urllib.request.urlopen(f"http://127.0.0.1:{self.p}/", timeout=5).read().decode()
        self.assertIn(self.s.jeton, t)
        self.assertNotIn("__JETON__", t)

    def test_etat_sans_secret(self):
        code, e = self.appel("etat")
        texte = json.dumps(e)
        for s in ("mot_de_passe", "phrase", "code_spectateur"):
            self.assertNotIn(self.c.reglages[s], texte)

    def test_erreur_claire(self):
        code, e = self.appel("tester", {"ip": "8.8.8.8"})
        self.assertEqual(code, 400)
        self.assertIn("réseau local", e["erreur"])
        code, e = self.appel("reglages", {"delai_ms": 9000})
        self.assertEqual(code, 400)

    def test_preparer_et_verifier(self):
        code, r = self.appel("preparer")
        self.assertEqual(code, 200, r)
        self.assertTrue(Path(r["fichier"]).exists())
        code, v = self.appel("verifier")
        self.assertEqual(code, 200)
        noms = {x["nom"]: x["etat"] for x in v["liste"]}
        self.assertEqual(noms["Serveur vidéo (MediaMTX)"], "ok")
        self.assertEqual(noms["Windows 10 ou 11"], "ok")

    def test_avancement(self):
        code, a = self.appel("avancement")
        self.assertEqual(code, 200)
        self.assertLess(a["pourcentage"], 100)


class TestLangues(unittest.TestCase):
    """Anglais et espagnol : choix gardé entre deux lancements, et aucune phrase oubliée."""
    LANGUES = ("en", "es")

    @classmethod
    def setUpClass(cls):
        cls.c = application.Controle(Path(tempfile.mkdtemp()))
        cls.s = application.servir(cls.c)
        cls.p = cls.s.server_port

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.c.fermer()

    appel = TestInterface.appel

    def lire(self, chemin):
        try:
            r = urllib.request.urlopen(f"http://127.0.0.1:{self.p}{chemin}", timeout=5)
            return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, ""

    def dico(self, code):
        return json.loads((application.chemins.INTERFACE / "langues" / f"{code}.json").read_text(encoding="utf-8"))

    def test_choix_garde(self):
        self.assertEqual(self.appel("langue", {"code": "es"})[0], 200)
        self.assertIn('name="langue" content="es"', self.lire("/")[1])
        autre = application.Controle(self.c.donnees)          # nouveau lancement : même choix
        self.assertEqual(autre.lire_langue(), "es")
        autre.fermer()
        self.assertEqual(self.appel("langue", {"code": "xx"})[0], 400)
        self.appel("langue", {"code": "fr"})

    def test_fichiers_servis(self):
        self.assertEqual(self.lire("/langue.js")[0], 200)
        for c in self.LANGUES:
            self.assertEqual(self.lire(f"/langues/{c}.json")[0], 200)
        self.assertEqual(self.lire("/langues/xx.json")[0], 404)
        self.assertEqual(self.lire("/langues/../reglages.ini")[0], 404)

    def test_phrases_du_moteur_traduites(self):
        cles = outils.phrases_du_moteur()
        self.assertGreater(len(cles), 80)
        for c in self.LANGUES:
            d = self.dico(c)
            manque = [k for k in cles if k not in d]
            self.assertEqual(manque, [], f"{c} : {len(manque)} phrases sans traduction")
            for k, v in d.items():
                self.assertEqual(k.count("{}"), len(__import__("re").findall(r"\{\d*\}", v)), f"{c} : {k}")

    def test_pages_traduites(self):
        nav = outils.Navigateur()
        try:
            for url, attendre_lecteur in ((f"http://127.0.0.1:{self.p}/?langue=fr", False),):
                o = nav.onglet(url)
                attendre(lambda: o.js("typeof Langue") == "object", 10)
                cles = o.js("Langue.cles(document.body)")
                o.fermer()
                for c in self.LANGUES:
                    d = self.dico(c)
                    self.assertEqual([k for k in cles if k not in d], [], c)
            cles = outils.phrases_du_lecteur(nav)
            self.assertGreater(len(cles), 10)
            for c in self.LANGUES:
                d = self.dico(c)
                self.assertEqual([k for k in cles if k not in d], [], c)
        finally:
            nav.fermer()


class TestConsoleADistance(unittest.TestCase):
    """La console est chez quelqu'un d'autre : tout se prépare depuis le PC, sans FTP sur la même box."""

    def setUp(self):
        self.c = application.Controle(Path(tempfile.mkdtemp()))
        self.vrai = application.systeme.adresse_publique
        application.systeme.adresse_publique = lambda: "93.184.216.34"

    def tearDown(self):
        application.systeme.adresse_publique = self.vrai
        self.c.fermer()

    def test_preparer_trouve_l_adresse_de_la_box(self):
        self.c.preparer()
        self.assertEqual(self.c.reglages["hote_public"], "93.184.216.34")
        c = reglages.lire_ini((self.c.donnees / "config.ini").read_text(encoding="utf-8"))
        self.assertEqual(c["SERVER_HOST"], "93.184.216.34")

    def test_adresse_deja_tapee_gardee(self):
        self.c.reglages.changer(hote_public="direct.exemple.fr")
        self.c.preparer()
        self.assertEqual(self.c.reglages["hote_public"], "direct.exemple.fr")

    def test_box_introuvable_explique(self):
        application.systeme.adresse_publique = lambda: None
        with self.assertRaises(Erreur) as e:
            self.c.preparer()
        self.assertIn("Réglages", str(e.exception))

    def test_dossier_pour_la_console(self):
        self.c.ouvrir = lambda d: None                  # pas d'Explorateur pendant les tests
        r = self.c.pour_la_console()
        d = Path(r["dossier"])
        c = reglages.lire_ini((d / "config.ini").read_text(encoding="utf-8"))
        self.assertEqual(c["SERVER_HOST"], "93.184.216.34")
        self.assertEqual(c["SRT_PASSPHRASE"], self.c.reglages["phrase"])
        for nom in ("A-LIRE.txt", "READ-ME.txt", "LEEME.txt"):
            t = (d / nom).read_text(encoding="utf-8")
            self.assertIn("2121", t)
            self.assertIn("/data/ps4-live-share", t)
            self.assertNotIn(self.c.reglages["phrase"], t)   # les mots de passe restent dans config.ini seulement


if __name__ == "__main__":
    unittest.main(verbosity=2)
