#!/usr/bin/env python3
"""Interopérabilité : notre appelant SRT comparé à ffmpeg/libsrt, contre MediaMTX 1.9.3.

Chaque scénario est joué deux fois, une fois avec ffmpeg (libsrt, la référence) et une
fois avec notre émetteur, à travers un relais UDP qui enregistre tous les paquets.
Un déchiffreur écrit ici en Python, indépendant du code C et appuyé sur OpenSSL
(paquet « cryptography ») et hashlib, refait tout le travail du récepteur :
  - lit KMREQ dans la poignée de main, dérive la clé de la passphrase (PBKDF2, 2048 tours,
    8 derniers octets du sel) et déballe la clé de session (RFC 3394 : le contrôle
    d'intégrité échoue si la dérivation ou l'emballage sont faux) ;
  - vérifie que le serveur renvoie la même KM (KMRSP) ;
  - déchiffre chaque paquet de données (AES-CTR, IV = sel XOR numéro de paquet) et
    vérifie que le résultat est du MPEG-TS valide, puis décode les images ;
  - contrôle les champs d'en-tête (PP, O, KK, R, numéros, horodatages, destinataire)
    et que chaque ACK reçoit son ACKACK.
Le même déchiffreur appliqué au flux de ffmpeg sert de témoin : s'il lit ffmpeg, il lit
libsrt correctement ; s'il lit aussi notre flux, notre chiffrement est celui de libsrt.

Limite : ffmpeg ne prend la passphrase et le streamid que dans l'URL, donc en argument
visible dans la liste des processus. Ce sont des valeurs de test aléatoires, tirées à
chaque lancement et effacées à la fin ; notre émetteur, lui, les lit dans un fichier.
Usage : python test_srt_interop.py chemin\\mediamtx.exe"""
from __future__ import annotations

import hashlib
import json
import random
import select
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.keywrap import InvalidUnwrap, aes_key_unwrap

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_srt_mediamtx as T  # noqa: E402
from test_h264_ts import parse_ts  # noqa: E402

T.SRT_PORT, T.RTSP_PORT = 38890, 38554
T.WORK = T.BUILD / "mtx_interop"
PROXY = 38891
rows: list[tuple[str, str, str]] = []   # tableau comparatif final


class Capture(threading.Thread):
    """Relais UDP 127.0.0.1:PROXY -> serveur, qui garde tout et peut perdre des données."""

    def __init__(self, loss: float = 0.0):
        super().__init__(daemon=True)
        self.a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.a.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        self.a.bind(("127.0.0.1", PROXY))
        self.b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.b.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        self.b.connect(("127.0.0.1", T.SRT_PORT))
        self.loss, self.peer, self.running, self.dropped = loss, None, True, 0
        self.pkts: list[tuple[str, float, bytes]] = []
        self.rng = random.Random(99)

    def run(self) -> None:
        while self.running:
            r, _, _ = select.select([self.a, self.b], [], [], 0.2)
            for s in r:
                try:
                    d, addr = s.recvfrom(2048)
                except OSError:
                    continue
                if s is self.a:
                    self.peer = addr
                    self.pkts.append(("c2s", time.time(), d))
                    if not d[0] & 0x80 and not d[4] & 0x04 and self.rng.random() < self.loss:
                        self.dropped += 1
                        continue
                    try:
                        self.b.send(d)
                    except OSError:          # serveur arrêté (ICMP « port fermé »)
                        pass
                elif self.peer:
                    self.pkts.append(("s2c", time.time(), d))
                    self.a.sendto(d, self.peer)

    def stop(self) -> None:
        self.running = False
        self.join(2)
        self.a.close()
        self.b.close()


def exts(body: bytes) -> dict[int, bytes]:
    out, i = {}, 48
    while i + 4 <= len(body):
        t, n = struct.unpack(">HH", body[i:i + 4])
        out[t] = body[i + 4:i + 4 + 4 * n]
        i += 4 + 4 * n
    return out


def analyse(cap: Capture, passphrase: str) -> dict:
    """Refait le travail du récepteur sur la capture. Renvoie les constats."""
    r: dict = {"errors": []}
    hs = [(d, p) for d, _, p in cap.pkts if p[0] & 0x80 and (struct.unpack(">I", p[:4])[0] >> 16) & 0x7FFF == 0]
    conc_c = [p for d, p in hs if d == "c2s" and struct.unpack(">i", p[36:40])[0] == -1]
    conc_s = [p for d, p in hs if d == "s2c" and struct.unpack(">i", p[36:40])[0] == -1]
    ind_c = [p for d, p in hs if d == "c2s" and struct.unpack(">i", p[36:40])[0] == 1]
    if not conc_c:
        r["errors"].append("pas de conclusion envoyée")
        return r
    cb = conc_c[0][16:]
    e = exts(cb)
    r["induction"] = ind_c[0][16:28].hex() if ind_c else None
    r["hs_version"], r["hs_enc"], r["hs_ext"] = struct.unpack(">IHH", cb[:8])
    r["mtu"], r["window"] = struct.unpack(">II", cb[12:20])
    if 1 in e:
        v, flags, lat = struct.unpack(">III", e[1][:12])
        r["srt_version"], r["srt_flags"], r["latency"] = f"{v >> 16}.{(v >> 8) & 255}.{v & 255}", flags, (lat >> 16, lat & 0xFFFF)
    if 5 in e:
        sid = b"".join(e[5][i:i + 4][::-1] for i in range(0, len(e[5]), 4)).rstrip(b"\0")
        r["streamid_ok"] = sid.startswith(b"publish:live:ps4:")
    km = e.get(3)
    if not km:
        r["errors"].append("pas de KMREQ")
        return r
    r["km_header"] = km[:16].hex()
    salt, klen = km[16:32], km[15] * 4
    r["key_bits"] = klen * 8
    kek = hashlib.pbkdf2_hmac("sha1", passphrase.encode(), salt[8:], 2048, klen)
    try:
        sek = aes_key_unwrap(kek, km[32:32 + klen + 8])
        r["unwrap"] = True
    except InvalidUnwrap:
        r["unwrap"] = False
        r["errors"].append("clé de session indéballable avec cette passphrase")
        return r
    if conc_s:
        es = exts(conc_s[0][16:])
        r["kmrsp_echo"] = es.get(4) == km
        r["peer_id"] = struct.unpack(">I", conc_s[0][40:44])[0]
    # Données
    data = [(t, p) for d, t, p in cap.pkts if d == "c2s" and not p[0] & 0x80]
    first: dict[int, bytes] = {}
    order: list[int] = []
    bad_hdr = rexmit = rexmit_mismatch = 0
    last_ts = None
    ts_back = 0
    msgnos = []
    for _, p in data:
        seq, w1, ts, dst = struct.unpack(">IIII", p[:16])
        pp, o, kk, rf, msg = w1 >> 30, (w1 >> 29) & 1, (w1 >> 27) & 3, (w1 >> 26) & 1, w1 & 0x3FFFFFF
        if pp != 3 or kk != 1 or dst != r.get("peer_id", dst):
            bad_hdr += 1
        if rf:
            rexmit += 1
            if seq in first and first[seq] != p[16:]:
                rexmit_mismatch += 1
            continue
        if seq in first:
            continue
        first[seq] = p[16:]
        order.append(seq)
        msgnos.append(msg)
        if last_ts is not None and ((ts - last_ts) & 0xFFFFFFFF) > 0x80000000:
            ts_back += 1
        last_ts = ts
        r.setdefault("o_bit", o)
    r["data_packets"], r["retransmitted"], r["rexmit_mismatch"] = len(first), rexmit, rexmit_mismatch
    r["bad_header"], r["ts_backwards"] = bad_hdr, ts_back
    r["seq_contiguous"] = all(((b - a) & 0x7FFFFFFF) == 1 for a, b in zip(order, order[1:]))
    r["msgno_increasing"] = all(((b - a) & 0x3FFFFFF) in (1, 2) for a, b in zip(msgnos, msgnos[1:]))
    ts_out = bytearray()
    bad_ts = 0
    for seq in order:
        iv = bytearray(16)
        iv[10:14] = struct.pack(">I", seq)
        for i in range(14):
            iv[i] ^= salt[i]
        dec = Cipher(algorithms.AES(sek), modes.CTR(bytes(iv))).decryptor()
        plain = dec.update(first[seq]) + dec.finalize()
        if len(plain) % 188 or any(plain[i] != 0x47 for i in range(0, len(plain), 188)):
            bad_ts += 1
        ts_out += plain
    r["decrypted_not_ts"] = bad_ts
    r["ts_bytes"] = bytes(ts_out)
    # Contrôle
    acks = [struct.unpack(">I", p[4:8])[0] for d, _, p in cap.pkts
            if d == "s2c" and p[0] & 0x80 and (struct.unpack(">I", p[:4])[0] >> 16) & 0x7FFF == 2]
    ackacks = {struct.unpack(">I", p[4:8])[0] for d, _, p in cap.pkts
               if d == "c2s" and p[0] & 0x80 and (struct.unpack(">I", p[:4])[0] >> 16) & 0x7FFF == 6}
    full = [a for a in acks if a]
    r["acks"], r["ackack_ratio"] = len(acks), (sum(a in ackacks for a in full) / len(full)) if full else None
    r["shutdown_sent"] = any(d == "c2s" and p[0] & 0x80 and (struct.unpack(">I", p[:4])[0] >> 16) & 0x7FFF == 5
                             for d, _, p in cap.pkts)
    return r


def ffmpeg_publish(ref: Path, port: int, publish: str, phrase: str, key: int, seconds: float):
    url = (f"srt://127.0.0.1:{port}?streamid=publish:live:ps4:{publish}&passphrase={phrase}"
           f"&pbkeylen={key}&pkt_size=1316&latency=200000")
    return subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-re", "-f", "h264", "-framerate", "60",
                             "-i", str(ref), "-t", str(seconds), "-c", "copy", "-f", "mpegts", url],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                            errors="replace")


def ours_publish(exe: Path, ref: Path, port: int, publish: str, phrase: str, key: int, seconds: float, name: str):
    ini = T.write_ini(name, port, publish, phrase, key)
    return subprocess.Popen([str(exe), str(ini), str(ref), str(seconds)], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def scrub(text: str, sec: dict) -> str:
    for v in sec.values():
        text = text.replace(v, "***")
    return text


def main() -> int:
    mtx = Path(sys.argv[1])
    exe = T.BUILD / "send_file_interop.exe"
    import shutil
    shutil.copy(T.build(), exe)
    sec = {k: T.rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 20), ("SRT_PASSPHRASE", 32),
                                     ("SRT_READ_PASSPHRASE", 32))}
    server = T.Server(mtx, T.write_mtx_config(sec))
    ref = T.BUILD / "ref" / "spec.h264"
    ref_md5 = T.framemd5(ref)
    server.start()
    clients = ("ffmpeg", "nous")

    def publish(who, key=16, seconds=8.0, phrase=None, publish_pass=None, name="p.ini"):
        ph, pw = phrase or sec["SRT_PASSPHRASE"], publish_pass or sec["PUBLISH_PASS"]
        if who == "ffmpeg":
            return ffmpeg_publish(ref, PROXY, pw, ph, key, seconds)
        return ours_publish(exe, ref, PROXY, pw, ph, key, seconds, name)

    try:
        # ---------------------------------------------------------------- 1. connexion, chiffrement, fin propre
        for key in (16, 32):
            print(f"\n1. Connexion, données chiffrées AES-{key * 8}, fin de session")
            res = {}
            for who in clients:
                time.sleep(2.5)
                mark = len(server.text())
                cap = Capture()
                cap.start()
                p = publish(who, key)
                out, err = p.communicate(timeout=40)
                time.sleep(1.5)
                cap.stop()
                a = analyse(cap, sec["SRT_PASSPHRASE"])
                tsf = T.WORK / f"dec_{who}_{key}.ts"
                tsf.write_bytes(a.get("ts_bytes", b""))
                md = T.framemd5(tsf)
                ok_frames, n = T.matches_reference(md, ref_md5)
                log = server.text()[mark:]
                a.update(frames=n, frames_ok=ok_frames, decode_err=T.decode_errors(tsf),
                         publishing="is publishing to path 'live', 1 track (H264)" in log,
                         closed="closed" in log, exit=p.returncode)
                res[who] = a
                T.check(a.get("unwrap") is True, f"[{who}] clé de session déballée avec la passphrase (RFC 3394 intègre)")
                T.check(a.get("kmrsp_echo") is True, f"[{who}] le serveur renvoie la même KM (KMRSP)")
                T.check(a.get("decrypted_not_ts") == 0 and a.get("data_packets", 0) > 1000,
                        f"[{who}] {a.get('data_packets')} paquets déchiffrés par l'outil indépendant, tous en MPEG-TS valide")
                T.check(ok_frames and n >= 470 and a["decode_err"] == "",
                        f"[{who}] {n} images décodées depuis le déchiffrement, identiques à la source")
                T.check(a["publishing"] and a["closed"], f"[{who}] MediaMTX : publication puis fermeture")
                ts = parse_ts(tsf)
                d = [y - x for x, y in zip(ts["pts"], ts["pts"][1:])]
                pcr_d = [y - x for x, y in zip(ts["pcr"], ts["pcr"][1:])]
                T.check(ts["sync_ok"] and ts["cc_errors"] == 0 and ts["crc_bad"] == 0 and ts["pcr_after_pts"] == 0,
                        f"[{who}] TS déchiffré : synchro, continuité, CRC PAT/PMT, PCR avant PTS")
                if who == "nous":   # notre choix : grille exacte de 60 i/s
                    T.check(bool(d) and all(x > 0 and x % 1500 == 0 for x in d),
                            f"[{who}] PTS strictement croissantes, multiples de 1500 tops (60 i/s)")
                else:               # ffmpeg arrondit autrement : seule la croissance est exigée
                    T.check(bool(d) and all(x > 0 for x in d), f"[{who}] PTS strictement croissantes")
                a["pat_ms"] = round(max(b - a_ for a_, b in zip(ts["pat_pts"], ts["pat_pts"][1:])) * 1000 / 60) if len(ts["pat_pts"]) > 1 else None
                a["pcr_ms"] = round(max(pcr_d) / 90, 1) if pcr_d else None
                a["pids"] = sorted(hex(x) for x in ts["pids"])
                T.check(a.get("bad_header") == 0 and a.get("seq_contiguous") and a.get("ts_backwards") == 0
                        and a.get("msgno_increasing") and a.get("rexmit_mismatch") == 0,
                        f"[{who}] en-têtes : PP=11, KK=01, destinataire, numéros contigus, horodatages croissants")
                T.check(a.get("ackack_ratio") is not None and a["ackack_ratio"] >= 0.99,
                        f"[{who}] ACKACK pour {100 * (a.get('ackack_ratio') or 0):.0f} % des {a.get('acks')} ACK")
            f, o = res["ffmpeg"], res["nous"]
            if key == 16:
                for label, k in (("Version annoncée (induction puis conclusion)", "hs_version"),
                                 ("Champ chiffrement de la conclusion", "hs_enc"),
                                 ("Extensions (HSREQ|KMREQ|CONFIG)", "hs_ext"), ("MTU", "mtu"),
                                 ("Fenêtre", "window"), ("Version SRT", "srt_version"),
                                 ("Drapeaux HSREQ", "srt_flags"), ("Latence (récepteur, émetteur) ms", "latency"),
                                 ("En-tête KM (16 octets)", "km_header"), ("Bit O des données", "o_bit"),
                                 ("Fin de session (SHUTDOWN) envoyée", "shutdown_sent"),
                                 ("PID du TS", "pids"), ("Écart max entre PAT (ms)", "pat_ms"),
                                 ("Écart max entre PCR (ms)", "pcr_ms")):
                    fv, ov = f.get(k), o.get(k)
                    if k == "srt_flags":
                        fv, ov = hex(fv or 0), hex(ov or 0)
                    rows.append((label, str(fv), str(ov)))
            rows.append((f"AES-{key * 8} : déchiffrable, images identiques", str(f["frames_ok"]), str(o["frames_ok"])))

        # ---------------------------------------------------------------- 2. refus
        for label, kw in (("mauvaise passphrase", {"phrase": T.rnd(32)}),
                          ("mauvais mot de passe de publication", {"publish_pass": T.rnd(24)})):
            print(f"\n2. {label.capitalize()}")
            res = {}
            for who in clients:
                time.sleep(2.5)
                mark = len(server.text())
                cap = Capture()
                cap.start()
                p = publish(who, seconds=4, **kw)
                out, err = p.communicate(timeout=40)
                cap.stop()
                log = server.text()[mark:]
                hs_s = [pk for d, _, pk in cap.pkts if d == "s2c" and pk[0] & 0x80
                        and (struct.unpack(">I", pk[:4])[0] >> 16) & 0x7FFF == 0 and len(pk) >= 40]
                codes = sorted({struct.unpack(">i", pk[36:40])[0] for pk in hs_s} - {1, -1})
                data = sum(1 for d, _, pk in cap.pkts if d == "c2s" and not pk[0] & 0x80)
                res[who] = (codes, data, "is publishing" in log)
                T.check(not res[who][2] and data == 0, f"[{who}] refusé avant toute donnée ; code de refus SRT : {codes}")
                if who == "nous":
                    T.check("refus du serveur" in err, f"[nous] message clair : {scrub(err.strip().splitlines()[1], sec) if len(err.splitlines()) > 1 else ''}")
            rows.append((f"Refus ({label}) : code SRT", str(res["ffmpeg"][0]), str(res["nous"][0])))

        # ---------------------------------------------------------------- 3. pertes
        print("\n3. 3 % de paquets de données perdus")
        res = {}
        for who in clients:
            time.sleep(2.5)
            cap = Capture(loss=0.03)
            cap.start()
            p = publish(who, seconds=8)
            p.communicate(timeout=40)
            cap.stop()
            a = analyse(cap, sec["SRT_PASSPHRASE"])
            # Ce que le serveur a reçu = premières émissions non perdues + retransmissions
            tsf = T.WORK / f"loss_{who}.ts"
            tsf.write_bytes(a.get("ts_bytes", b""))
            res[who] = (cap.dropped, a.get("retransmitted", 0))
            T.check(a.get("retransmitted", 0) >= cap.dropped * 0.9,
                    f"[{who}] {cap.dropped} paquets jetés, {a.get('retransmitted')} retransmissions (bit R)")
            T.check(a.get("rexmit_mismatch") == 0, f"[{who}] chaque retransmission est identique à l'original")
        rows.append(("Pertes 3 % : jetés / retransmis", f"{res['ffmpeg'][0]} / {res['ffmpeg'][1]}",
                     f"{res['nous'][0]} / {res['nous'][1]}"))

        # ---------------------------------------------------------------- 4. serveur coupé
        print("\n4. Serveur coupé 6 s en plein direct")
        res = {}
        for who in clients:
            time.sleep(2.5)
            cap = Capture()
            cap.start()
            p = publish(who, seconds=25)
            time.sleep(5)
            server.stop()
            t_cut = time.time()
            time.sleep(6)
            server.start()
            mark = len(server.text())
            try:
                out, err = p.communicate(timeout=40)
            finally:
                cap.stop()
            t_end = time.time()
            back = "is publishing" in server.text()[mark:]
            if who == "ffmpeg":
                res[who] = f"s'arrête (code {p.returncode}) ; la boucle de simuler-source.ps1 relance"
                T.check(not back, "[ffmpeg] ne se reconnecte pas seul (attendu : c'est le script qui relance)")
            else:
                st = json.loads(out.strip().splitlines()[-1])
                res[who] = f"reconnecté seul ({st['connects']} connexions), reprise sur IDR"
                T.check(back and st["connects"] == 2, "[nous] reconnexion automatique, MediaMTX reçoit de nouveau")
            _ = (t_cut, t_end)
        rows.append(("Serveur coupé", res["ffmpeg"], res["nous"]))
    finally:
        server.stop()
        for f in T.WORK.glob("*.ini"):
            f.unlink()
        (T.WORK / "mediamtx.yml").unlink(missing_ok=True)

    print("\nComparaison ffmpeg/libsrt et notre émetteur :")
    w = max(len(r[0]) for r in rows)
    for a, b, c in rows:
        print(f"  {a.ljust(w)} | {b:<40} | {c}")
    print("\nRésultat : aucun échec." if T.fails == 0 else f"\nRésultat : {T.fails} échec(s).")
    return T.fails


if __name__ == "__main__":
    sys.exit(main())
