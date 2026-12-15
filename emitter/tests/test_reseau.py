#!/usr/bin/env python3
"""Coupures réseau, réseau dégradé et erreurs, avec le programme complet sur le PC :
faux PBS -> ps4-live-share.exe -> réseau simulé (relais UDP) -> MediaMTX 1.9.3.

Le relais NetSim se place entre l'émetteur et MediaMTX. Il peut couper tout le trafic
dans les deux sens, jeter des paquets au hasard (données ET contrôle : ACK, NAK,
keepalive), en dupliquer, retarder avec gigue (donc réordonner), ou limiter le débit
comme une ligne saturée.

Scénarios :
  1. coupure de 2 s : MediaMTX (gosrt) ferme de lui-même une session muette depuis ~2 s,
     l'émetteur doit donc se reconnecter seul, vite, et le flux repartir sans erreur ;
  2. coupure de 12 s : coupure détectée après 3 s de silence, nouveaux essais, reconnexion seule une fois le
     réseau revenu, publication reprise, image clé demandée ;
  3. réseau ordinaire 20 s (1 % de pertes par sens, 10 ± 5 ms) : pas de coupure, aucune
     image manquante ni abîmée ; 3b, très dégradé (5 % par sens, 1 % de doublons,
     40 ± 25 ms, donc réordonné) avec SRT_LATENCY_MS=500 : pas de coupure, flux continu,
     images fausses comptées (mesure), flux de nouveau intact au retour ;
  4. ligne saturée 8 s (1,5 Mb/s, file de 64 Ko) puis rétablie : pas de plantage, flux
     propre après le retour ;
  5. serveur introuvable (nom DNS inexistant), 6. port fermé, 7. mauvaise passphrase :
     erreur claire, nouveaux essais espacés, aucun plantage, arrêt propre.
Ces essais tournent sur Windows : ils ne disent rien du comportement sur la console.

Usage : python test_reseau.py chemin\\mediamtx.exe
"""
from __future__ import annotations

import heapq
import os
import random
import select
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_srt_mediamtx as t  # noqa: E402
import test_pbs_e2e as e2e  # noqa: E402
from fake_pbs import FakePBS  # noqa: E402

t.WORK = e2e.BUILD / "mtx_reseau"
t.SRT_PORT, t.RTSP_PORT = 49890, 49554
PROXY_PORT = 49891
PBS_PORT = 49520
check = t.check


class NetSim(threading.Thread):
    """Relais UDP émetteur <-> serveur, avec défauts réglables à chaud."""

    def __init__(self, listen: int, target: int):
        super().__init__(daemon=True)
        self.a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.a.bind(("127.0.0.1", listen))
        self.b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.b.connect(("127.0.0.1", target))
        self.peer = None
        self.running = True
        self.rng = random.Random(4242)
        self.lock = threading.Lock()
        self.queue: list = []
        self.seq = 0
        self.reset()
        self.stats = dict(up=0, down=0, dropped=0, duplicated=0, throttled=0)

    def reset(self) -> None:
        self.cut = False
        self.loss = 0.0
        self.dup = 0.0
        self.delay_ms = 0.0
        self.jitter_ms = 0.0
        self.rate_bps = 0.0
        self.bucket = 0.0
        self.qmax = 65536
        self.backlog = 0.0
        self.t_last = time.monotonic()

    def _emit(self, up: bool, d: bytes) -> None:
        try:
            if up:
                self.b.send(d)
            elif self.peer:
                self.a.sendto(d, self.peer)
        except OSError:
            pass

    def _schedule(self, up: bool, d: bytes, extra_s: float = 0.0) -> None:
        delay = max(0.0, self.delay_ms + self.rng.uniform(-self.jitter_ms, self.jitter_ms)) / 1000 + extra_s
        if delay <= 0:
            self._emit(up, d)
            return
        with self.lock:
            self.seq += 1
            heapq.heappush(self.queue, (time.monotonic() + delay, self.seq, up, d))

    def _handle(self, up: bool, d: bytes) -> None:
        self.stats["up" if up else "down"] += 1
        if self.cut or self.rng.random() < self.loss:
            self.stats["dropped"] += 1
            return
        extra = 0.0
        if up and self.rate_bps:
            # ligne lente avec file d'attente bornée : au-delà, les paquets sont perdus
            now = time.monotonic()
            self.backlog = max(0.0, self.backlog - (now - self.t_last) * self.rate_bps / 8)
            self.t_last = now
            if self.backlog + len(d) > self.qmax:
                self.stats["throttled"] += 1
                return
            self.backlog += len(d)
            extra = self.backlog * 8 / self.rate_bps
        self._schedule(up, d, extra)
        if self.rng.random() < self.dup:
            self.stats["duplicated"] += 1
            self._schedule(up, d, extra + 0.001)

    def run(self) -> None:
        while self.running:
            with self.lock:
                wait = 0.05 if not self.queue else max(0.0, min(0.05, self.queue[0][0] - time.monotonic()))
            r, _, _ = select.select([self.a, self.b], [], [], wait)
            for s in r:
                try:
                    d, addr = s.recvfrom(2048)
                except OSError:
                    continue
                if s is self.a:
                    self.peer = addr
                self._handle(s is self.a, d)
            now = time.monotonic()
            due = []
            with self.lock:
                while self.queue and self.queue[0][0] <= now:
                    due.append(heapq.heappop(self.queue))
            for _, _, up, d in due:
                self._emit(up, d)

    def stop(self) -> None:
        self.running = False
        self.join(timeout=2)
        self.a.close()
        self.b.close()


def write_ini(name: str, sec: dict, host: str = "127.0.0.1", port: int = PROXY_PORT,
              phrase: str | None = None, extra: str = "") -> tuple[Path, Path]:
    stop = t.WORK / f"{name}.stop"
    p = t.WORK / f"{name}.ini"
    p.write_text(f"SERVER_HOST={host}\nSERVER_PORT={port}\nPUBLISH_PASS={sec['PUBLISH_PASS']}\n"
                 f"SRT_PASSPHRASE={phrase or sec['SRT_PASSPHRASE']}\nPBS_HOST=127.0.0.1\nPBS_PORT={PBS_PORT}\n"
                 f"KEYFRAME_MS=1000\nLOG_FILE={t.WORK / (name + '.log')}\nSTOP_FILE={stop}\n{extra}",
                 encoding="utf-8")
    return p, stop


def degrade(net: NetSim, prog, rtsp: str, ref_set: set, name: str, loss: float, dup: float,
            delay: float, jitter: float, strict: bool = True) -> None:
    c0, k0 = prog.text().count("srt: connecté"), prog.text().count("coupure :")
    d0 = net.stats["dropped"]
    net.loss, net.dup, net.delay_ms, net.jitter_ms = loss, dup, delay, jitter
    time.sleep(2)
    rec = t.WORK / f"rec_{name}.ts"
    rp = t.record(rtsp, rec, 15)
    rp.wait(timeout=45)
    got = t.framemd5(rec)
    errs = t.decode_errors(rec)
    bad = sum(g not in ref_set for g in got)
    time.sleep(3)
    net.reset()
    out = prog.text()
    print(f"      (relais : {net.stats['dropped'] - d0} paquets jetés ; images fausses : {bad} sur {len(got)})")
    check(out.count("srt: connecté") == c0 and out.count("coupure :") == k0, "aucune coupure de session")
    if strict:
        check(len(got) >= 800 and bad == 0 and errs == "",
              f"{len(got)} images relues en 15 s, aucune manquante ni abîmée (pertes réparées dans la latence)"
              + (f" : {errs[:160]}" if errs else ""))
    else:
        check(len(got) >= 800, f"le flux continue : {len(got)} images relues en 15 s (mesure, sans exigence d'intégrité)")
        after, n2, ok2 = clean_record(rtsp, name + "_apres", 5, ref_set)
        check(after == "" and n2 >= 240 and ok2, f"flux de nouveau intact une fois le réseau rétabli ({n2} images)")


def clean_record(rtsp: str, name: str, seconds: float, ref_set: set) -> tuple[str, int, bool]:
    rec = t.WORK / f"rec_{name}.ts"
    rp = t.record(rtsp, rec, seconds)
    rp.wait(timeout=seconds + 30)
    got = t.framemd5(rec)
    return t.decode_errors(rec), len(got), bool(got) and set(got) <= ref_set


def main() -> int:
    mtx = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MEDIAMTX", ""))
    if not mtx.is_file():
        sys.exit("donne le chemin de mediamtx.exe")
    src = e2e.BUILD / "ref" / "spec.h264"
    if not src.is_file():
        sys.exit("source de référence absente : lance d'abord test_h264_ts.py")
    t.WORK.mkdir(parents=True, exist_ok=True)
    exe = e2e.build()
    ref_set = set(t.framemd5(src))
    sec = {k: t.rnd(n) for k, n in (("PUBLISH_PASS", 24), ("VIEWER_TOKEN", 24),
                                     ("SRT_PASSPHRASE", 32), ("SRT_READ_PASSPHRASE", 32))}
    server = t.Server(mtx, t.write_mtx_config(sec))
    rtsp = f"rtsp://127.0.0.1:{t.RTSP_PORT}/live"
    net = NetSim(PROXY_PORT, t.SRT_PORT)
    net.start()
    pbs = FakePBS(src, PBS_PORT)
    logs: list[str] = []
    try:
        server.start()
        pbs.start()
        ini, stop = write_ini("reseau", sec)
        prog = e2e.Prog(exe, ini, "reseau")
        ok = e2e.wait_for(lambda: "is publishing to path 'live'" in server.text(), 10)
        check(ok, "publication établie à travers le relais")
        time.sleep(3)

        print("\n1. Coupure réseau de 2 s")
        net.cut = True
        time.sleep(2)
        net.cut = False
        time.sleep(3)
        errs, n, from_src = clean_record(rtsp, "cut2", 6, ref_set)
        out = prog.text()
        closed_by_server = "fermée par le serveur" in out
        print(f"      (MediaMTX a {'fermé' if closed_by_server else 'gardé'} la session pendant la coupure)")
        check(out.count("srt: connecté") <= 2 and out.count("coupure :") <= 1,
              f"au plus une reconnexion ({out.count('srt: connecté')} connexions au total)")
        check(errs == "" and n >= 240 and from_src, f"flux après la coupure : {n} images, sans erreur, issues de la source")

        print("\n2. Coupure réseau de 12 s")
        k0, c0, p0 = (prog.text().count("coupure :"), prog.text().count("srt: connecté"),
                      server.text().count("is publishing to path 'live'"))
        r0 = prog.text().count("nouvel essai dans")
        tcut = time.monotonic()
        net.cut = True
        ok = e2e.wait_for(lambda: prog.text().count("coupure :") > k0, 8)
        check(ok and 2.5 <= time.monotonic() - tcut <= 4.5,
              f"coupure détectée par l'émetteur après {time.monotonic() - tcut:.1f} s de silence (seuil 3 s)")
        time.sleep(max(0.0, 12 - (time.monotonic() - tcut)))
        tback = time.monotonic()
        net.cut = False
        ok = e2e.wait_for(lambda: prog.text().count("srt: connecté") > c0, 20)
        dt = time.monotonic() - tback
        check(ok, f"reconnexion seule après le retour du réseau ({dt:.1f} s)")
        ok = e2e.wait_for(lambda: server.text().count("is publishing to path 'live'") > p0, 15)
        check(ok, "MediaMTX : nouvelle publication acceptée (l'ancienne session est remplacée)")
        tcon = time.monotonic()
        ok = e2e.wait_for(lambda: any(k >= tcon - 2.0 for k in pbs.keyframes), 3)
        check(ok, "image clé demandée à PBS à la reconnexion")
        time.sleep(2)
        errs, n, from_src = clean_record(rtsp, "cut12", 6, ref_set)
        check(errs == "" and n >= 240 and from_src, f"flux après reconnexion : {n} images, sans erreur, issues de la source")
        retries = prog.text().count("nouvel essai dans") - r0
        check(1 <= retries <= 6, f"essais espacés pendant la coupure ({retries} essais en ~12 s, pas de rafale)")

        print("\n3. Réseau ordinaire 20 s : 1 % de pertes par sens, 10 ± 5 ms (latence SRT 200 ms)")
        degrade(net, prog, rtsp, ref_set, "ordinaire", 0.01, 0.0, 10, 5)

        print("\n4. Ligne saturée 8 s (1,5 Mb/s), puis rétablie")
        net.rate_bps = 1_500_000
        time.sleep(8)
        net.reset()
        alive = prog.p.poll() is None
        check(alive, "émetteur toujours en vie pendant la saturation")
        time.sleep(8)
        errs, n, from_src = clean_record(rtsp, "sature", 6, ref_set)
        check(errs == "" and n >= 240 and from_src, f"flux propre après la saturation : {n} images")
        print(f"      (paquets perdus par la file pleine : {net.stats['throttled']} ;"
              f" coupures : {prog.text().count('coupure :')})")
        code = prog.stop(stop)
        check(code == 0, f"arrêt propre : code {code}")
        logs.append(prog.text())

        print("\n3b. Réseau très dégradé 20 s : 5 % de pertes par sens, 1 % de doublons, 40 ± 25 ms,"
              " avec SRT_LATENCY_MS=500")
        # Mesure seulement. Ces conditions font perdre des images, à notre émetteur comme à
        # ffmpeg/libsrt : avec 200 ms à chaque essai ; avec 500 ms (maximum de SPEC-SOURCE)
        # dans 4 essais sur 6, 1 ou 2 groupes d'images sur 15 s.
        ini, stop = write_ini("tresdegrade", sec, extra="SRT_LATENCY_MS=500\n")
        prog = e2e.Prog(exe, ini, "tresdegrade")
        ok = e2e.wait_for(lambda: "srt: connecté" in prog.text(), 10)
        time.sleep(4)
        degrade(net, prog, rtsp, ref_set, "tresdegrade", 0.05, 0.01, 40, 25, strict=False)
        code = prog.stop(stop)
        check(ok and code == 0, f"arrêt propre : code {code}")
        logs.append(prog.text())

        for i, (name, host, port, phrase, expect) in enumerate((
                ("dns", "serveur-introuvable.invalid", t.SRT_PORT, None, "nom introuvable"),
                ("ferme", "127.0.0.1", t.SRT_PORT + 7, None, "aucune réponse SRT"),
                ("phrase", "127.0.0.1", t.SRT_PORT, "mauvaise-passphrase-de-test", "vérifier SRT_PASSPHRASE")), 5):
            print(f"\n{i}. {['Serveur introuvable (DNS)', 'Port fermé', 'Mauvaise passphrase'][i - 5]}")
            ini, stop = write_ini(name, sec, host, port, phrase)
            prog = e2e.Prog(exe, ini, name)
            time.sleep(12)
            out = prog.text()
            alive = prog.p.poll() is None
            code = prog.stop(stop)
            logs.append(prog.text())
            tries = out.count("nouvel essai dans")
            check(expect in out, f"erreur claire dans le journal (« {expect} »)")
            check(alive and code == 0, f"aucun plantage, arrêt propre (code {code})")
            check(1 <= tries <= 6, f"{tries} nouveaux essais en 12 s (espacés)")

        everything = "\n".join(logs)
        leaked = [k for k in ("PUBLISH_PASS", "SRT_PASSPHRASE") if sec[k] in everything]
        check(not leaked, "aucun secret dans les journaux de ces essais")
    finally:
        pbs.stop()
        net.stop()
        server.stop()
        for f in list(t.WORK.glob("*.ini")) + [t.WORK / "mediamtx.yml"]:
            try:
                f.unlink()
            except FileNotFoundError:
                pass
    print(f"\nRésultat : {'aucun échec' if not t.fails else str(t.fails) + ' échec(s)'}.")
    return 1 if t.fails else 0


if __name__ == "__main__":
    sys.exit(main())
