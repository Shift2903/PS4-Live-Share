"""Usage de tous les jours : PC gardé éveillé pendant le direct, lancement d'un double-clic. python tests/lecteur/test_quotidien.py"""
import ctypes, subprocess, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "hebergement/maison")); import regarder
KO = 0
def ok(c, t):
    global KO; KO += not c; print(f"  [{'OK' if c else 'ECHEC'}] {t}", flush=True)
def etat():                       # l'appel rend l'état précédent ; on le remet aussitôt
    f = ctypes.windll.kernel32.SetThreadExecutionState; f.restype = f.argtypes = None; f.argtypes = [ctypes.c_uint32]; f.restype = ctypes.c_uint32
    a = f(0x80000000); f(a); return a
eveil = getattr(regarder, "eveille", None)
if eveil: eveil(True)
ok(etat() & 1 == 1, "pendant le direct : la mise en veille du PC est retenue")
if eveil: eveil(False)
ok(eveil is not None and etat() & 1 == 0, "après le direct : la veille redevient normale")
c = R / "Regarder-le-direct.cmd"; t = c.read_bytes() if c.exists() else b""
ok(b"--internet" in t and t.isascii() and b"\r\n" in t, "lanceur présent, lisible par Windows")
if t:                              # lancé depuis un autre dossier, avec --help à la place du vrai démarrage
    with tempfile.TemporaryDirectory() as d: s = subprocess.run(["cmd", "/c", str(c), "--help"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    ok(b"--diagnostic" in s.stdout, "le lanceur trouve le programme depuis n'importe quel dossier")
print(f"\nRésultat : {KO} échec(s)."); sys.exit(KO)
