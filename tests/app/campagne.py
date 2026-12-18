"""Campagne de tests longue de l'application, sans console ni Internet : python tests/app/campagne.py --heures 5

Simulation « deux domiciles » sur un seul PC (127.0.0.x), avec des réseaux simulés :
  A (maison de la console) : fausse console --[relais montant : Wi-Fi console + envoi de la box A]--> MediaMTX (PC de A)
  B (spectateur, autre box / 4G) : MediaMTX --[relais descendant : Internet + box B ou 4G]--> navigateur Edge sans fenêtre
Ce n'est PAS un test entre deux vrais domiciles : pas de vraie box, pas de NAT réel, pas de vrai Wi-Fi.
Résultats : build/campagne/<date>/ (journal.jsonl, ressources.csv, rapport.md)."""
import argparse
import json
import random
import secrets
import socket
import statistics
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outils  # noqa: E402

outils.environnement_test()
import psutil  # noqa: E402
from liveshare import application  # noqa: E402

SORTIE = outils.R / "build/campagne" / time.strftime("%Y-%m-%d_%Hh%M")
HOTE_B = "127.0.0.2"          # adresse annoncée aux spectateurs : celle du relais descendant


class Echec(Exception):
    pass


def verifier(cond, texte):
    if not cond:
        raise Echec(texte)


def attendre(cond, s, pas=0.25):
    fin = time.time() + s
    while time.time() < fin:
        v = cond()
        if v:
            return v
        time.sleep(pas)
    return cond()


class Montage:
    """Une session complète : application (Controle) + relais A et B + fausse console + navigateur."""

    def __init__(self, nav, max_spect=4, latence=3000):
        self.d = Path(tempfile.mkdtemp(prefix="camp-"))
        self.c = application.Controle(self.d)
        srt, page, video, relais_a = outils.ports_libres(4)
        self.c.reglages.changer(port_srt=srt, port_page=page, port_video=video, max_spectateurs=max_spect)
        self.r = self.c.reglages
        self.a = outils.Relais(("127.0.0.1", relais_a), ("127.0.0.1", srt), graine=random.randrange(1 << 30))
        self.b = outils.Relais((HOTE_B, video), ("127.0.0.1", video), graine=random.randrange(1 << 30))
        self.src = outils.Source(self.d, "127.0.0.1", relais_a, self.r["mot_de_passe"], self.r["phrase"], latence)
        self.nav, self.onglets = nav, []

    def demarrer(self):
        self.c.direct.demarrer("127.0.0.1", [HOTE_B])

    def phase(self):
        return self.c.direct.lire_etat()["phase"]

    def en_direct(self, s=25):
        verifier(attendre(lambda: self.phase() == "direct", s), f"pas en direct après {s} s (état {self.phase()})")

    def spectateur(self):
        o = self.nav.onglet(f"http://127.0.0.1:{self.r['port_page']}/#token={self.r['code_spectateur']}")
        self.onglets.append(o)
        return o

    def fermer(self):
        for o in self.onglets:
            o.fermer()
        self.src.fermer()
        self.c.fermer()
        self.a.arreter()
        self.b.arreter()


class Suivi(threading.Thread):
    """Compte les images d'un onglet toutes les 0,25 s : gels (> 1 s sans image), images/s."""

    def __init__(self, onglet):
        super().__init__(daemon=True)
        self.o, self.points, self.marche = onglet, [], True
        self.start()

    def run(self):
        while self.marche:
            try:
                self.points.append((time.time(), self.o.images()[0]))
            except Exception:
                self.points.append((time.time(), None))
            time.sleep(0.25)

    def arreter(self):
        self.marche = False
        self.join(5)
        return self.bilan()

    def bilan(self, depuis=0):
        p = [(t, n) for t, n in self.points if n is not None and t >= depuis]
        if len(p) < 2:
            return {"images": 0, "ips": 0, "gels": 0, "gel_max_s": None}
        gels, gel_max, dernier_t, dernier_n = 0, 0.0, p[0][0], p[0][1]
        for t, n in p[1:]:
            if n > dernier_n:
                if t - dernier_t > 1.0:
                    gels += 1
                    gel_max = max(gel_max, t - dernier_t)
                dernier_t, dernier_n = t, n
        if p[-1][0] - dernier_t > 1.0:
            gels += 1
            gel_max = max(gel_max, p[-1][0] - dernier_t)
        return {"images": p[-1][1] - p[0][1], "ips": round((p[-1][1] - p[0][1]) / (p[-1][0] - p[0][0]), 1), "gels": gels,
                "gel_max_s": round(gel_max, 1)}


def images_avancent(o, s=20):
    n0 = o.images()[0]
    return attendre(lambda: o.images()[0] > n0 + 60, s)


# ============================================================================ scénarios
def sc_demarrage_arret(nav):
    m = Montage(nav)
    try:
        m.demarrer()
        verifier(attendre(lambda: m.phase() == "attente", 5), "pas d'attente de la console")
        m.src.lancer()
        m.en_direct()
        o = m.spectateur()
        verifier(images_avancent(o, 25), "pas d'image chez le spectateur")
        pid = m.c.direct.mtx.pid
    finally:
        m.fermer()
    verifier(not psutil.pid_exists(pid), "MediaMTX encore vivant après l'arrêt")
    verifier(all(application.systeme.port_libre("127.0.0.1", p, True) for p in (m.r["port_srt"], m.r["port_video"])), "ports pas libérés")
    return {}


def coupure(secondes):
    def sc(nav):
        m = Montage(nav)
        try:
            m.demarrer(); m.src.lancer(); m.en_direct()
            o = m.spectateur(); verifier(images_avancent(o), "pas d'image au départ")
            m.a.reglage(coupe=True); t0 = time.time()
            verifier(attendre(lambda: m.phase() in ("fige", "attente"), 5), "coupure non signalée")
            time.sleep(max(0, secondes - (time.time() - t0)))
            m.a.reglage(); t1 = time.time()
            m.en_direct(40)
            verifier(images_avancent(o, 30), "le spectateur ne reprend pas")
            return {"reprise_s": round(time.time() - t1, 1)}
        finally:
            m.fermer()
    return sc


def degrade(montant=None, descendant=None, duree=60, exiger_fluide=True):
    """Réseau dégradé pendant `duree` s. montant/descendant : réglages du relais A / B."""
    def sc(nav):
        m = Montage(nav)
        try:
            m.demarrer(); m.src.lancer(); m.en_direct()
            o = m.spectateur(); verifier(images_avancent(o), "pas d'image au départ")
            s = Suivi(o); time.sleep(3); debut = time.time()
            m.a.reglage(**(montant or {})); m.b.reglage(**(descendant or {}))
            time.sleep(duree)
            pendant = s.bilan(debut + 5)
            m.a.reglage(); m.b.reglage(); retour = time.time()
            time.sleep(20)
            apres = s.bilan(retour + 10); s.arreter()
            e = m.c.direct.lire_etat()
            r = {"pendant": pendant, "apres": apres, "srt_pertes": e.get("pertes"), "srt_abandons": e.get("abandons"),
                 "jetes_a": m.a.stats["jetes"], "jetes_b": m.b.stats["jetes"]}
            verifier(apres["ips"] > 40 and apres["gels"] == 0, f"pas revenu à la normale : {apres}")
            if exiger_fluide:
                verifier(pendant["gel_max_s"] is not None and pendant["gel_max_s"] <= 2.5 and pendant["ips"] > 40, f"trop dégradé : {pendant}")
            return r
        finally:
            m.fermer()
    return sc


def sc_plusieurs_spectateurs(nav):
    m = Montage(nav, max_spect=3)
    try:
        m.demarrer(); m.src.lancer(); m.en_direct()
        o = [m.spectateur() for _ in range(3)]
        verifier(all(images_avancent(x, 30) for x in o), "un des 3 spectateurs n'a pas d'image")
        verifier(attendre(lambda: m.c.direct.lire_etat()["spectateurs"] == 3, 10), "3 spectateurs non comptés")
        x = m.spectateur(); time.sleep(10)
        verifier(x.images()[0] == 0, "le 4e spectateur passe alors que le maximum est 3")
        o[0].fermer(); m.onglets.remove(o[0])
        verifier(attendre(lambda: x.images()[0] > 60, 40), "le 4e ne prend pas la place libérée")
        return {"spectateurs": m.c.direct.lire_etat()["spectateurs"]}
    finally:
        m.fermer()


def sc_lecteur_ferme_rouvert(nav):
    m = Montage(nav)
    try:
        m.demarrer(); m.src.lancer(); m.en_direct()
        for i in range(5):
            o = m.spectateur(); verifier(images_avancent(o, 25), f"pas d'image à l'ouverture {i + 1}")
            o.fermer(); m.onglets.remove(o)
        verifier(attendre(lambda: m.c.direct.lire_etat()["spectateurs"] == 0, 20), "sessions fantômes restantes")
        return {}
    finally:
        m.fermer()


def sc_flux_interrompu(nav):
    m = Montage(nav)
    try:
        m.demarrer(); m.src.lancer(); m.en_direct()
        o = m.spectateur(); verifier(images_avancent(o), "pas d'image")
        m.src.arreter(brutal=True)
        verifier(attendre(lambda: m.phase() in ("attente", "fige"), 20), "arrêt de la console non vu")
        time.sleep(5); m.src.lancer(); t = time.time()
        m.en_direct(30)
        verifier(images_avancent(o, 40), "le lecteur ne se reconnecte pas tout seul")
        return {"reprise_s": round(time.time() - t, 1)}
    finally:
        m.fermer()


def sc_mauvaise_config(nav):
    m = Montage(nav)
    try:
        m.demarrer()
        m.src.lancer(PUBLISH_PASS=secrets.token_hex(16)); time.sleep(6); verifier(m.phase() == "attente", "mauvais mot de passe accepté"); m.src.arreter()
        m.src.lancer(SRT_PASSPHRASE=secrets.token_hex(16)); time.sleep(6); verifier(m.phase() == "attente", "mauvaise phrase acceptée"); m.src.arreter()
        m.src.lancer(SERVER_PORT=outils.port_libre(True)); time.sleep(6); verifier(m.phase() == "attente", "état faux avec un mauvais port"); m.src.arreter()
        m.src.lancer(SERVER_HOST="hote-inexistant.invalid"); time.sleep(6); verifier(m.phase() == "attente", "état faux avec une adresse fausse"); m.src.arreter()
        m.src.lancer(); m.en_direct()
        return {}
    finally:
        m.fermer()


def sc_port_occupe(nav):
    m = Montage(nav)
    g = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); g.bind(("127.0.0.1", m.r["port_srt"]))
    try:
        try:
            m.demarrer(); raise Echec("démarrage accepté sur un port occupé")
        except RuntimeError as e:
            verifier("Port déjà utilisé" in str(e), "message peu clair")
        g.close(); m.demarrer(); m.src.lancer(); m.en_direct()
        return {}
    finally:
        g.close(); m.fermer()


def sc_serveur_tue(nav):
    m = Montage(nav)
    try:
        m.demarrer(); m.src.lancer(); m.en_direct()
        o = m.spectateur(); verifier(images_avancent(o), "pas d'image")
        m.c.direct.mtx.kill()
        verifier(attendre(lambda: m.phase() == "erreur", 5), "arrêt brutal du serveur non signalé")
        verifier(attendre(lambda: m.c.direct.mtx is None, 10), "nettoyage incomplet")
        m.demarrer(); m.en_direct(40)
        verifier(images_avancent(o, 40), "le lecteur ne revient pas après la relance")
        return {}
    finally:
        m.fermer()


def sc_redemarrage_application(nav):
    m = Montage(nav)
    try:
        avant = dict(m.r.valeurs)
        m.demarrer(); m.src.lancer(); m.en_direct()
        m.c.fermer()
        m.c = application.Controle(m.d); m.r = m.c.reglages
        verifier(m.r.valeurs == avant, "réglages ou secrets perdus au redémarrage")
        m.demarrer(); m.en_direct(40)
        return {}
    finally:
        m.fermer()


def sc_endurance(minutes):
    def sc(nav):
        m = Montage(nav)
        try:
            m.demarrer(); m.src.lancer(); m.en_direct()
            o = [m.spectateur() for _ in range(2)]
            verifier(all(images_avancent(x, 30) for x in o), "pas d'image")
            s = [Suivi(x) for x in o]; mtx = psutil.Process(m.c.direct.mtx.pid); mem = []
            fin = time.time() + minutes * 60
            while time.time() < fin:
                m.a.reglage(pertes=random.choice([0, 0, 0.005, 0.01]), retard_ms=random.choice([5, 20, 40]), gigue_ms=random.choice([2, 10]))
                time.sleep(30); mem.append(mtx.memory_info().rss / 1e6)
            b = [x.arreter() for x in s]
            moitie = len(mem) // 2
            croissance = statistics.mean(mem[moitie:]) - statistics.mean(mem[:moitie]) if moitie else 0
            verifier(all(x["ips"] > 50 for x in b), f"débit d'images trop bas : {b}")
            verifier(croissance < 30, f"mémoire de MediaMTX en hausse de {croissance:.0f} Mo")
            return {"spectateurs": b, "mtx_mo_debut": round(mem[0]), "mtx_mo_fin": round(mem[-1]), "croissance_mo": round(croissance, 1)}
        finally:
            m.fermer()
    return sc


SCENARIOS = {
    "demarrage_arret": sc_demarrage_arret,
    "coupure_wifi_3s": coupure(3),
    "coupure_wifi_12s": coupure(12),
    "wifi_console_moyen (A : 1 % pertes, 30±15 ms)": degrade({"pertes": .01, "retard_ms": 30, "gigue_ms": 15}),
    "wifi_console_mauvais (A : 5 % pertes, 60±40 ms)": degrade({"pertes": .05, "retard_ms": 60, "gigue_ms": 40}, exiger_fluide=False),
    "envoi_A_limite_8Mbps": degrade({"debit_bps": 8e6}),
    "envoi_A_trop_faible_3Mbps": degrade({"debit_bps": 3e6}, exiger_fluide=False),
    "spectateur_B_box_49Mbps (20±5 ms)": degrade(descendant={"debit_bps": 49e6, "retard_ms": 20, "gigue_ms": 5}),
    "spectateur_B_4G (1 % pertes, 60±30 ms, 20 Mb/s)": degrade(descendant={"pertes": .01, "retard_ms": 60, "gigue_ms": 30, "debit_bps": 20e6}, exiger_fluide=False),
    "spectateur_B_4G_faible (3 Mb/s)": degrade(descendant={"debit_bps": 3e6, "retard_ms": 80, "gigue_ms": 40}, exiger_fluide=False),
    "coupure_spectateur_B_5s": degrade(descendant={"coupe": True}, duree=5, exiger_fluide=False),
    "deux_reseaux_degrades": degrade({"pertes": .01, "retard_ms": 25, "gigue_ms": 10}, {"pertes": .005, "retard_ms": 40, "gigue_ms": 15, "debit_bps": 49e6}),
    "plusieurs_spectateurs": sc_plusieurs_spectateurs,
    "lecteur_ferme_rouvert": sc_lecteur_ferme_rouvert,
    "flux_interrompu_reprise": sc_flux_interrompu,
    "mauvaise_configuration": sc_mauvaise_config,
    "port_occupe": sc_port_occupe,
    "serveur_tue_brutalement": sc_serveur_tue,
    "redemarrage_application": sc_redemarrage_application,
}


def ressources(arret, fichier, moi):
    with open(fichier, "w", encoding="utf-8", buffering=1) as f:
        f.write("heure,app_mo,app_cpu_pct,mediamtx_mo,mediamtx_cpu_pct,edge_mo,processus_mediamtx\n")
        moi.cpu_percent()
        while not arret.wait(30):
            try:
                ligne_ressources(f, moi)
            except (psutil.Error, OSError) as e:      # un processus fermé pendant la mesure ne doit pas arrêter le relevé
                f.write(f"{time.strftime('%H:%M:%S')},erreur {type(e).__name__},,,,,\n")


def ligne_ressources(f, moi):
    if True:            # garde l'indentation d'origine
        if True:
            m = [p for p in psutil.process_iter(["name"]) if p.info["name"] == "mediamtx.exe"]
            mo = sum(p.memory_info().rss for p in m) / 1e6 if m else 0
            cpu = sum(p.cpu_percent(1) for p in m) / psutil.cpu_count() if m else 0
            edge = sum(p.memory_info().rss for p in psutil.process_iter(["name", "cmdline"])
                       if p.info["name"] == "msedge.exe" and any("edge-test-" in a for a in (p.info["cmdline"] or []))) / 1e6
            f.write(f"{time.strftime('%H:%M:%S')},{moi.memory_info().rss / 1e6:.0f},{moi.cpu_percent() / psutil.cpu_count():.1f},{mo:.0f},{cpu:.1f},{edge:.0f},{len(m)}\n")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--heures", type=float, default=5)
    a.add_argument("--seulement")
    a.add_argument("--endurance-min", type=float, default=20)
    o = a.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    sc = dict(SCENARIOS)
    sc["endurance (2 spectateurs, réseau variable)"] = sc_endurance(o.endurance_min)
    if o.seulement:
        sc = {k: v for k, v in sc.items() if o.seulement in k}
    arret = threading.Event()
    threading.Thread(target=ressources, args=(arret, SORTIE / "ressources.csv", psutil.Process()), daemon=True).start()
    debut, fin, tour = time.time(), time.time() + o.heures * 3600, 0
    nav = outils.Navigateur()
    res = []
    with open(SORTIE / "journal.jsonl", "w", encoding="utf-8", buffering=1) as j:
        while time.time() < fin and (tour == 0 or not o.seulement):
            tour += 1
            for nom, f in sc.items():
                if time.time() >= fin and tour > 1:
                    break
                t = time.time(); r = {"tour": tour, "scenario": nom, "heure": time.strftime("%H:%M:%S")}
                try:
                    r.update(ok=True, mesures=f(nav))
                except Echec as e:
                    r.update(ok=False, erreur=str(e))
                except Exception as e:
                    r.update(ok=False, erreur=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-1500:])
                    nav.fermer(); nav = outils.Navigateur()          # navigateur neuf après un incident
                restes = [p.pid for p in psutil.process_iter(["name"]) if p.info["name"] in ("mediamtx.exe", "ps4-live-share.exe")]
                if restes:
                    r.update(ok=False, erreur=(r.get("erreur", "") + f" ; processus restés : {restes}").strip(" ;"))
                    for pid in restes:
                        try:
                            psutil.Process(pid).kill()
                        except psutil.Error:
                            pass
                r["duree_s"] = round(time.time() - t, 1)
                res.append(r); j.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"{r['heure']} tour {tour} {'OK   ' if r['ok'] else 'ECHEC'} {nom} ({r['duree_s']} s) {r.get('erreur', '')}", flush=True)
    nav.fermer(); arret.set()
    rapport(res, time.time() - debut)


def rapport(res, duree):
    L = [f"# Campagne de tests de l'application (simulation sur PC)\n", f"Durée réelle : {duree / 3600:.2f} h. Scénarios exécutés : {len(res)}, "
         f"réussis : {sum(r['ok'] for r in res)}, échoués : {sum(not r['ok'] for r in res)}.\n",
         "Simulation sur un seul PC (adresses 127.0.0.x, relais UDP qui imitent pertes, retard, gigue, débit limité et coupures). "
         "Ce n'est pas un essai entre deux vrais domiciles, ni avec une vraie PS4.\n", "| Scénario | Passages | Réussis | Détail (dernier passage) |", "|---|---|---|---|"]
    for nom in dict.fromkeys(r["scenario"] for r in res):
        x = [r for r in res if r["scenario"] == nom]
        dernier = x[-1].get("erreur") or json.dumps(x[-1].get("mesures", {}), ensure_ascii=False)[:300]
        L.append(f"| {nom} | {len(x)} | {sum(r['ok'] for r in x)} | {dernier} |")
    echecs = [r for r in res if not r["ok"]]
    if echecs:
        L += ["\n## Échecs\n"] + [f"- tour {r['tour']}, {r['heure']}, {r['scenario']} : {r['erreur']}" for r in echecs]
    (SORTIE / "rapport.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
