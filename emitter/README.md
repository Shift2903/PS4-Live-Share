# Émetteur PS4 (en cours)

Programme qui tournera sur la PS4 : il lit le H.264 produit localement par PBS-Payload,
le met en MPEG-TS et l'envoie en SRT chiffré au serveur, avec reconnexion automatique.
Architecture et raisons : [`docs/AUDIT-PS4.md`](../docs/AUDIT-PS4.md). Contrat du flux :
[`docs/SPEC-SOURCE.md`](../docs/SPEC-SOURCE.md).

**État : le programme complet est écrit et testé sur Windows. Il comprend la lecture de PBS,
la conversion H.264 → MPEG-TS, l'envoi en SRT chiffré et la reconnexion. Les tests tournent
contre un vrai MediaMTX 1.9.3, avec un faux PBS, des coupures et un réseau dégradé.
Le payload `.elf` (v0.2) a tourné 30 min sur la console le 15/12/2026.** La version 0.3, plus
résistante aux trous de Wi-Fi, a tenu 30 min le 16/12 sans coupure de session (écran d'accueil).
C'est le correctif `v0.3/v0.3.patch`, à appliquer sur ce dossier ; il n'est pas encore intégré.

## Contenu

| Fichier | Rôle |
| --- | --- |
| `src/h264.c` | Découpe Annex B, unités d'accès, lecture du SPS, type des tranches, SPS/PPS remis devant chaque IDR |
| `src/tsmux.c` | MPEG-TS : PAT/PMT devant chaque IDR et toutes les 100 ms, PES vidéo, PCR, paquets de 188 octets |
| `src/crypto.c` | AES-128/192/256, AES-CTR façon SRT, Key Wrap (RFC 3394), SHA-1, HMAC, PBKDF2 |
| `src/srt.c` | Appelant SRT v5 : poignée de main avec HSREQ, KMREQ et streamid, données chiffrées, ACKACK, retransmission sur NAK, keepalive, détection de coupure |
| `src/emitter.c` | Chaîne complète : 7 paquets TS par paquet SRT, départ sur IDR, reconnexion 1-2-4-8-10 s |
| `src/pbs.c` | Lecteur du flux local de PBS-Payload : `GET /video.h264`, `POST /video/keyframe`, balayage des ports 7520-7529, nouvel essai sur coupure, 503 ou blocage |
| `src/main.c` | Programme de l'émetteur : PBS → MPEG-TS → SRT, image clé chaque seconde, arrêt propre par fichier d'arrêt |
| `ps4/build.sh` | Compilation du payload `.elf` avec le SDK `ps4-payload-dev/sdk` (Linux, WSL ou MSYS2) |
| `ps4/PROTOCOLE-TEST.md` | Premier essai sur la console, étape par étape et réversible |
| `ps4/sonder-ps4.ps1`, `ps4/envoyer-elf.ps1` | Sonde des ports de la console (lecture seule) ; envoi d'un `.elf` au chargeur |
| `ps4/config.example.ini` | Modèle de réglages pour la console, sans secret |
| `src/config.c` | Lecture des réglages `CLÉ=valeur` (secrets compris) depuis un fichier, jamais depuis le code |
| `src/plat.c` | Sockets, horloge et hasard : Windows (tests) et POSIX/BSD/Orbis (console : **compile pour la cible PS4, jamais exécuté**) |
| `tests/` | Outils et scripts de test (voir plus bas) |
| `tests/banc_local.py` | Banc local : faux PBS → émetteur → MediaMTX local → site, ou préparation du premier essai console contre le PC (`--console`) |
| `tests/mesure_pc.py` | Mémoire, processeur et handles de l'émetteur sur 5 min, **sur PC seulement** |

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
| Crypto différentielle (`test_crypto_diff.py`) | 5 707 cas aléatoires (graine fixe) comparés à OpenSSL et hashlib |
| Cible PS4 (dans `run_all.py`) | si `PS4_SDK_SRC` pointe vers les sources du SDK `ps4-payload-dev/sdk` et que `clang` est installé dans MSYS2 : compilation de `src/` pour `x86_64-scie-ps4`, sans avertissement |
| SRT (`test_srt_mediamtx.py`) | contre MediaMTX configuré avec `cloud/mediamtx.template.yml` et des secrets aléatoires : publication AES-128 relue en RTSP identique à la source ; mauvaise passphrase et mauvais mot de passe refusés ; AES-256 ; 3 % de pertes réparées par retransmission ; serveur coupé 7 s puis reconnexion (délais 1, 2, 4, 8 s) ; débordement des numéros de séquence |
| Interopérabilité (`test_srt_interop.py`) | ffmpeg/libsrt et notre émetteur face au même MediaMTX, paquets capturés et déchiffrés par un analyseur Python indépendant : poignée de main, en-têtes, refus, pertes, coupure |
| Programme complet (`test_pbs_e2e.py`, faux PBS `fake_pbs.py`) | flux relu identique à la source, image clé ~1/s, PBS sur un autre port, coupure de PBS, 503, PBS absent puis lancé, PBS figé, serveur SRT redémarré, arrêt propre, réponses invalides, réglages invalides, aucun secret dans les journaux ; passe aussi compilé avec UBSan (`PLS_EXE=…`) |
| Coupures et réseau dégradé (`test_reseau.py`, relais UDP `NetSim`) | coupure de 2 s et de 12 s, puis reconnexion seule ; 5 % de pertes dans chaque sens, doublons et gigue de 40 ± 25 ms, flux décodé sans erreur ; ligne saturée ; serveur introuvable, port fermé, mauvaise passphrase : message clair, essais espacés, pas de plantage |
| Longue durée (`test_srt_long.py`, à part, 74 min) | une seule connexion sur 74 min, débordement de l'horodatage SRT (71,6 min) relu sans erreur |

Tout ce qui est compilé ou généré va dans `emitter/build/` (ignoré par Git), secrets de test
compris.

## Mesures sur PC (pas des mesures PS4)

Faites avec `tests/mesure_pc.py` sur un PC Windows 10 à processeur Intel de 7e génération
(famille 6, modèle 158), pendant 5 min à 60 i/s, avec une coupure du serveur de 8 s à
mi-parcours. Processeur, système, allocateur et pile réseau ne sont pas ceux de la console :
ces chiffres servent à repérer une fuite ou un coût anormal. Ils ne prédisent pas le
comportement sur PS4.

| Mesure | Valeur |
| --- | --- |
| Mémoire privée | 10,2 Mio, stable : −12 Ko/min entre 30 s et 5 min, donc pas de fuite |
| Pic de mémoire de travail | 13,2 Mio |
| Processeur | 1,25 % d'un cœur (conversion, chiffrement AES, envoi) |
| Handles | 69 au début, 69 à la fin (pas de fuite de socket) |

Sur la console, la mémoire statique est d'environ 9,5 Mio : le tampon de retransmission
SRT fait 4096 paquets. Le démarrage du SDK la met à zéro, elle est donc toute occupée.

## Limites réseau mesurées (relais `NetSim`, MediaMTX 1.9.3)

| Conditions | Latence 200 ms | Latence 500 ms |
| --- | --- | --- |
| 1 % de pertes par sens, 10 ± 5 ms | aucune image perdue | — |
| 5 % de pertes par sens, 1 % de doublons, 40 ± 25 ms | **images perdues** à chaque essai, chez nous comme chez ffmpeg/libsrt | images perdues dans 4 essais sur 6 (1 ou 2 groupes d'images sur 15 s), jamais de coupure |
| Coupure de 2 s | MediaMTX ferme la session au bout d'environ 2 s ; reconnexion automatique, environ 1 s après la détection | — |
| Coupure de 12 s | coupure détectée en 3 s ; image revenue environ 4 s après le retour du réseau | — |

Si le Wi-Fi de la console perd beaucoup de paquets, monter `SRT_LATENCY_MS` jusqu'à 500,
le maximum prévu par `docs/SPEC-SOURCE.md`. Cela réduit les pertes d'images sans les
supprimer.

Piste d'amélioration, non faite : renvoyer de soi-même un paquet qui n'a pas été
acquitté. Aujourd'hui, l'émetteur ne retransmet que sur demande (NAK), et une demande
perdue fait donc perdre le paquet.

## Compiler le payload pour la console

1. Compiler et installer le SDK [`ps4-payload-dev/sdk`](https://github.com/ps4-payload-dev/sdk)
   (`make` puis `make DESTDIR=<dossier> install`). Il demande LLVM (clang, lld, llvm-config) et `make`.
   Sous Windows, MSYS2 suffit (paquets `mingw-w64-ucrt-x86_64-clang`, `-lld`, `-llvm`, `make`) ;
   les liens symboliques de l'installation y deviennent des copies, sans conséquence.
2. Dans le bash de Linux, de WSL ou de MSYS2 :

```bash
PS4_PAYLOAD_SDK=<dossier> bash emitter/ps4/build.sh
```

`PS4_OUT=<dossier>` change le dossier de sortie. Sous Windows, LLVM 18 (la version utilisée par
PBS) s'obtient sans droits administrateur en extrayant l'installeur officiel
`LLVM-18.1.8-win64.exe` avec 7-Zip. Il faut aussi un petit `llvm-config-18` qui donne son
dossier `bin`.

Sortie : `emitter/build/ps4/ps4-live-share.elf`, un ELF64 PIE qui ne dépend que de
`libkernel_web.sprx`, `libSceLibcInternal.sprx` et `libSceNet.sprx`. **Il n'a pas encore
tourné sur une console** : voir `ps4/PROTOCOLE-TEST.md`.

