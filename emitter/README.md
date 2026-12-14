# Émetteur PS4 (en cours)

Programme qui tournera sur la PS4 : il lit le H.264 produit localement par PBS-Payload,
le met en MPEG-TS et l'envoie en SRT chiffré au serveur, avec reconnexion automatique.
Architecture et raisons : [`docs/AUDIT-PS4.md`](../docs/AUDIT-PS4.md). Contrat du flux :
[`docs/SPEC-SOURCE.md`](../docs/SPEC-SOURCE.md).

**État : la chaîne H.264 → MPEG-TS → SRT chiffré → reconnexion est écrite et testée sur
Windows, contre un vrai MediaMTX 1.9.3. Rien n'a encore tourné sur la console** (il reste le
client HTTP vers PBS, le programme console et la compilation `.elf`).

## Contenu

| Fichier | Rôle |
| --- | --- |
| `src/h264.c` | Découpe Annex B, unités d'accès, lecture du SPS, type des tranches, SPS/PPS remis devant chaque IDR |
| `src/tsmux.c` | MPEG-TS : PAT/PMT devant chaque IDR, PES vidéo, PCR, paquets de 188 octets |
| `src/crypto.c` | AES-128/192/256, AES-CTR façon SRT, Key Wrap (RFC 3394), SHA-1, HMAC, PBKDF2 |
| `src/srt.c` | Appelant SRT v5 : poignée de main avec HSREQ, KMREQ et streamid, données chiffrées, ACKACK, retransmission sur NAK, keepalive, détection de coupure |
| `src/emitter.c` | Chaîne complète : 7 paquets TS par paquet SRT, départ sur IDR, reconnexion 1-2-4-8-10 s |
| `src/config.c` | Lecture des réglages `CLÉ=valeur` (secrets compris) depuis un fichier, jamais depuis le code |
| `src/plat.c` | Sockets, horloge et hasard : Windows (tests) et POSIX/BSD (console, **non essayé**) |
| `tests/` | Outils et scripts de test (voir plus bas) |

C11 sans dépendance externe ni allocation dynamique dans la chaîne, pour compiler tel quel
avec le SDK de la console.

## Réglages (fichier, jamais dans le dépôt)

```ini
SERVER_HOST=stream.ondewave.fr
SERVER_PORT=8890
PUBLISH_PASS=<valeur de secrets.txt>
SRT_PASSPHRASE=<valeur de secrets.txt>
SRT_KEY_LEN=16        # facultatif : 16, 24 ou 32
SRT_LATENCY_MS=200    # facultatif
PBS_PORT=7520         # facultatif
```

Les journaux n'affichent jamais la passphrase ni le `streamid`.

## Lancer les tests (Windows)

Prérequis : MSYS2 avec `gcc` (`C:\msys64\ucrt64\bin`), Python 3, `ffmpeg`/`ffprobe` dans le
PATH, et pour le test SRT un `mediamtx.exe` 1.9.3.

```powershell
python emitter\tests\run_all.py C:\chemin\vers\mediamtx.exe
```

| Suite | Ce qui est vérifié |
| --- | --- |
| Crypto (`test_crypto.c`) | 18 vecteurs officiels : FIPS 197, SP 800-38A, RFC 3394, FIPS 180, RFC 2202, RFC 6070 |
| H.264 + MPEG-TS (`test_h264_ts.py`) | structure TS, 1280×720, 60 i/s, IDR toutes les 60 images, sans B, SPS/PPS remis, découpage quelconque, départ en cours de route, **images identiques à l'original** |
| SRT (`test_srt_mediamtx.py`) | contre MediaMTX configuré avec `cloud/mediamtx.template.yml` et des secrets aléatoires : publication AES-128 relue en RTSP identique à la source ; mauvaise passphrase et mauvais mot de passe refusés ; AES-256 ; 3 % de pertes réparées par retransmission ; serveur coupé 7 s puis reconnexion (délais 1, 2, 4, 8 s) |

Tout ce qui est compilé ou généré va dans `emitter/build/` (ignoré par Git), secrets de test
compris.
