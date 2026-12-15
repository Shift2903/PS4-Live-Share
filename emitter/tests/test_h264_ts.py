#!/usr/bin/env python3
"""Tests des modules H.264 et MPEG-TS de l'émetteur, sur le PC.

Génère des flux H.264 de référence avec ffmpeg (mêmes réglages que
tests/local/simuler-source.ps1), les passe dans h264_to_ts (code de l'émetteur),
puis vérifie le MPEG-TS produit :
  - structure : paquets de 188 octets, octet de synchro, compteurs de continuité,
    CRC des tables PAT/PMT, PCR devant chaque image, PTS régulières (1500 tops) ;
  - conformité à docs/SPEC-SOURCE.md : 1280x720, 60 i/s, IDR toutes les 60 images,
    aucune image B, SPS/PPS devant chaque IDR, une seule piste, pas d'audio ;
  - fidélité : les images décodées depuis le TS sont identiques, octet pour octet,
    à celles décodées depuis le H.264 d'origine (framemd5 de ffmpeg).
Code de sortie = nombre d'échecs. Ces tests tournent sur Windows : ils ne disent
rien du comportement sur la console.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / "build" / "host"
REF = BUILD / "ref"
GCC_DIRS = [r"C:\msys64\ucrt64\bin", "/c/msys64/ucrt64/bin"]

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  [OK]     " if cond else "  [ECHEC]  ") + msg)
    if not cond:
        fails += 1


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def find_gcc() -> str:
    for d in GCC_DIRS:
        p = Path(d) / ("gcc.exe" if os.name == "nt" else "gcc")
        if p.exists():
            return str(p)
    g = shutil.which("gcc") or shutil.which("cc")
    if not g:
        sys.exit("gcc introuvable (MSYS2 ucrt64 attendu dans C:\\msys64).")
    return g


def build() -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    exe = BUILD / ("h264_to_ts.exe" if os.name == "nt" else "h264_to_ts")
    gcc = find_gcc()
    env = dict(os.environ, PATH=str(Path(gcc).parent) + os.pathsep + os.environ.get("PATH", ""))
    r = run([gcc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
             str(HERE / "h264_to_ts.c"), str(ROOT / "src" / "h264.c"), str(ROOT / "src" / "tsmux.c"),
             "-o", str(exe)], env=env)
    if r.returncode:
        print(r.stdout, r.stderr)
        sys.exit("échec de compilation")
    return exe


X264_SPEC = ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-profile:v", "high",
             "-bf", "0", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
             "-b:v", "4500k", "-maxrate", "4500k", "-bufsize", "2250k", "-pix_fmt", "yuv420p"]


def make_ref(name: str, extra: list[str], size: str = "1280x720", seconds: int = 10) -> Path:
    out = REF / f"{name}.h264"
    if not out.exists():
        REF.mkdir(parents=True, exist_ok=True)
        r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                 "-i", f"testsrc2=size={size}:rate=60", "-t", str(seconds), *extra,
                 "-an", "-f", "h264", str(out)])
        if r.returncode:
            sys.exit(f"ffmpeg a échoué pour {name} : {r.stderr}")
    return out


# ---------------------------------------------------------------- analyse du TS
def crc32_mpeg(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


def parse_ts(path: Path) -> dict:
    data = path.read_bytes()
    res = {"size_ok": len(data) % 188 == 0, "sync_ok": True, "cc_errors": 0, "pids": set(), "pat_pts": [],
           "pcr": [], "pes_flags_bad": 0,
           "pat": 0, "pmt": 0, "crc_bad": 0, "pes": 0, "pcr_missing": 0, "pts": [], "pcr_after_pts": 0,
           "rai": 0, "stream_types": set()}
    cc: dict[int, int] = {}
    for off in range(0, len(data) - len(data) % 188, 188):
        p = data[off:off + 188]
        if p[0] != 0x47:
            res["sync_ok"] = False
            continue
        pusi = bool(p[1] & 0x40)
        pid = ((p[1] & 0x1F) << 8) | p[2]
        afc = (p[3] >> 4) & 3
        c = p[3] & 0x0F
        res["pids"].add(pid)
        if afc & 1:
            if pid in cc and c != (cc[pid] + 1) & 0x0F:
                res["cc_errors"] += 1
            cc[pid] = c
        pos = 4
        pcr = None
        if afc & 2:
            alen = p[4]
            if alen and p[5] & 0x10:
                b = p[6:12]
                pcr = (b[0] << 25) | (b[1] << 17) | (b[2] << 9) | (b[3] << 1) | (b[4] >> 7)
            if alen and p[5] & 0x40:
                res["rai"] += 1
            pos = 5 + alen
        payload = p[pos:]
        if pid in (0, 0x1000) and pusi:
            sec = payload[1 + payload[0]:]
            slen = ((sec[1] & 0x0F) << 8) | sec[2]
            whole = sec[:3 + slen]
            if crc32_mpeg(whole[:-4]) != int.from_bytes(whole[-4:], "big"):
                res["crc_bad"] += 1
            if pid == 0:
                res["pat"] += 1
                res["pat_pts"].append(len(res["pts"]))   # nombre d'images vues à ce moment
            else:
                res["pmt"] += 1
                i = 12 + (((sec[10] & 0x0F) << 8) | sec[11])
                while i < 3 + slen - 4:
                    res["stream_types"].add((sec[i], ((sec[i + 1] & 0x1F) << 8) | sec[i + 2]))
                    i += 5 + (((sec[i + 3] & 0x0F) << 8) | sec[i + 4])
        if pid == 0x100 and pusi:
            res["pes"] += 1
            if pcr is None:
                res["pcr_missing"] += 1
            else:
                res["pcr"].append(pcr)
            # PES vidéo : longueur 0 (permise pour la vidéo), '10', alignement, PTS seule (pas de B)
            if payload[:4] == b"\x00\x00\x01\xe0" and (payload[4:6] != b"\0\0" or payload[6] & 0xC0 != 0x80
                                                         or payload[7] & 0xC0 != 0x80):
                res["pes_flags_bad"] += 1
            if payload[:4] == b"\x00\x00\x01\xe0" and payload[7] & 0x80:
                t = payload[9:14]
                pts = ((t[0] >> 1) & 7) << 30 | t[1] << 22 | (t[2] >> 1) << 15 | t[3] << 7 | t[4] >> 1
                res["pts"].append(pts)
                if pcr is not None and pcr > pts:
                    res["pcr_after_pts"] += 1
    return res


def strip_repeated_headers(src: Path, dst: Path) -> None:
    """Garde le premier SPS et le premier PPS, retire les suivants (source « avare »)."""
    data = src.read_bytes()
    starts = []
    i = data.find(b"\x00\x00\x01")
    while i >= 0:
        starts.append(i)
        i = data.find(b"\x00\x00\x01", i + 3)
    out, seen = bytearray(), set()
    for k, st in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(data)
        nal_type = data[st + 3] & 0x1F
        if nal_type in (7, 8):
            if nal_type in seen:
                continue
            seen.add(nal_type)
        out += b"\x00" + data[st:end]
    dst.write_bytes(bytes(out))


def ffprobe_frames(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
             "-show_entries", "stream=codec_name,width,height,r_frame_rate,has_b_frames,nb_read_frames,profile",
             "-show_entries", "packet=flags", "-of", "json", str(path)])
    j = json.loads(r.stdout or "{}")
    keys = [i for i, p in enumerate(j.get("packets", [])) if "K" in p.get("flags", "")]
    r2 = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(path)])
    types = [st.get("codec_type") for st in json.loads(r2.stdout or "{}").get("streams", [])]
    return {"stream": (j.get("streams") or [{}])[0], "keys": keys, "types": types}


def framemd5(path: Path) -> list[str]:
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-f", "framemd5", "-"])
    return [ln.split(",")[-1].strip() for ln in r.stdout.splitlines() if ln and not ln.startswith("#")]


def decode_errors(path: Path) -> str:
    return run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"]).stderr.strip()


def convert(exe: Path, src: Path, name: str, seed: int = 1) -> tuple[dict, Path]:
    out = BUILD / f"{name}.ts"
    r = run([str(exe), str(src), str(out), str(seed)])
    if r.returncode:
        sys.exit(f"h264_to_ts a échoué : {r.stderr}")
    return json.loads(r.stdout), out


def common_ts_checks(ts: dict, stats: dict, n_frames: int) -> None:
    check(ts["size_ok"] and ts["sync_ok"], "paquets de 188 octets, octet de synchro 0x47 partout")
    check(ts["cc_errors"] == 0, f"compteurs de continuité sans saut ({ts['cc_errors']} erreur)")
    check(ts["crc_bad"] == 0 and ts["pat"] >= 1 and ts["pmt"] == ts["pat"], f"PAT/PMT présentes ({ts['pat']} de chaque), CRC valides")
    check(ts["stream_types"] == {(0x1B, 0x100)}, "une seule piste : H.264 (type 0x1B) sur le PID 0x100")
    check(ts["pids"] <= {0, 0x1000, 0x100}, "aucun autre PID (pas d'audio)")
    check(ts["pes"] == n_frames and ts["pcr_missing"] == 0, f"une PES par image ({ts['pes']}), PCR dans chacune")
    d = [b - a for a, b in zip(ts["pts"], ts["pts"][1:])]
    check(bool(d) and all(x == 1500 for x in d), "PTS régulières : 1500 tops à 90 kHz (60 i/s)")
    check(ts["pcr_after_pts"] == 0, "PCR toujours avant la PTS")
    check(ts["rai"] == stats["idrs"], f"indicateur d'accès aléatoire sur chaque IDR ({ts['rai']})")
    check(stats["oversize"] == 0, "aucune image tronquée")
    check(ts["pes_flags_bad"] == 0, "en-têtes PES : longueur 0, PTS seule (DTS = PTS, sans images B)")
    gaps = [b - a for a, b in zip(ts["pat_pts"], ts["pat_pts"][1:])]
    check(bool(gaps) and max(gaps) <= 6, f"PAT/PMT au moins toutes les 6 images (100 ms) : écart max {max(gaps) if gaps else '?'} images")
    pcr_d = [b - a for a, b in zip(ts["pcr"], ts["pcr"][1:])]
    check(bool(pcr_d) and min(pcr_d) > 0 and max(pcr_d) <= 40 * 90,
          f"PCR croissante, écart max {max(pcr_d) / 90 if pcr_d else 0:.1f} ms (TR 101 290 : ≤ 40 ms)")


def main() -> int:
    exe = build()
    print(f"Outil compilé : {exe}")

    print("\n1. Flux conforme à la spec (réglages de simuler-source.ps1), 10 s")
    src = make_ref("spec", [*X264_SPEC, "-x264-params", "repeat-headers=1"])
    stats, out = convert(exe, src, "spec", seed=1)
    ts, pr = parse_ts(out), ffprobe_frames(out)
    common_ts_checks(ts, stats, 600)
    s = pr["stream"]
    check(stats["aus"] == 600 and int(s.get("nb_read_frames", 0)) == 600, f"600 images ({stats['aus']} assemblées, {s.get('nb_read_frames')} lues par ffprobe)")
    check((stats["width"], stats["height"]) == (1280, 720) and (s.get("width"), s.get("height")) == (1280, 720), "SPS lu : 1280x720, comme ffprobe")
    check(stats["profile"] == 100 and stats["level"] <= 42, f"profil High (100), niveau {stats['level']} ≤ 4.2")
    check(s.get("r_frame_rate") == "60/1", f"cadence {s.get('r_frame_rate')}")
    check(stats["idr_frames"] == list(range(0, 600, 60)) and pr["keys"] == list(range(0, 600, 60)), "IDR toutes les 60 images (1 s), vus par l'émetteur et par ffprobe")
    check(stats["b_slices"] == 0 and s.get("has_b_frames") == 0, "aucune image B")
    check(stats["params_added"] == 0, "SPS/PPS déjà présents devant chaque IDR : rien à ajouter")
    check(pr["types"] == ["video"], "ffprobe ne voit qu'une piste vidéo")
    check(decode_errors(out) == "", "décodage du TS sans aucune erreur")
    ref_md5, ts_md5 = framemd5(src), framemd5(out)
    check(len(ref_md5) == 600 and ref_md5 == ts_md5, "images décodées identiques à l'original (framemd5, 600/600)")

    print("\n2. Même flux, découpage réseau différent (5 graines)")
    same = all(convert(exe, src, f"spec_seed{k}", seed=k)[1].read_bytes() == out.read_bytes() for k in (2, 3, 7, 42, 99))
    check(same, "TS identique octet pour octet quel que soit le découpage des données")

    print("\n3. Source qui n'envoie SPS/PPS qu'au début")
    src = REF / "no_repeat.h264"
    strip_repeated_headers(make_ref("spec", [*X264_SPEC, "-x264-params", "repeat-headers=1"]), src)
    check(src.read_bytes().count(b"\x00\x00\x01\x67") == 1, "source de test : un seul SPS, au début")
    stats, out = convert(exe, src, "no_repeat")
    ts = parse_ts(out)
    common_ts_checks(ts, stats, 600)
    check(stats["params_added"] == 9, f"SPS/PPS remis devant les 9 IDR suivants ({stats['params_added']})")
    # Lire le TS à partir du 4e IDR seulement (comme un spectateur qui arrive en cours) :
    data = out.read_bytes()
    third_idr = [i for i in range(0, len(data), 188) if data[i + 3] & 0x20 and data[i + 4] > 0 and data[i + 5] & 0x40][3]
    tail = BUILD / "no_repeat_tail.ts"
    tail.write_bytes(data[third_idr - 2 * 188:])        # PAT + PMT + IDR
    check(decode_errors(tail) == "" and len(framemd5(tail)) == 600 - 180,
          "lecture prise en cours de route (4e IDR) : décodable sans erreur, 420 images")

    print("\n4. Source avec images B (interdites par la spec)")
    src = make_ref("bframes", ["-c:v", "libx264", "-preset", "veryfast", "-bf", "2", "-g", "60", "-b:v", "4500k", "-pix_fmt", "yuv420p"])
    stats, _ = convert(exe, src, "bframes")
    check(stats["b_slices"] > 0 and stats["b_aus"] > 0, f"images B détectées ({stats['b_aus']}) : l'émetteur pourra le signaler")

    print("\n5. Flux qui commence au milieu d'un GOP (connexion en cours de route)")
    full = (REF / "spec.h264").read_bytes()
    cut = REF / "midgop.h264"
    cut.write_bytes(full[len(full) // 3 + 1234:])
    stats, out = convert(exe, cut, "midgop")
    pr = ffprobe_frames(out)
    check(stats["waiting_drops"] > 0 and stats["idr_frames"][:1] == [0], f"images avant le 1er IDR écartées ({stats['waiting_drops']}), le TS commence par un IDR")
    check(decode_errors(out) == "" and pr["keys"][:1] == [0], "décodage sans erreur dès la 1re image")

    print("\n6. SPS avec rognage (1080p) et profil Baseline")
    src = make_ref("base1080", ["-c:v", "libx264", "-preset", "ultrafast", "-profile:v", "baseline", "-g", "60",
                                "-b:v", "6000k", "-pix_fmt", "yuv420p"], size="1920x1080", seconds=2)
    stats, out = convert(exe, src, "base1080")
    check((stats["width"], stats["height"]) == (1920, 1080) and stats["profile"] == 66, f"1920x1080 lu malgré le rognage (1088 -> 1080), profil {stats['profile']}")
    check(framemd5(src) == framemd5(out), "images identiques à l'original")

    print("\nRésultat : aucun échec." if fails == 0 else f"\nRésultat : {fails} échec(s).")
    return fails


if __name__ == "__main__":
    sys.exit(main())
