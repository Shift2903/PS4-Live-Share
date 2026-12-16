"""Diagnostic réseau gratuit pour PS4 Live Share (Windows, Python seul, rien à installer, lecture seule).

  python tools/reseau/wifi.py surveiller [--minutes 30] [--console IP]
      Ping la box et Internet 5 fois par seconde, relève le Wi-Fi du PC, montre chaque trou en direct.
      La console n'est contactée (simple ping) que si --console est donné. Ctrl+C arrête et résume.
  python tools/reseau/wifi.py comparer <dossier du relevé> <images.csv du direct>
      Dit, pour chaque gel de la vidéo, quelle liaison manquait à ce moment.
  python tools/reseau/wifi.py canaux
      Compte les réseaux voisins par canal (la PS4 Fat n'utilise que le 2,4 GHz).

Ni le nom ni l'adresse du Wi-Fi ne sont enregistrés. Code de sortie : 0 sans trou, 1 sinon.
"""
import argparse, csv, ctypes, re, socket, statistics, struct, subprocess, sys, threading, time
from pathlib import Path

PAS, LENT_MS, TROU_S, GEL_S, MARGE_S = 0.2, 500, 0.9, 0.5, 1.5
NOMS = dict(box="PC vers box", internet="PC vers Internet", console="PC vers console")
CAUSES = {"wifi-pc": "Wi-Fi du PC (la box ne répondait plus)", "wifi-console": "Wi-Fi de la console (la box répondait)",
          "internet": "Internet (la box répondait)", "autre": "autre : émetteur, PBS ou serveur (toutes les liaisons répondaient)"}


# ---------------------------------------------------------------- calculs (testés par tests/reseau/test_wifi.py)
def lire_netsh(txt):
    """État du Wi-Fi d'après « netsh wlan show interfaces », Windows en français ou en anglais."""
    def v(motif):
        m = re.search(rf"^\s*(?:{motif})[^:\n]*:\s*(\S+)", txt, re.M | re.I)
        return m and m.group(1)
    nombre = lambda s: float(s.replace(",", ".").rstrip("%")) if s else None
    entier = lambda s: None if nombre(s) is None else int(nombre(s))
    return dict(signal=entier(v("Signal")), canal=entier(v("Canal|Channel")), radio=v("Type de radio|Radio type"),
                reception=nombre(v("R.{1,2}ception|Receive rate")), emission=nombre(v("Transmission|Transmit rate")))


def trous(pings, fin, mini=TROU_S):
    """[(début, fin)] des périodes sans réponse, ou avec une réponse au-delà de LENT_MS, d'au moins mini secondes."""
    out, d = [], None
    for t, ms in [*pings, (fin, 0)]:
        mal = ms < 0 or ms > LENT_MS
        if mal and d is None: d = t
        if not mal and d is not None:
            if t - d >= mini: out.append((d, t))
            d = None
    return out


def cause(gel, mesures):
    """Liaison en défaut pendant un gel (début, fin). La box d'abord : si elle manque, tout manque."""
    a, b = gel[0] - MARGE_S, gel[1] + MARGE_S
    def manque(nom):
        p = [x for x in mesures.get(nom, ()) if a - 5 <= x[0] <= b + 5]
        return any(x < b and a < y for x, y in trous(p, p[-1][0] + PAS, 0.6)) if p else None
    if manque("box") is None: return "non mesuré"
    if manque("box"): return "wifi-pc"
    if manque("console"): return "wifi-console"
    if manque("internet"): return "internet"
    return "autre" if manque("console") is not None else "autre (console non suivie)"


def gels(images_csv, mini=GEL_S):
    """Trous d'arrivée des images. Colonnes d'images.csv : segment, heure Unix, temps vidéo, taille."""
    out, avant = [], None
    with open(images_csv, encoding="utf-8") as f:
        for l in csv.reader(f):
            t = float(l[1])
            if avant is not None and t - avant >= mini: out.append((avant, t))
            avant = t
    return out


def encombrement(n):
    """({1, 6, 11: gêne}, canal le plus libre ou None). n : canal -> signaux vus. En 2,4 GHz un réseau déborde
    sur 4 canaux de chaque côté ; seuls 1, 6 et 11 ne se gênent pas entre eux."""
    v = {k: s for k, s in n.items() if k <= 14}
    g = {c: sum(x * (5 - abs(c - k)) / 5 for k, s in v.items() if abs(c - k) < 5 for x in s) for c in (1, 6, 11)}
    return g, min(g, key=g.get) if v else None


# ---------------------------------------------------------------- mesures
def commande(*a):
    return subprocess.run(a, capture_output=True, creationflags=0x08000000).stdout.decode("oem", "replace")


def adresse_box():
    r = commande("powershell", "-NoProfile", "-Command",
                 "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).NextHop").strip()
    if not re.fullmatch(r"[\d.]+", r): sys.exit("Box introuvable : le PC est-il connecté ?")
    return r


class Ping(threading.Thread):
    def __init__(self, nom, ip, arret, noter):
        super().__init__(daemon=True); self.nom, self.ip, self.arret, self.noter, self.r = nom, ip, arret, noter, []
    def run(self):
        d = ctypes.WinDLL("iphlpapi"); d.IcmpCreateFile.restype = ctypes.c_void_p
        d.IcmpSendEcho.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint16] + [ctypes.c_void_p] * 2 + [ctypes.c_uint32] * 2
        h, a, buf = d.IcmpCreateFile(), struct.unpack("<I", socket.inet_aton(self.ip))[0], ctypes.create_string_buffer(256)
        depuis = None
        while not self.arret.is_set():
            t = time.time()
            ok = d.IcmpSendEcho(h, a, b"x" * 32, 32, None, buf, 256, 1000) and struct.unpack_from("<I", buf, 4)[0] == 0
            ms = struct.unpack_from("<I", buf, 8)[0] if ok else -1
            self.r.append((t, ms)); self.noter(self.nom, t, ms)
            if 0 <= ms <= LENT_MS:
                if depuis and t - depuis >= TROU_S: print(f"{heure(depuis)}  {NOMS[self.nom]:17} trou de {t - depuis:.1f} s", flush=True)
                depuis = None
            elif depuis is None: depuis = t
            self.arret.wait(max(0.01, t + PAS - time.time()))


heure = lambda t: time.strftime("%H:%M:%S", time.localtime(t))


def surveiller(o):
    dossier = Path(o.sortie or Path.home() / ".ps4-live-share/diagnostic" / time.strftime("%Y-%m-%d_%Hh%M")); dossier.mkdir(parents=True, exist_ok=True)
    cibles = dict(box=adresse_box(), internet="1.0.0.1"); cibles.update({"console": o.console} if o.console else {})   # pas 1.1.1.1 : la box y répond elle-même
    arret, verrou, etats = threading.Event(), threading.Lock(), []
    fp, fw = open(dossier / "pings.csv", "w", encoding="utf-8", buffering=1), open(dossier / "wifi.csv", "w", encoding="utf-8", buffering=1)
    fp.write("heure_unix,cible,ms\n"); fw.write("heure_unix,signal_pct,canal,radio,reception_mbps,emission_mbps\n")
    def noter(nom, t, ms):
        with verrou: fp.write(f"{t:.2f},{nom},{ms}\n")
    print(f"Relevé de {o.minutes:g} min : {', '.join(NOMS[c] for c in cibles)}. Ctrl+C pour arrêter.\nDossier : {dossier}", flush=True)
    fils = [Ping(n, ip, arret, noter) for n, ip in cibles.items()]; [f.start() for f in fils]; fin = time.time() + o.minutes * 60
    try:
        while time.time() < fin:
            e = lire_netsh(commande("netsh", "wlan", "show", "interfaces")); t = time.time(); etats.append(e)
            fw.write(",".join([f"{t:.2f}", *("" if e[k] is None else str(e[k]) for k in ("signal", "canal", "radio", "reception", "emission"))]) + "\n")
            arret.wait(min(2, max(0.01, fin - t)))
    except KeyboardInterrupt: print("Arrêt demandé.")
    arret.set(); [f.join(3) for f in fils]; fp.close(); fw.close()
    L, total = [], 0
    for f in fils:
        v, g = sorted(ms for _, ms in f.r if ms >= 0), trous(f.r, time.time()); total += len(g)
        if not v: L.append(f"{NOMS[f.nom]:17} aucune réponse (éteint, ou pings bloqués)"); continue
        L.append(f"{NOMS[f.nom]:17} {len(f.r)} pings, perdus {100 * (len(f.r) - len(v)) / len(f.r):.1f} %, habituel {statistics.median(v):.0f} ms, "
                 f"99 % sous {v[int(len(v) * .99)]} ms ; trous : {len(g)}" + (f", le pire {max(b - a for a, b in g):.1f} s" if g else ""))
        L += [f"    {heure(a)}  {b - a:.1f} s" for a, b in g[:30]]
    s = [e["signal"] for e in etats if e["signal"] is not None]
    L.append(f"Wi-Fi du PC       signal de {min(s)} à {max(s)} % (moyenne {statistics.mean(s):.0f} %), canal {'/'.join(sorted({str(e['canal']) for e in etats if e['canal']}))}"
             if s else "Wi-Fi du PC       non connecté en Wi-Fi")
    if "console" in cibles:
        b, c = trous(fils[0].r, time.time()), trous(fils[-1].r, time.time())
        n = sum(any(x < d + 1 and a < y + 1 for x, y in b) for a, d in c); L.append(f"Trous de la console : {len(c)}, dont {n} en même temps que la box (Wi-Fi du PC) et {len(c) - n} propres à la console")
    (dossier / "resume.txt").write_text("\n".join(L) + "\n", encoding="utf-8"); print("\n" + "\n".join(L)); return 1 if total else 0


def comparer(o):
    M = {}
    with open(Path(o.releve) / "pings.csv", encoding="utf-8") as f:
        for l in csv.DictReader(f): M.setdefault(l["cible"], []).append((float(l["heure_unix"]), int(l["ms"])))
    G = gels(o.images); n = {}
    for g in G:
        c = cause(g, M); n.setdefault(c, []).append(g[1] - g[0]); print(f"{heure(g[0])}  gel de {g[1] - g[0]:.1f} s  {CAUSES.get(c, c)}")
    print("\nBilan :" if G else "Aucun gel de la vidéo.")
    for c, d in sorted(n.items(), key=lambda x: -sum(x[1])): print(f"  {len(d)} gel(s), {sum(d):.1f} s : {CAUSES.get(c, c)}")
    # Temps de réponse pendant les gels et en dehors : une liaison qui ralentit sans se couper se voit ici.
    for nom, p in M.items():
        dans = [ms for t, ms in p if ms >= 0 and any(a - 1 <= t <= b + 1 for a, b in G)]; hors = [ms for t, ms in p if ms >= 0 and not any(a - 1 <= t <= b + 1 for a, b in G)]
        if dans and hors: print(f"  {NOMS[nom]:17} habituel {statistics.median(hors):.0f} ms hors gel, {statistics.median(dans):.0f} ms pendant un gel")
    return 1 if G else 0


def scanner():
    """Demande à Windows de rechercher les réseaux voisins (4 s). À éviter pendant un direct : le Wi-Fi du PC hésite un instant."""
    w = ctypes.WinDLL("wlanapi"); h, v, l = ctypes.c_void_p(), ctypes.c_uint32(), ctypes.POINTER(ctypes.c_ubyte)()
    if w.WlanOpenHandle(2, None, ctypes.byref(v), ctypes.byref(h)): return
    if not w.WlanEnumInterfaces(h, None, ctypes.byref(l)):
        for k in range(struct.unpack("<I", bytes(l[0:4]))[0]):      # liste : 8 octets, puis 532 par interface (GUID en tête)
            w.WlanScan(h, (ctypes.c_ubyte * 16)(*l[8 + 532 * k:24 + 532 * k]), None, None, None)
        time.sleep(4); w.WlanFreeMemory(l)
    w.WlanCloseHandle(h, None)


def canaux(_):
    scanner(); n = {}
    for bloc in re.split(r"\n(?=\s*BSSID \d+)", commande("netsh", "wlan", "show", "networks", "mode=bssid"))[1:]:
        e = lire_netsh(bloc)
        if e["canal"]: n.setdefault(e["canal"], []).append(e["signal"] or 0)
    for c in sorted(n): print(f"  canal {c:3} ({'2,4' if c <= 14 else '5'} GHz) : {len(n[c])} réseau(x), le plus fort à {max(n[c])} %")
    g, libre = encombrement(n)
    if libre is None: print("  Aucun réseau 2,4 GHz vu : impossible de conseiller un canal. Ouvrez la liste des Wi-Fi de Windows, puis relancez."); return 1
    print("  Encombrement vu du PC en 2,4 GHz (votre box comprise) : " + ", ".join(f"canal {c} = {x:.0f}" for c, x in g.items()) + f". Le plus libre : {libre}.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(required=True)
    a = s.add_parser("surveiller"); a.add_argument("--minutes", type=float, default=30); a.add_argument("--console"); a.add_argument("--sortie"); a.set_defaults(f=surveiller)
    a = s.add_parser("comparer"); a.add_argument("releve"); a.add_argument("images"); a.set_defaults(f=comparer)
    a = s.add_parser("canaux"); a.set_defaults(f=canaux)
    o = p.parse_args(); sys.exit(o.f(o))
