#!/usr/bin/env python3
"""Faux PBS-Payload pour les tests sur le PC.

Reproduit l'interface HTTP locale de PBS (payload/src/common/http/server.c, lu sans le
modifier) avec une source H.264 Annex B rejouée en boucle à 60 i/s :
  GET  /video.h264     -> 200 « video/h264 », sans longueur, Connection: close ; le flux
                          commence sur un IDR (SPS/PPS devant) ; au plus 8 lecteurs, 503 sinon ;
  POST /video/keyframe -> 200 {} ; chaque demande est datée et comptée ;
  autre chemin         -> 404.
Commandes pour les tests (appelées directement en Python) :
  cut()          ferme tous les flux, comme PBS quand l'encodeur redémarre ;
  busy(n)        les n prochaines demandes de flux reçoivent 503 ;
  stall(s)       plus aucun octet pendant s secondes, connexion gardée ouverte ;
  stop()/start() arrête ou relance l'écoute (PBS absent puis lancé).
Usage seul : python fake_pbs.py source.h264 [port]
"""
from __future__ import annotations

import random
import socket
import sys
import threading
import time
from pathlib import Path


def split_access_units(data: bytes) -> list[tuple[bytes, bool]]:
    """Découpe en images (unités d'accès) ; rend (octets, est_idr)."""
    starts = []
    i, n = 0, len(data)
    while i + 3 < n:
        if data[i] == 0 and data[i + 1] == 0 and data[i + 2] == 1:
            s = i - 1 if i > 0 and data[i - 1] == 0 else i
            starts.append((s, i + 3))
            i += 3
        else:
            i += 1
    aus, cur_start, seen_vcl, cur_idr = [], None, False, False
    for s, h in starts:
        t = data[h] & 0x1F
        first_mb0 = h + 1 < n and (data[h + 1] & 0x80) != 0
        new = (t in (6, 7, 8, 9) and seen_vcl) or (t in (1, 5) and seen_vcl and first_mb0)
        if cur_start is None:
            cur_start = s
        elif new:
            aus.append((data[cur_start:s], cur_idr))
            cur_start, seen_vcl, cur_idr = s, False, False
        if t in (1, 5):
            seen_vcl = True
            cur_idr = cur_idr or t == 5
    if cur_start is not None:
        aus.append((data[cur_start:], cur_idr))
    return aus


class FakePBS:
    MAX_MEDIA = 8

    def __init__(self, source: Path, port: int, fps: float = 60.0):
        self.aus = split_access_units(source.read_bytes())
        self.idr_index = [k for k, (_, idr) in enumerate(self.aus) if idr]
        assert self.idr_index, "source sans IDR"
        self.port, self.fps = port, fps
        self.lock = threading.Lock()
        self.keyframes: list[float] = []
        self.streams_opened = 0
        self.busy_replies = 0
        self.media = 0
        self._busy_next = 0
        self._stall_until = 0.0
        self._gen = 0
        self._srv: socket.socket | None = None
        self._clients: list[socket.socket] = []
        self.t0 = time.monotonic()

    # --- commandes de test ---
    def start(self) -> None:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(16)
        self._srv = s
        threading.Thread(target=self._accept, args=(s,), daemon=True).start()

    def stop(self) -> None:
        if self._srv:
            self._srv.close()
            self._srv = None
        self.cut()

    def cut(self) -> None:
        with self.lock:
            self._gen += 1
            for c in self._clients:
                try:
                    c.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def busy(self, n: int) -> None:
        with self.lock:
            self._busy_next = n

    def stall(self, seconds: float) -> None:
        self._stall_until = time.monotonic() + seconds

    # --- serveur ---
    def _accept(self, srv: socket.socket) -> None:
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    def _client(self, c: socket.socket) -> None:
        c.settimeout(5)
        req = b""
        try:
            while b"\r\n\r\n" not in req and len(req) < 4096:
                d = c.recv(4096)
                if not d:
                    return
                req += d
            line = req.split(b"\r\n", 1)[0].decode("latin-1").split()
            method, path = (line + ["", ""])[:2]
            if method == "POST" and path == "/video/keyframe":
                with self.lock:
                    self.keyframes.append(time.monotonic())
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n"
                          b"Connection: close\r\n\r\n{}")
                return
            if method == "GET" and path == "/video.h264":
                with self.lock:
                    refuse = self._busy_next > 0 or self.media >= self.MAX_MEDIA
                    if self._busy_next > 0:
                        self._busy_next -= 1
                    if refuse:
                        self.busy_replies += 1
                    else:
                        self.media += 1
                        self.streams_opened += 1
                        gen = self._gen
                        self._clients.append(c)
                if refuse:
                    c.sendall(b"HTTP/1.1 503 Busy\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                try:
                    self._stream(c, gen)
                finally:
                    with self.lock:
                        self.media -= 1
                        self._clients.remove(c)
                return
            c.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except OSError:
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    def _stream(self, c: socket.socket, gen: int) -> None:
        c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: video/h264\r\nCache-Control: no-store\r\n"
                  b"Connection: close\r\n\r\n")
        # position « en direct » : l'image courante de l'horloge, puis le prochain IDR
        now_frame = int((time.monotonic() - self.t0) * self.fps) % len(self.aus)
        k = next((i for i in self.idr_index if i >= now_frame), self.idr_index[0])
        start = time.monotonic()
        sent = 0
        rng = random.Random(k)
        while gen == self._gen:
            if time.monotonic() < self._stall_until:
                time.sleep(0.05)
                start = time.monotonic() - sent / self.fps
                continue
            due = start + sent / self.fps
            delay = due - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            au = self.aus[k][0]
            pos = 0
            while pos < len(au):                    # découpage réseau irrégulier
                step = rng.randint(1, 3000)
                c.sendall(au[pos:pos + step])
                pos += step
            sent += 1
            k = (k + 1) % len(self.aus)


if __name__ == "__main__":
    pbs = FakePBS(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 7520)
    pbs.start()
    print(f"faux PBS sur 127.0.0.1:{pbs.port} ({len(pbs.aus)} images, {len(pbs.idr_index)} IDR)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
