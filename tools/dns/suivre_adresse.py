"""Fait suivre l'adresse de la box à un nom DNS chez Cloudflare. Sans --appliquer, rien n'est modifié.

  python tools/dns/suivre_adresse.py                        dit ce qui changerait
  python tools/dns/suivre_adresse.py --appliquer            met à jour la fiche A existante
  python tools/dns/suivre_adresse.py --appliquer --creer    la crée la première fois

Réglages hors dépôt, ~/.ps4-live-share/cloudflare.env : JETON (droit « DNS : modifier » sur la seule zone), ZONE (identifiant), NOM.
Choisir un NOM difficile à deviner et ne pas le publier : il donne l'adresse de la box. Une seule fiche A est touchée, jamais une autre."""
import argparse, ipaddress, json, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

REGLAGES, API = Path.home() / ".ps4-live-share/cloudflare.env", "https://api.cloudflare.com/client/v4"
INTERDITS = {"live", "stream", "www", "mail", "ftp", "boutique", "shop", "api"}      # noms d'un site ou d'un service : jamais ceux de la box


class Refus(Exception): pass


def lire(f):
    if not Path(f).exists(): raise Refus(f"Pas encore réglé : {f}")
    r = dict(l.strip().split("=", 1) for l in Path(f).read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    if not (r.get("JETON") and re.fullmatch(r"[0-9a-f]{32}", r.get("ZONE", "")) and re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", r.get("NOM", ""))): raise Refus("Réglages incomplets : JETON, ZONE et NOM.")
    if r["NOM"].count(".") < 2 or r["NOM"].split(".")[0] in INTERDITS: raise Refus(f"{r['NOM']} sert ou peut servir à un site : choisir un autre nom.")
    return r


def suivre(r, adresse, appliquer=False, creer=False, api=API):
    """Rend la phrase à afficher. Lève Refus si quelque chose n'est pas sûr."""
    try: ip = ipaddress.IPv4Address(adresse or "")
    except ValueError: raise Refus("Adresse de la box introuvable.") from None
    if ip.is_loopback or ip.is_link_local or any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")): raise Refus("Ce n'est pas une adresse publique.")

    def demander(methode, chemin, corps=None):
        q = urllib.request.Request(f"{api}/zones/{r['ZONE']}/dns_records{chemin}", json.dumps(corps).encode() if corps else None, {"Authorization": "Bearer " + r["JETON"], "Content-Type": "application/json"}, method=methode)
        try: o = json.load(urllib.request.urlopen(q, timeout=10))
        except urllib.error.HTTPError as e: raise Refus("Cloudflare refuse le jeton." if e.code in (401, 403) else f"Cloudflare a répondu {e.code}.") from None
        except (OSError, ValueError): raise Refus("Cloudflare injoignable.") from None
        if not o.get("success"): raise Refus("Cloudflare a refusé la demande.")
        return o["result"]

    fiches = [f for f in demander("GET", "?name=" + urllib.parse.quote(r["NOM"])) if f["name"] == r["NOM"]]; neuf = {"type": "A", "name": r["NOM"], "content": str(ip), "ttl": 60, "proxied": False}
    if len(fiches) > 1 or any(f["type"] != "A" for f in fiches): raise Refus("Ce nom a déjà une autre fiche : rien n'est touché.")
    if fiches and fiches[0]["content"] == str(ip) and not fiches[0].get("proxied"): return "Le nom suit déjà la bonne adresse."
    if not fiches and not creer: raise Refus("Ce nom n'existe pas encore. La première fois : --appliquer --creer")
    if not appliquer: return "Le nom doit être mis à jour. Rien n'est fait sans --appliquer."
    demander("PATCH", "/" + fiches[0]["id"], neuf) if fiches else demander("POST", "", neuf)
    return "Le nom suit maintenant la nouvelle adresse."


def main(a=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--appliquer", action="store_true"); p.add_argument("--creer", action="store_true")
    p.add_argument("--reglages", default=REGLAGES); p.add_argument("--adresse", help=argparse.SUPPRESS); p.add_argument("--api", default=API, help=argparse.SUPPRESS); o = p.parse_args(a)
    try:
        r = lire(o.reglages)
        if not o.adresse: sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hebergement/maison")); import regarder
        print(suivre(r, o.adresse or regarder.adresse_publique(), o.appliquer, o.creer, o.api)); return 0
    except Refus as e: print(e); return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); sys.exit(main())
