"""Teste tools/reseau/wifi.py sans réseau : python tests/reseau/test_wifi.py"""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/reseau"))
import wifi

NETSH_FR = """
    Nom                    : Wi-Fi
    SSID                   : MaBox
    BSSID                  : aa:bb:cc:dd:ee:ff
    Type de radio             : 802.11ac
    Canal                : 56
    Réception (Mbits/s)    : 234
    Transmission (Mbits/s)   : 180,5
    Signal                 : 69%
"""
NETSH_EN = """
    SSID                   : MyBox
    AP BSSID               : aa:bb:cc:dd:ee:01
    Radio type             : 802.11n
    Channel                : 6
    Receive rate (Mbps)    : 72.2
    Transmit rate (Mbps)   : 65
    Signal                 : 41%
"""

def pings(debut, fin, trous=(), ms=5):
    """Un ping toutes les 0,2 s ; sans réponse pendant les trous."""
    n = round((fin - debut) / 0.2)
    ts = [debut + k * 0.2 for k in range(n)]
    return [(t, -1 if any(a <= t < b for a, b in trous) else ms) for t in ts]

class Netsh(unittest.TestCase):
    def test_francais_et_anglais(self):
        f, e = wifi.lire_netsh(NETSH_FR), wifi.lire_netsh(NETSH_EN)
        self.assertEqual((f["signal"], f["canal"], f["reception"], f["emission"], f["radio"]), (69, 56, 234.0, 180.5, "802.11ac"))
        self.assertEqual((e["signal"], e["canal"], e["reception"]), (41, 6, 72.2))
    def test_ni_nom_ni_adresse_du_wifi(self):
        self.assertNotIn("MaBox", str(wifi.lire_netsh(NETSH_FR)))
        self.assertNotIn("aa:bb:cc", str(wifi.lire_netsh(NETSH_FR)))
    def test_wifi_debranche(self):
        self.assertIsNone(wifi.lire_netsh("Il n'y a pas d'interface sans fil")["signal"])

class Trous(unittest.TestCase):
    def test_trou_trouve_et_ping_isole_ignore(self):
        r = wifi.trous(pings(100, 130, [(110, 112), (120, 120.2)]), fin=130)
        self.assertEqual(len(r), 1)
        self.assertAlmostEqual(r[0][0], 110, delta=0.3); self.assertAlmostEqual(r[0][1] - r[0][0], 2, delta=0.3)
    def test_reponse_tres_lente_compte_comme_trou(self):
        p = [(t, 800 if 110 <= t < 112 else 5) for t, _ in pings(100, 130)]
        self.assertEqual(len(wifi.trous(p, fin=130)), 1)
    def test_trou_encore_ouvert_a_la_fin(self):
        self.assertEqual(len(wifi.trous(pings(100, 130, [(125, 131)]), fin=130)), 1)

class Cause(unittest.TestCase):
    def juger(self, box=(), console=(), internet=()):
        return wifi.cause((110, 113), dict(box=pings(100, 130, box), console=pings(100, 130, console), internet=pings(100, 130, internet)))
    def test_causes(self):
        t = [(110, 113)]
        self.assertEqual(self.juger(box=t, console=t, internet=t), "wifi-pc")
        self.assertEqual(self.juger(console=t), "wifi-console")
        self.assertEqual(self.juger(internet=t), "internet")
        self.assertEqual(self.juger(), "autre")
    def test_trou_decale_de_peu(self):
        self.assertEqual(self.juger(console=[(109, 111)]), "wifi-console")
    def test_sans_mesure_on_ne_conclut_pas(self):
        self.assertEqual(wifi.cause((500, 503), dict(box=pings(100, 130))), "non mesuré")
    def test_console_non_suivie(self):
        self.assertEqual(wifi.cause((110, 113), dict(box=pings(100, 130))), "autre (console non suivie)")

class Canaux(unittest.TestCase):
    def test_canal_le_plus_libre(self):
        g, libre = wifi.encombrement({1: [80, 60], 6: [30], 11: [90], 56: [50]})
        self.assertEqual(libre, 6); self.assertEqual(g[6], 30)
    def test_rien_vu_en_2_4_on_ne_conclut_pas(self):
        self.assertIsNone(wifi.encombrement({56: [50]})[1])

class Flux(unittest.TestCase):
    def test_gels_lus_dans_images_csv(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "images.csv"
            ts = [100 + k / 60 for k in range(600)] + [113 + k / 60 for k in range(60)]
            f.write_text("".join(f"1,{t:.4f},0,900\n" for t in ts), encoding="utf-8")
            g = wifi.gels(f)
            self.assertEqual(len(g), 1); self.assertAlmostEqual(g[0][1] - g[0][0], 3.0, delta=0.1)

if __name__ == "__main__":
    unittest.main(verbosity=1)
