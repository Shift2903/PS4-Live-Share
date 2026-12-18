"""Petits services de Windows : processus liés, veille, ports, adresses. Aucun réglage de Windows n'est modifié."""
import ctypes
import ipaddress
import re
import socket
import sys
import urllib.request

SANS_FENETRE = 0x08000000      # CREATE_NO_WINDOW


def lier(processus):
    """Windows arrête le processus avec nous, même si l'application est tuée d'un coup. Garder l'objet rendu."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    tache = ctypes.c_void_p(k.CreateJobObjectW(None, None))
    info = (ctypes.c_ubyte * 144)()
    info[16:20] = (0x2000).to_bytes(4, "little")          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (k.SetInformationJobObject(tache, 9, info, 144)
            and k.AssignProcessToJobObject(tache, ctypes.c_void_p(int(processus._handle)))):
        raise OSError("Windows refuse de lier le processus à l'application")
    return tache


def delier(tache):
    if tache:
        ctypes.WinDLL("kernel32").CloseHandle(tache)


def garder_eveille(oui):
    """Retient la mise en veille pendant le direct. À appeler toujours depuis le même fil."""
    f = ctypes.WinDLL("kernel32").SetThreadExecutionState
    f.argtypes, f.restype = [ctypes.c_uint32], ctypes.c_uint32
    f(0x80000001 if oui else 0x80000000)


def port_libre(ip, port, udp=False):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as s:
        try:
            s.bind((ip, port))
            return True
        except OSError:
            return False


def est_prive(ip):
    """Vrai pour une adresse d'un réseau domestique (ni Internet, ni ce PC lui-même)."""
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return any(a in ipaddress.ip_network(r) for r in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def adresses():
    """Adresses de ce PC sur des réseaux domestiques."""
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)} - {"127.0.0.1"})
    except OSError:
        return []


def adresse_locale():
    """Adresse de ce PC du côté d'Internet, donc de la box. Aucun paquet n'est envoyé. None sans réseau."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("1.1.1.1", 9))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return ip if est_prive(ip) else next((a for a in adresses() if est_prive(a)), None)


def adresse_box():
    """Passerelle par défaut, lue dans la table de routage de Windows. None si introuvable."""
    d = ctypes.WinDLL("iphlpapi")
    ligne = (ctypes.c_uint32 * 14)()
    if d.GetBestRoute(int.from_bytes(socket.inet_aton("1.1.1.1"), "little"), 0, ligne):
        return None
    ip = socket.inet_ntoa(int(ligne[3]).to_bytes(4, "little"))
    return ip if ip != "0.0.0.0" else None


def adresse_publique():
    """Adresse de la box vue d'Internet, demandée à Cloudflare. None si introuvable."""
    for hote in ("1.0.0.1", "1.1.1.1"):                    # certaines box répondent elles-mêmes à 1.1.1.1
        try:
            t = urllib.request.urlopen(f"https://{hote}/cdn-cgi/trace", timeout=6).read(4096).decode()
            return str(ipaddress.IPv4Address(re.search(r"(?m)^ip=(\S+)$", t)[1]))
        except (OSError, TypeError, ValueError):
            pass
    return None


def version_windows():
    v = sys.getwindowsversion()
    return v.major, v.build
