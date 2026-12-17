#!/usr/bin/env python3
"""PS4 Live Share — crée la VM Oracle « Always Free » par l'API, sans navigateur.

Un passage = un essai. Le script est fait pour être lancé toutes les 5 minutes
par une tâche planifiée Windows (voir installer-tache.ps1). À chaque passage :

  1. s'il existe déjà une instance « ps4-live-share » : affiche son IP et s'arrête ;
  2. sinon, prépare une seule fois le réseau gratuit (VCN, passerelle Internet,
     sous-réseau public, et les ports du projet dans la Security List) ;
  3. essaie VM.Standard.A1.Flex (1 OCPU, 6 Go), puis VM.Standard.E2.1.Micro ;
  4. en cas de succès : attend RUNNING, écrit l'IP publique dans un fichier sur le
     Bureau, affiche une alerte, et désactive la tâche planifiée.

Garde-fous « 0 € » :
  - seules ces deux formes Always Free sont autorisées, avec 1 OCPU et 6 Go au plus ;
  - disque de démarrage de 50 Go (l'offre gratuite en couvre 200) ;
  - refus de lancer s'il existe une autre instance active dans le compte ;
  - aucun appel de mise à niveau du compte, aucune ressource payante.

Identifiants : lus dans ~/.oci/config (format officiel Oracle, profil DEFAULT),
créés par l'utilisateur dans la console (Profil → Clés d'API). Rien n'est écrit
dans le dépôt, rien n'est affiché.

Codes de sortie : 0 = VM prête (ou déjà là) ; 2 = pas de place, réessayer plus tard ;
3 = trop de requêtes, réessayer plus tard ; 1 = erreur à corriger (config, droits...).
"""
from __future__ import annotations

import argparse
import base64
import configparser
import datetime as dt
import email.utils
import hashlib
import json
import os
import random
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
except ImportError:  # pragma: no cover
    sys.exit("Le module Python « cryptography » est requis : python -m pip install cryptography")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

NAME = "ps4-live-share"
VCN_NAME = f"{NAME}-vcn"
SUBNET_NAME = f"{NAME}-public"
IGW_NAME = f"{NAME}-igw"
BOOT_GB = 50
TASK_NAME = "PS4 Live Share - creer la VM Oracle"
RESERVED_IP_NAME = f"{NAME}-ip"
STATE_DIR = Path(os.environ.get("PLS_STATE_DIR") or Path.home() / ".ps4-live-share")
TEST_MODE = bool(os.environ.get("PLS_TEST"))  # tests : pas de fichier sur le Bureau, ni alerte, ni tâche modifiée

# Formes autorisées : uniquement celles de l'offre Always Free.
SHAPES = [
    {"shape": "VM.Standard.A1.Flex", "config": {"ocpus": 1, "memoryInGBs": 6}},
    {"shape": "VM.Standard.E2.1.Micro", "config": None},
]
ALLOWED = {s["shape"] for s in SHAPES}

# Ports du projet (identiques à cloud/open-firewall.sh et à docs/SERVEUR-LOUE.md §1.1), + SSH.
INGRESS = [("6", 22), ("6", 80), ("6", 443), ("17", 8890), ("17", 8189), ("6", 8189)]


class OciError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        STATE_DIR.mkdir(exist_ok=True)
        with open(STATE_DIR / "creer-vm.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Client minimal de l'API Oracle (signature HTTP « rsa-sha256 » documentée par Oracle)
# ---------------------------------------------------------------------------
class Oci:
    def __init__(self, cfg: dict, endpoint_override: str | None = None):
        for k in ("user", "fingerprint", "tenancy", "region", "key_file"):
            if not cfg.get(k):
                raise SystemExit(f"~/.oci/config : la clé « {k} » manque dans le profil.")
        self.tenancy = cfg["tenancy"]
        self.region = cfg["region"]
        self.key_id = f"{cfg['tenancy']}/{cfg['user']}/{cfg['fingerprint']}"
        key_path = Path(os.path.expanduser(cfg["key_file"]))
        pw = cfg.get("pass_phrase")
        try:
            self.key = serialization.load_pem_private_key(key_path.read_bytes(), pw.encode() if pw else None)
        except (OSError, ValueError, TypeError) as e:
            raise SystemExit(f"Clé privée d'API illisible ({key_path}) : {e}") from None
        self.override = endpoint_override

    def base(self, service: str) -> str:
        if self.override:
            return self.override.rstrip("/")
        return f"https://{service}.{self.region}.oraclecloud.com"

    def sign_headers(self, method: str, url: str, body: bytes | None) -> dict:
        u = urllib.parse.urlsplit(url)
        target = u.path + (f"?{u.query}" if u.query else "")
        headers = {"date": email.utils.formatdate(usegmt=True), "host": u.netloc}
        names = ["(request-target)", "host", "date"]
        if method in ("POST", "PUT", "PATCH"):
            body = body or b""
            headers["x-content-sha256"] = base64.b64encode(hashlib.sha256(body).digest()).decode()
            headers["content-type"] = "application/json"
            headers["content-length"] = str(len(body))
            names += ["x-content-sha256", "content-type", "content-length"]
        lines = []
        for n in names:
            lines.append(f"(request-target): {method.lower()} {target}" if n == "(request-target)" else f"{n}: {headers[n]}")
        sig = self.key.sign("\n".join(lines).encode(), padding.PKCS1v15(), hashes.SHA256())
        headers["authorization"] = (
            f'Signature version="1",keyId="{self.key_id}",algorithm="rsa-sha256",'
            f'headers="{" ".join(names)}",signature="{base64.b64encode(sig).decode()}"'
        )
        return headers

    def call(self, method: str, service: str, path: str, query: dict | None = None,
             body: dict | None = None, extra: dict | None = None):
        url = self.base(service) + path
        if query:
            url += "?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote)
        data = json.dumps(body).encode() if body is not None else None
        headers = self.sign_headers(method, url, data)
        headers.update(extra or {})
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                j = json.loads(raw)
                raise OciError(e.code, j.get("code", "?"), j.get("message", "")) from None
            except ValueError:
                raise OciError(e.code, "?", raw[:200].decode(errors="replace")) from None

    def list_all(self, service: str, path: str, query: dict) -> list:
        items, page = [], None
        while True:
            q = dict(query, **({"page": page} if page else {}))
            url = self.base(service) + path + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
            headers = self.sign_headers("GET", url, None)
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    items += json.loads(r.read() or b"[]")
                    page = r.headers.get("opc-next-page")
            except urllib.error.HTTPError as e:
                raw = e.read()
                try:
                    j = json.loads(raw)
                    raise OciError(e.code, j.get("code", "?"), j.get("message", "")) from None
                except ValueError:
                    raise OciError(e.code, "?", raw[:200].decode(errors="replace")) from None
            if not page:
                return items


# ---------------------------------------------------------------------------
def read_config(path: Path, profile: str) -> dict:
    if not path.exists():
        raise SystemExit(f"{path} introuvable. Crée d'abord la clé d'API (voir tools/oracle/LISEZMOI.md).")
    cp = configparser.ConfigParser()
    cp.read(path, encoding="utf-8")
    if profile not in cp:
        raise SystemExit(f"Profil [{profile}] absent de {path}.")
    return dict(cp[profile])


def wait_state(oci: Oci, path: str, want: str, timeout: int = 600) -> dict:
    t0 = time.time()
    while True:
        obj = oci.call("GET", "iaas", path)
        if obj.get("lifecycleState") == want:
            return obj
        if obj.get("lifecycleState") in ("TERMINATED", "TERMINATING", "FAILED"):
            raise OciError(0, "StateError", f"{path} est passé à {obj.get('lifecycleState')}")
        if time.time() - t0 > timeout:
            raise OciError(0, "Timeout", f"{path} pas {want} après {timeout} s")
        time.sleep(5)


def ensure_network(oci: Oci, comp: str) -> str:
    """Crée (une seule fois) le réseau gratuit et renvoie l'OCID du sous-réseau public."""
    vcns = [v for v in oci.list_all("iaas", "/20160918/vcns", {"compartmentId": comp, "displayName": VCN_NAME})
            if v["lifecycleState"] == "AVAILABLE"]
    if vcns:
        vcn = vcns[0]
    else:
        log("Réseau : création du VCN (gratuit)")
        vcn = oci.call("POST", "iaas", "/20160918/vcns", body={
            "compartmentId": comp, "cidrBlocks": ["10.0.0.0/16"], "displayName": VCN_NAME, "dnsLabel": "pls"})
        vcn = wait_state(oci, f"/20160918/vcns/{vcn['id']}", "AVAILABLE")

    igws = [g for g in oci.list_all("iaas", "/20160918/internetGateways",
                                    {"compartmentId": comp, "vcnId": vcn["id"]}) if g["lifecycleState"] == "AVAILABLE"]
    if igws:
        igw = igws[0]
    else:
        log("Réseau : création de la passerelle Internet")
        igw = oci.call("POST", "iaas", "/20160918/internetGateways", body={
            "compartmentId": comp, "vcnId": vcn["id"], "isEnabled": True, "displayName": IGW_NAME})
        igw = wait_state(oci, f"/20160918/internetGateways/{igw['id']}", "AVAILABLE")

    rt = oci.call("GET", "iaas", f"/20160918/routeTables/{vcn['defaultRouteTableId']}")
    if not any(r.get("networkEntityId") == igw["id"] for r in rt.get("routeRules", [])):
        log("Réseau : route par défaut vers Internet")
        oci.call("PUT", "iaas", f"/20160918/routeTables/{rt['id']}", body={"routeRules": [
            {"destination": "0.0.0.0/0", "destinationType": "CIDR_BLOCK", "networkEntityId": igw["id"]}]})

    sl_id = vcn["defaultSecurityListId"]
    sl = oci.call("GET", "iaas", f"/20160918/securityLists/{sl_id}")
    have = set()
    for r in sl.get("ingressSecurityRules", []):
        opts = r.get("tcpOptions") or r.get("udpOptions") or {}
        rng = opts.get("destinationPortRange") or {}
        if r.get("source") == "0.0.0.0/0" and rng.get("min") == rng.get("max"):
            have.add((r["protocol"], rng.get("min")))
    missing = [p for p in INGRESS if p not in have]
    if missing:
        log("Réseau : ouverture des ports " + ", ".join(f"{'tcp' if pr == '6' else 'udp'}/{po}" for pr, po in missing))
        rules = list(sl.get("ingressSecurityRules", []))
        for proto, port in missing:
            key = "tcpOptions" if proto == "6" else "udpOptions"
            rules.append({"source": "0.0.0.0/0", "protocol": proto, "isStateless": False,
                          key: {"destinationPortRange": {"min": port, "max": port}}})
        oci.call("PUT", "iaas", f"/20160918/securityLists/{sl_id}", body={"ingressSecurityRules": rules})

    subs = [s for s in oci.list_all("iaas", "/20160918/subnets", {"compartmentId": comp, "vcnId": vcn["id"]})
            if s["lifecycleState"] == "AVAILABLE" and s["displayName"] == SUBNET_NAME]
    if subs:
        return subs[0]["id"]
    log("Réseau : création du sous-réseau public")
    sub = oci.call("POST", "iaas", "/20160918/subnets", body={
        "compartmentId": comp, "vcnId": vcn["id"], "cidrBlock": "10.0.0.0/24", "displayName": SUBNET_NAME,
        "dnsLabel": "public", "prohibitPublicIpOnVnic": False,
        "routeTableId": vcn["defaultRouteTableId"], "securityListIds": [sl_id]})
    return wait_state(oci, f"/20160918/subnets/{sub['id']}", "AVAILABLE")["id"]


def find_image(oci: Oci, comp: str, shape: str) -> str:
    imgs = oci.list_all("iaas", "/20160918/images", {
        "compartmentId": comp, "operatingSystem": "Canonical Ubuntu", "operatingSystemVersion": "24.04",
        "shape": shape, "sortBy": "TIMECREATED", "sortOrder": "DESC", "lifecycleState": "AVAILABLE"})
    imgs = [i for i in imgs if "Minimal" not in i["displayName"]]
    if not imgs:
        raise OciError(0, "NoImage", f"aucune image Ubuntu 24.04 pour {shape}")
    return imgs[0]["id"]


def public_ip(oci: Oci, comp: str, inst_id: str) -> str | None:
    atts = oci.list_all("iaas", "/20160918/vnicAttachments", {"compartmentId": comp, "instanceId": inst_id})
    for a in atts:
        if a.get("lifecycleState") == "ATTACHED":
            vnic = oci.call("GET", "iaas", f"/20160918/vnics/{a['vnicId']}")
            if vnic.get("publicIp"):
                return vnic["publicIp"]
    return None


def primary_private_ip(oci: Oci, comp: str, inst_id: str) -> str | None:
    for a in oci.list_all("iaas", "/20160918/vnicAttachments", {"compartmentId": comp, "instanceId": inst_id}):
        if a.get("lifecycleState") == "ATTACHED":
            for p in oci.list_all("iaas", "/20160918/privateIps", {"vnicId": a["vnicId"]}):
                if p.get("isPrimary"):
                    return p["id"]
    return None


def wait_public_ip(oci: Oci, ip_id: str, want: str, timeout: int = 120) -> dict:
    t0 = time.time()
    while True:
        obj = oci.call("GET", "iaas", f"/20160918/publicIps/{ip_id}")
        if obj.get("lifecycleState") == want:
            return obj
        if time.time() - t0 > timeout:
            raise OciError(0, "Timeout", f"IP {ip_id[-12:]} pas {want} après {timeout} s")
        time.sleep(3)


def reserve_ip(oci: Oci, comp: str, inst_id: str) -> str | None:
    """Remplace l'IP publique éphémère par une IP réservée (gratuite tant qu'elle est attachée),
    pour que l'enregistrement DNS « stream » ne change jamais. En cas d'échec, garde
    (ou rétablit) une IP éphémère : la VM reste joignable."""
    pid = primary_private_ip(oci, comp, inst_id)
    if not pid:
        log("IP réservée : adresse privée principale introuvable, IP éphémère conservée.")
        return public_ip(oci, comp, inst_id)
    reserved = [r for r in oci.list_all("iaas", "/20160918/publicIps",
                                        {"scope": "REGION", "compartmentId": comp, "lifetime": "RESERVED"})
                if r.get("displayName") == RESERVED_IP_NAME and r.get("lifecycleState") not in ("TERMINATED", "TERMINATING")]
    if reserved and reserved[0].get("privateIpId") == pid and reserved[0].get("lifecycleState") == "ASSIGNED":
        return reserved[0]["ipAddress"]
    try:
        # 1) l'IP réservée est créée d'abord, sans attache : si ça échoue, rien n'a été retiré.
        rip = reserved[0] if reserved else oci.call("POST", "iaas", "/20160918/publicIps", body={
            "compartmentId": comp, "lifetime": "RESERVED", "displayName": RESERVED_IP_NAME})
        if not reserved:
            rip = wait_public_ip(oci, rip["id"], "AVAILABLE")
        # 2) retrait de l'IP éphémère actuelle, 3) attache de l'IP réservée.
        cur = None
        try:
            cur = oci.call("POST", "iaas", "/20160918/publicIps/actions/getByPrivateIpId", body={"privateIpId": pid})
        except OciError as e:
            if e.status != 404:
                raise
        if cur and cur.get("lifetime") == "EPHEMERAL":
            oci.call("DELETE", "iaas", f"/20160918/publicIps/{cur['id']}")
            t0 = time.time()
            while time.time() - t0 < 120:
                try:
                    oci.call("POST", "iaas", "/20160918/publicIps/actions/getByPrivateIpId", body={"privateIpId": pid})
                except OciError as e:
                    if e.status == 404:
                        break
                    raise
                time.sleep(3)
        oci.call("PUT", "iaas", f"/20160918/publicIps/{rip['id']}", body={"privateIpId": pid})
        rip = wait_public_ip(oci, rip["id"], "ASSIGNED")
        log(f"IP réservée attachée : {rip['ipAddress']}")
        return rip["ipAddress"]
    except OciError as e:
        log(f"IP réservée impossible ({e}) : on garde une IP éphémère.")
        if not public_ip(oci, comp, inst_id):
            try:
                oci.call("POST", "iaas", "/20160918/publicIps", body={
                    "compartmentId": comp, "lifetime": "EPHEMERAL", "privateIpId": pid})
                time.sleep(5)
            except OciError as e2:
                log(f"IP éphémère impossible à rétablir ({e2}) : voir la console.")
        return public_ip(oci, comp, inst_id)


def start_deploy(ip: str | None) -> None:
    """Lance tools/oracle/deployer.ps1 en arrière-plan : il installe le serveur sur la VM."""
    if not ip or TEST_MODE or os.name != "nt":
        return
    script = Path(__file__).with_name("deployer.ps1")
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Ip", ip]
    base = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    for flags in (base | 0x01000000, base):  # 0x01000000 = CREATE_BREAKAWAY_FROM_JOB (survit à la tâche)
        try:
            subprocess.Popen(cmd, creationflags=flags, close_fds=True)
            log(f"Installation du serveur lancée (journal : {STATE_DIR / 'deployer.log'})")
            return
        except OSError:
            continue
    log("Impossible de lancer deployer.ps1 : le lancer à la main.")


def notify(ip: str | None, shape: str) -> None:
    desktop = Path.home() / "Desktop"
    text = (f"VM Oracle « {NAME} » créée le {dt.datetime.now():%d/%m/%Y à %H:%M}.\n"
            f"Forme : {shape}\nIP publique : {ip or 'pas encore visible, voir la console'}\n\n"
            "L'installation du serveur a été lancée automatiquement (journal : "
            f"{STATE_DIR / 'deployer.log'}).\n"
            "Suite : docs/CHECKLIST-MISE-EN-LIGNE.md (DNS stream, vérification).\n")
    for d in ((STATE_DIR,) if TEST_MODE else (desktop, STATE_DIR)):
        try:
            (d / "VM-ORACLE-PRETE.txt").write_text(text, encoding="utf-8")
        except OSError:
            pass
    if os.name == "nt" and not TEST_MODE:
        subprocess.run(["schtasks", "/Change", "/TN", TASK_NAME, "/DISABLE"], capture_output=True)
        subprocess.run(["msg", os.environ.get("USERNAME", "*"), "/TIME:0",
                        f"PS4 Live Share : la VM Oracle est prête. IP {ip or '?'} (voir VM-ORACLE-PRETE.txt sur le Bureau)."],
                       capture_output=True)


def run(oci: Oci, ssh_key: str, dry_run: bool) -> int:
    comp = oci.tenancy
    instances = [i for i in oci.list_all("iaas", "/20160918/instances", {"compartmentId": comp})
                 if i["lifecycleState"] not in ("TERMINATED", "TERMINATING")]
    mine = [i for i in instances if i["displayName"] == NAME]
    if mine:
        inst = mine[0]
        ip = public_ip(oci, comp, inst["id"]) if inst["lifecycleState"] == "RUNNING" else None
        if inst["lifecycleState"] == "RUNNING" and not (STATE_DIR / "VM-ORACLE-PRETE.txt").exists():
            # Un passage précédent a créé la VM sans aller au bout (coupure, PC éteint…) : on termine.
            log(f"L'instance existe ({inst['shape']}) mais n'a pas été annoncée : fin de la mise en place.")
            ip = reserve_ip(oci, comp, inst["id"]) or ip
            notify(ip, inst["shape"])
            start_deploy(ip)
            return 0
        log(f"L'instance existe déjà ({inst['lifecycleState']}, {inst['shape']}), IP {ip or '?'}. Rien à faire.")
        return 0
    if instances:
        log("Refus : une autre instance active existe dans le compte "
            f"({', '.join(i['displayName'] + ' ' + i['shape'] for i in instances)}). "
            "Pour rester dans l'offre gratuite, vérifie la console avant de relancer.")
        return 1

    ads = oci.call("GET", "identity", "/20160918/availabilityDomains", {"compartmentId": comp})
    subnet = None if dry_run else ensure_network(oci, comp)

    busy = False
    for i, s in enumerate(SHAPES):
        assert s["shape"] in ALLOWED
        image = find_image(oci, comp, s["shape"])
        for ad in ads:
            body = {
                "availabilityDomain": ad["name"], "compartmentId": comp, "displayName": NAME,
                "shape": s["shape"],
                "sourceDetails": {"sourceType": "image", "imageId": image, "bootVolumeSizeInGBs": BOOT_GB},
                "createVnicDetails": {"subnetId": subnet, "assignPublicIp": True, "displayName": NAME},
                "metadata": {"ssh_authorized_keys": ssh_key},
            }
            if s["config"]:
                body["shapeConfig"] = s["config"]
            if dry_run:
                log(f"[essai à blanc] lancerait {s['shape']} dans {ad['name']} (image {image[-12:]})")
                continue
            log(f"Essai : {s['shape']} dans {ad['name']}")
            try:
                inst = oci.call("POST", "iaas", "/20160918/instances", body=body,
                                extra={"opc-retry-token": uuid.uuid4().hex})
            except OciError as e:
                if e.status == 429 or e.code == "TooManyRequests":
                    log("Oracle : trop de requêtes. On attendra le prochain passage.")
                    return 3
                if "capacity" in e.message.lower():
                    log(f"Pas de place pour {s['shape']} ({e.message.strip()})")
                    busy = True
                    continue
                raise
            log(f"Créée ! {inst['id'][-12:]}, attente de l'état RUNNING…")
            inst = wait_state(oci, f"/20160918/instances/{inst['id']}", "RUNNING", timeout=900)
            ip = None
            for _ in range(12):
                ip = public_ip(oci, comp, inst["id"])
                if ip:
                    break
                time.sleep(5)
            ip = reserve_ip(oci, comp, inst["id"]) or ip
            log(f"VM prête : {s['shape']}, IP publique {ip}")
            notify(ip, s["shape"])
            start_deploy(ip)
            return 0
        if i + 1 < len(SHAPES) and not dry_run:
            time.sleep(0 if TEST_MODE else 20)  # espace les appels pour éviter « Too many requests »
    return 2 if busy or not dry_run else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", default=str(Path.home() / ".oci" / "config"))
    ap.add_argument("--profile", default="DEFAULT")
    ap.add_argument("--ssh-key", default=str(Path.home() / ".ssh" / "id_ed25519.pub"))
    ap.add_argument("--essai-a-blanc", action="store_true",
                    help="vérifie la connexion, les images et les garde-fous sans rien créer")
    ap.add_argument("--attente-aleatoire", type=int, default=0,
                    help="attend 0 à N secondes avant de commencer (étale les passages)")
    a = ap.parse_args()

    lock = STATE_DIR / "creer-vm.lock"
    STATE_DIR.mkdir(exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < 1800:
        log("Un autre passage est en cours : on s'arrête.")
        return 3
    lock.write_text(str(os.getpid()))
    try:
        if a.attente_aleatoire:
            time.sleep(random.randint(0, a.attente_aleatoire))
        try:
            ssh_key = Path(a.ssh_key).read_text(encoding="utf-8").strip()
        except OSError as e:
            log(f"Clé SSH publique illisible ({a.ssh_key}) : {e}")
            return 1
        if not ssh_key.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-")):
            log(f"{a.ssh_key} ne ressemble pas à une clé SSH publique.")
            return 1
        oci = Oci(read_config(Path(a.config), a.profile), os.environ.get("PLS_OCI_ENDPOINT"))
        return run(oci, ssh_key, a.essai_a_blanc)
    except OciError as e:
        hint = {401: " (clé d'API, empreinte ou OCID incorrects ?)", 404: " (droits ou région ?)"}.get(e.status, "")
        log(f"Erreur Oracle {e}{hint}")
        return 3 if e.status in (429, 500, 502, 503) else 1
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log(f"Réseau indisponible : {e}")
        return 3
    except SystemExit as e:
        log(str(e.code))
        return 1
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
