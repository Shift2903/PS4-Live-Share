#!/usr/bin/env python3
"""Tests de tools/oracle/creer_vm.py contre un faux serveur Oracle local.

Le faux serveur vérifie la signature de CHAQUE requête avec la clé publique de test
(même chaîne signée que l'API Oracle), puis rejoue des scénarios réels :
pas de place pour A1, succès sur E2, trop de requêtes, instance déjà présente,
autre instance active, essai à blanc. Aucun appel à Oracle, aucune vraie clé.

Usage : python tests/oracle/test_creer_vm.py   (code de sortie = nombre d'échecs)
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "oracle" / "creer_vm.py"
TENANCY = "ocid1.tenancy.oc1..test"

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUB = KEY.public_key()


class World:
    def __init__(self, scenario: dict):
        self.s = scenario
        self.instances: list[dict] = list(scenario.get("instances", []))
        self.vcns: list[dict] = []
        self.igws: list[dict] = []
        self.subnets: list[dict] = []
        self.rt = {"id": "rt1", "routeRules": []}
        self.sl = {"id": "sl1", "ingressSecurityRules": [
            {"source": "0.0.0.0/0", "protocol": "6", "tcpOptions": {"destinationPortRange": {"min": 22, "max": 22}}},
            {"source": "0.0.0.0/0", "protocol": "1", "icmpOptions": {"type": 3, "code": 4}}]}
        self.launches: list[dict] = []
        self.public_ips: dict[str, dict] = {}
        if any(i.get("id") == "inst1" for i in self.instances):  # VM existante : IP éphémère déjà là
            self.public_ips["eph1"] = {"id": "eph1", "ipAddress": "203.0.113.7", "lifetime": "EPHEMERAL",
                                       "privateIpId": "pip1", "lifecycleState": "ASSIGNED"}
        self.bad_sig = 0
        self.calls: list[str] = []


def make_handler(world: World):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def verify(self, body: bytes) -> bool:
            auth = self.headers.get("authorization", "")
            parts = dict(p.split("=", 1) for p in auth[len("Signature "):].split(","))
            parts = {k: v.strip('"') for k, v in parts.items()}
            if parts.get("keyId") != f"{TENANCY}/ocid1.user.oc1..test/aa:bb" or parts.get("algorithm") != "rsa-sha256":
                return False
            lines = []
            for n in parts["headers"].split():
                if n == "(request-target)":
                    lines.append(f"(request-target): {self.command.lower()} {self.path}")
                else:
                    lines.append(f"{n}: {self.headers.get(n)}")
            if self.command in ("POST", "PUT"):
                if self.headers.get("x-content-sha256") != base64.b64encode(hashlib.sha256(body).digest()).decode():
                    return False
                if not {"x-content-sha256", "content-type", "content-length"} <= set(parts["headers"].split()):
                    return False
            try:
                PUB.verify(base64.b64decode(parts["signature"]), "\n".join(lines).encode(),
                           padding.PKCS1v15(), hashes.SHA256())
                return True
            except Exception:
                return False

        def send(self, code: int, obj, headers: dict | None = None):
            raw = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def route(self, body: bytes):
            u = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            p, m = u.path, self.command
            world.calls.append(f"{m} {p}")
            data = json.loads(body) if body else None
            if not self.verify(body):
                world.bad_sig += 1
                return self.send(401, {"code": "NotAuthenticated", "message": "bad signature"})
            if m == "GET" and p == "/20160918/instances":
                return self.send(200, world.instances)
            if m == "GET" and p == "/20160918/availabilityDomains":
                return self.send(200, [{"name": "jRsS:EU-PARIS-1-AD-1"}])
            if m == "GET" and p == "/20160918/vcns":
                return self.send(200, world.vcns)
            if m == "POST" and p == "/20160918/vcns":
                v = {"id": "vcn1", "lifecycleState": "AVAILABLE", "displayName": data["displayName"],
                     "defaultRouteTableId": "rt1", "defaultSecurityListId": "sl1"}
                world.vcns.append(v)
                return self.send(200, v)
            if m == "GET" and p == "/20160918/vcns/vcn1":
                return self.send(200, world.vcns[0])
            if m == "GET" and p == "/20160918/internetGateways":
                return self.send(200, world.igws)
            if m == "POST" and p == "/20160918/internetGateways":
                g = {"id": "igw1", "lifecycleState": "AVAILABLE"}
                world.igws.append(g)
                return self.send(200, g)
            if m == "GET" and p == "/20160918/internetGateways/igw1":
                return self.send(200, world.igws[0])
            if p == "/20160918/routeTables/rt1":
                if m == "PUT":
                    world.rt["routeRules"] = data["routeRules"]
                return self.send(200, world.rt)
            if p == "/20160918/securityLists/sl1":
                if m == "PUT":
                    world.sl["ingressSecurityRules"] = data["ingressSecurityRules"]
                return self.send(200, world.sl)
            if m == "GET" and p == "/20160918/subnets":
                return self.send(200, world.subnets)
            if m == "POST" and p == "/20160918/subnets":
                sn = {"id": "sub1", "lifecycleState": "AVAILABLE", "displayName": data["displayName"]}
                world.subnets.append(sn)
                return self.send(200, sn)
            if m == "GET" and p == "/20160918/subnets/sub1":
                return self.send(200, world.subnets[0])
            if m == "GET" and p == "/20160918/images":
                arch = "aarch64" if "A1" in q["shape"] else "x86"
                return self.send(200, [
                    {"id": f"img-{arch}-minimal", "displayName": f"Canonical-Ubuntu-24.04-Minimal-{arch}"},
                    {"id": f"img-{arch}", "displayName": f"Canonical-Ubuntu-24.04-{arch}"}])
            if m == "POST" and p == "/20160918/instances":
                world.launches.append(data)
                outcome = world.s["launch"].get(data["shape"], "capacity")
                if outcome == "capacity":
                    return self.send(500, {"code": "InternalError", "message": "Out of host capacity."})
                if outcome == "429":
                    return self.send(429, {"code": "TooManyRequests", "message": "Too many requests for the tenant"})
                inst = {"id": "inst1", "displayName": data["displayName"], "shape": data["shape"],
                        "lifecycleState": "RUNNING"}
                world.instances.append(inst)
                world.public_ips["eph1"] = {"id": "eph1", "ipAddress": "203.0.113.7", "lifetime": "EPHEMERAL",
                                            "privateIpId": "pip1", "lifecycleState": "ASSIGNED"}
                return self.send(200, dict(inst, lifecycleState="PROVISIONING"))
            if m == "GET" and p == "/20160918/instances/inst1":
                return self.send(200, world.instances[-1])
            if m == "GET" and p == "/20160918/vnicAttachments":
                return self.send(200, [{"vnicId": "vnic1", "lifecycleState": "ATTACHED"}])
            if m == "GET" and p == "/20160918/vnics/vnic1":
                on = [x for x in world.public_ips.values() if x.get("privateIpId") == "pip1"]
                return self.send(200, {"publicIp": on[0]["ipAddress"]} if on else {})
            if m == "GET" and p == "/20160918/privateIps":
                return self.send(200, [{"id": "pip0", "isPrimary": False}, {"id": "pip1", "isPrimary": True}])
            if m == "GET" and p == "/20160918/publicIps":
                return self.send(200, [x for x in world.public_ips.values() if x["lifetime"] == q.get("lifetime")])
            if m == "POST" and p == "/20160918/publicIps":
                if data["lifetime"] == "RESERVED":
                    if world.s.get("reserved_fail"):
                        return self.send(400, {"code": "LimitExceeded", "message": "reserved IP limit"})
                    x = {"id": "res1", "ipAddress": "198.51.100.9", "lifetime": "RESERVED",
                         "displayName": data.get("displayName"), "lifecycleState": "AVAILABLE"}
                else:
                    x = {"id": "eph2", "ipAddress": "203.0.113.8", "lifetime": "EPHEMERAL",
                         "privateIpId": data["privateIpId"], "lifecycleState": "ASSIGNED"}
                world.public_ips[x["id"]] = x
                return self.send(200, x)
            if m == "POST" and p == "/20160918/publicIps/actions/getByPrivateIpId":
                on = [x for x in world.public_ips.values() if x.get("privateIpId") == data["privateIpId"]]
                return self.send(200, on[0]) if on else self.send(404, {"code": "NotFound", "message": "none"})
            if p.startswith("/20160918/publicIps/"):
                x = world.public_ips.get(p.rsplit("/", 1)[1])
                if not x:
                    return self.send(404, {"code": "NotFound", "message": p})
                if m == "DELETE":
                    del world.public_ips[x["id"]]
                    self.send_response(204); self.end_headers(); return
                if m == "PUT":
                    if any(o.get("privateIpId") == data["privateIpId"] for o in world.public_ips.values() if o is not x):
                        return self.send(409, {"code": "Conflict", "message": "private IP already has a public IP"})
                    x.update(privateIpId=data["privateIpId"], lifecycleState="ASSIGNED")
                return self.send(200, x)
            return self.send(404, {"code": "NotFound", "message": f"{m} {p}"})

        def do_GET(self):
            self.route(b"")

        def do_POST(self):
            self.route(self.rfile.read(int(self.headers.get("content-length", 0))))

        do_PUT = do_POST

        def do_DELETE(self):
            self.route(b"")

    return H


fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  [OK]     " if cond else "  [ECHEC]  ") + msg)
    if not cond:
        fails += 1


def run(scenario: dict, *args: str, notified: bool = False):
    world = World(scenario)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(world))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "key.pem").write_bytes(KEY.private_bytes(serialization.Encoding.PEM,
                                                        serialization.PrivateFormat.PKCS8,
                                                        serialization.NoEncryption()))
        (tmp / "config").write_text(
            f"[DEFAULT]\nuser=ocid1.user.oc1..test\nfingerprint=aa:bb\ntenancy={TENANCY}\n"
            f"region=eu-paris-1\nkey_file={tmp / 'key.pem'}\n", encoding="utf-8")
        (tmp / "id.pub").write_text("ssh-ed25519 AAAATEST test\n", encoding="utf-8")
        if notified:
            (tmp / "state").mkdir()
            (tmp / "state" / "VM-ORACLE-PRETE.txt").write_text("déjà annoncée", encoding="utf-8")
        env = dict(os.environ, PLS_OCI_ENDPOINT=f"http://127.0.0.1:{srv.server_port}",
                   PLS_STATE_DIR=str(tmp / "state"), PLS_TEST="1")
        r = subprocess.run([sys.executable, str(SCRIPT), "--config", str(tmp / "config"),
                            "--ssh-key", str(tmp / "id.pub"), *args],
                           env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
        ready = (tmp / "state" / "VM-ORACLE-PRETE.txt")
        ready_text = ready.read_text(encoding="utf-8") if ready.exists() else ""
    srv.shutdown()
    return r, world, ready_text


print("1. Pas de place pour A1, succès sur E2.1.Micro")
r, w, ready = run({"launch": {"VM.Standard.A1.Flex": "capacity", "VM.Standard.E2.1.Micro": "ok"}})
check(r.returncode == 0, f"code de sortie 0 (obtenu {r.returncode})")
check(w.bad_sig == 0, "toutes les signatures sont valides")
check([l["shape"] for l in w.launches] == ["VM.Standard.A1.Flex", "VM.Standard.E2.1.Micro"], "A1 essayée, puis E2")
a1 = w.launches[0]
check(a1.get("shapeConfig") == {"ocpus": 1, "memoryInGBs": 6}, "A1 : 1 OCPU et 6 Go")
check("shapeConfig" not in w.launches[1], "E2 : pas de shapeConfig")
check(all(l["sourceDetails"]["bootVolumeSizeInGBs"] == 50 for l in w.launches), "disque de 50 Go")
check(a1["sourceDetails"]["imageId"] == "img-aarch64" and w.launches[1]["sourceDetails"]["imageId"] == "img-x86",
      "image Ubuntu 24.04 complète (pas Minimal), bonne architecture")
check(all(l["createVnicDetails"]["assignPublicIp"] and l["metadata"]["ssh_authorized_keys"] == "ssh-ed25519 AAAATEST test"
          for l in w.launches), "IP publique demandée, clé SSH transmise")
ports = {(r_["protocol"], (r_.get("tcpOptions") or r_.get("udpOptions") or {}).get("destinationPortRange", {}).get("min"))
         for r_ in w.sl["ingressSecurityRules"]}
check({("6", 22), ("6", 80), ("6", 443), ("17", 8890), ("17", 8189), ("6", 8189)} <= ports,
      "Security List : 22, 80, 443, 8890/udp, 8189/udp+tcp")
check(len(w.sl["ingressSecurityRules"]) == 7, "règles existantes conservées, pas de doublon pour 22")
check(w.rt["routeRules"][0]["networkEntityId"] == "igw1", "route 0.0.0.0/0 vers la passerelle Internet")
check("198.51.100.9" in ready, "IP RÉSERVÉE écrite dans VM-ORACLE-PRETE.txt")
check(set(w.public_ips) == {"res1"} and w.public_ips["res1"]["privateIpId"] == "pip1"
      and w.public_ips["res1"]["lifetime"] == "RESERVED", "IP éphémère retirée, IP réservée attachée à l'adresse principale")

print("2. Pas de place nulle part")
r, w, ready = run({"launch": {}})
check(r.returncode == 2, f"code 2 = réessayer plus tard (obtenu {r.returncode})")
check(len(w.launches) == 2 and not ready, "2 essais, rien d'annoncé")

print("3. Oracle répond « Too many requests »")
r, w, _ = run({"launch": {"VM.Standard.A1.Flex": "429"}})
check(r.returncode == 3, f"code 3 (obtenu {r.returncode})")
check(len(w.launches) == 1, "s'arrête au premier refus, n'insiste pas")

print("4. L'instance existe déjà et a été annoncée")
r, w, ready = run({"launch": {}, "instances": [
    {"id": "inst1", "displayName": "ps4-live-share", "shape": "VM.Standard.A1.Flex", "lifecycleState": "RUNNING"}]},
    notified=True)
check(r.returncode == 0 and not w.launches, "aucune création, code 0")
check(not any(c.startswith(("POST", "PUT")) for c in w.calls), "aucune modification (ni réseau ni instance)")

print("4 bis. L'instance existe mais un passage a été interrompu avant la fin")
r, w, ready = run({"launch": {}, "instances": [
    {"id": "inst1", "displayName": "ps4-live-share", "shape": "VM.Standard.A1.Flex", "lifecycleState": "RUNNING"}]})
check(r.returncode == 0 and not w.launches, "aucune nouvelle VM")
check("198.51.100.9" in ready and w.public_ips.get("res1", {}).get("lifecycleState") == "ASSIGNED",
      "la mise en place est terminée : IP réservée attachée et annoncée")

print("4 ter. IP réservée refusée par Oracle")
r, w, ready = run({"launch": {"VM.Standard.A1.Flex": "ok"}, "reserved_fail": True})
check(r.returncode == 0 and "203.0.113.7" in ready, "VM annoncée avec son IP éphémère, intacte")
check(list(w.public_ips) == ["eph1"], "rien n'a été retiré")

print("5. Une autre instance active existe")
r, w, _ = run({"launch": {"VM.Standard.E2.1.Micro": "ok"}, "instances": [
    {"id": "x", "displayName": "autre", "shape": "VM.Standard.E2.1.Micro", "lifecycleState": "RUNNING"}]})
check(r.returncode == 1 and not w.launches, "refus de lancer (garde-fou 0 €), code 1")

print("6. Essai à blanc")
r, w, _ = run({"launch": {"VM.Standard.E2.1.Micro": "ok"}}, "--essai-a-blanc")
check(r.returncode == 0 and not w.launches, "rien n'est créé")
check(not any(c.startswith(("POST", "PUT")) for c in w.calls), "aucune écriture côté Oracle")

print("7. Instance terminée portant le même nom")
r, w, _ = run({"launch": {"VM.Standard.A1.Flex": "ok"}, "instances": [
    {"id": "old", "displayName": "ps4-live-share", "shape": "VM.Standard.A1.Flex", "lifecycleState": "TERMINATED"}]})
check(r.returncode == 0 and len(w.launches) == 1, "ignorée : une nouvelle VM est créée")

print()
print("Résultat : aucun échec." if fails == 0 else f"Résultat : {fails} échec(s).")
sys.exit(fails)
