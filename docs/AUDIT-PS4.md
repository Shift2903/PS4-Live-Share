# Audit technique — émetteur sur PS4 (firmware 14.00, GoldHEN)

Date : 14 décembre 2026. Ce document fait l'état des lieux et justifie l'architecture
de l'émetteur. Il ne redéfinit pas le flux : le contrat reste
[`SPEC-SOURCE.md`](SPEC-SOURCE.md), et tous les réglages de l'émetteur s'y conforment.

> **Rien n'a encore été exécuté sur la console.** Tout ce qui est marqué « testé »
> l'a été sur Windows (PC de développement). Les points « à vérifier sur PS4 » le restent
> tant qu'un essai réel n'a pas eu lieu.

## 1. Ce qui existe déjà : PBS-Payload

[PBS-Payload](https://github.com/seregonwar/PBS-Payload) (seregonwar, **GPL-3.0-or-later**,
v0.4.0) capture l'écran de la PS4 et de la PS5 avec l'**encodeur H.264 matériel** de la
console (service Avcap / RemotePlay). Étudié en lecture seule ; son dépôt et son code ne
sont pas modifiés.

| Point | Ce que dit PBS (README et sources) |
| --- | --- |
| PS4 14.00 | « validated on hardware » : découverte des adresses noyau à l'exécution, flux HTTP 720p terminé. 14.02, 11.00 et 6.72 aussi validés. |
| Résolution / cadence | 1280×720 à 60 i/s par défaut sur PS4 (`PBS_PS4_CAPTURE_HEIGHT 720`, `PBS_PS4_CAPTURE_FPS 60`) |
| Débit encodeur PS4 | **10 Mb/s fixe** (`PBS_PS4_DEFAULT_BITRATE_KBPS 10000`, sans option de lancement) |
| Sortie | `GET /video.h264` : H.264 Annex B brut, **SPS/PPS devant chaque IDR**, commence sur un IDR |
| Images clés | `POST /video/keyframe` force un IDR ; sinon rafraîchissement auto toutes les 2 s |
| Port | 7520 (ou le suivant libre sur 10 ports) ; services sans authentification, réseau local |
| Audio | coupé sur PS4 (convient : la spec est sans audio) |
| Lancement | `pbs-remote-stream.elf` via un chargeur d'ELF (elfldr, port 9021) |
| Compilation | LLVM clang + lld 18 et le SDK [`ps4-payload-dev/sdk`](https://github.com/ps4-payload-dev/sdk) (`orbis-clang`), sous Linux ou WSL |

Refaire la capture nous-mêmes voudrait dire reproduire la découverte des adresses du noyau,
les correctifs noyau et l'appel à Avcap, propres à chaque firmware : des mois de travail
pour un résultat que PBS fournit déjà, validé sur 14.00.

## 2. Architecture retenue

Deux programmes séparés sur la console, qui se parlent par une socket locale :

```
PS4 ─ Avcap (encodeur matériel)
       └─ PBS-Payload, inchangé ─ http://127.0.0.1:7520/video.h264  (H.264 Annex B)
                                   ▲ POST /video/keyframe chaque seconde
       └─ ps4-live-share.elf (ce projet, dossier emitter/)
            1. client HTTP local       → lit le H.264
            2. analyse H.264           → images, SPS/PPS, IDR, détection d'images B
            3. multiplexeur MPEG-TS    → PAT/PMT, PES, PCR, paquets de 188 octets
            4. client SRT chiffré      → 7 paquets TS = 1316 octets, AES, vers stream.ondewave.fr:8890
            5. reconnexion             → 1, 2, 4, 8, 10 s puis toutes les 10 s (SPEC §3)
```

Pourquoi ce découpage :

- **Licence respectée.** PBS tourne tel quel, téléchargé depuis ses versions officielles.
  Notre émetteur est un programme distinct qui lit son flux réseau : aucun code de PBS n'est
  copié ni lié. Notre code reste sous la licence du projet.
- **Aucun PC chez la joueuse.** Tout tourne sur la console ; seul le serveur reçoit le flux.
- **Le flux local ne sort pas de la console** : notre émetteur le lit sur 127.0.0.1.
  (PBS écoute aussi sur le réseau local, comme prévu par son auteur. Voir §5.)
- **Les modules 2 à 5 sont du C11 portable** : ils se compilent et se testent sur le PC,
  puis tels quels avec le SDK de la console.

## 3. Écarts avec la spec et réponses

| Exigence (SPEC-SOURCE.md) | PBS seul | Ce que fait l'émetteur |
| --- | --- | --- |
| H.264, 1280×720, 60 i/s | oui | vérifie le SPS au démarrage et le journalise |
| IDR toutes les 1 s | toutes les 2 s | demande un IDR chaque seconde (`POST /video/keyframe`) |
| SPS/PPS devant chaque IDR | oui | les remet depuis le cache s'ils manquent (testé) |
| 0 image B | probable (encodeur temps réel) | **à vérifier sur PS4** ; l'émetteur les détecte et le signale |
| MPEG-TS, sans audio | non (H.264 brut) | multiplexeur intégré (testé) |
| SRT appelant chiffré | non | client SRT intégré (à écrire, §4) |
| Reconnexion | non | boucle de reconnexion (à écrire) |
| **4,5 Mb/s** | **10 Mb/s fixe** | **point ouvert** : voir ci-dessous |

**Débit.** L'encodeur de la PS4 est réglé par PBS à 10 Mb/s, sans option pour le changer.
L'émetteur ne peut pas réencoder (pas d'encodeur logiciel viable sur la console à 720p60).
Trois issues possibles, à trancher quand on aura mesuré sur la console :

1. demander à l'auteur de PBS une option `bitrate=` sur PS4 (sa fonction interne accepte
   déjà 1 à 15 Mb/s) ;
2. compiler PBS soi-même avec une autre valeur. Ce serait une version modifiée : non retenu
   tant que la consigne interdit de modifier son code ;
3. accepter 10 Mb/s si l'envoi de la box de la joueuse le permet (à mesurer). Cela demande
   de mettre à jour SPEC-SOURCE.md, pas d'écrire une seconde spec.

## 4. Transport SRT : pas de bibliothèque toute faite

- **libsrt** (la référence) est en C++ et dépend d'OpenSSL ou mbedTLS. Elle n'est pas prévue
  pour Orbis ; la porter est risqué.
- **Choix : un appelant SRT minimal en C**, limité à ce dont MediaMTX a besoin :
  - poignée de main SRT v5 (induction puis conclusion) avec les extensions HSREQ, KMREQ et
    `streamid` ;
  - chiffrement AES-CTR (clé de 128 ou 256 bits selon le serveur) ;
  - clé de session emballée par AES Key Wrap (RFC 3394) ; clé d'emballage dérivée de la
    passphrase par PBKDF2-HMAC-SHA1 ;
  - mode « live » : horodatage, ACK, retransmission sur NAK, abandon des paquets en retard.
  - AES, SHA-1, HMAC et PBKDF2 écrits en C sans dépendance, vérifiés par les vecteurs de
    test officiels (FIPS 197, RFC 3394, RFC 6070).
- **Test sur le PC** contre MediaMTX 1.9.3 (le même banc que SERVEUR-LOUE.md §11) : le serveur doit
  accepter le flux chiffré et le refuser avec une fausse passphrase.

## 5. Sécurité

- `PUBLISH_PASS` et `SRT_PASSPHRASE` ne sont **jamais** dans le code ni dans le dépôt.
  Sur la console, l'émetteur les lira dans un fichier de réglages déposé à la main
  (par exemple `/data/ps4-live-share/config.ini`), jamais affiché dans les journaux.
- Les journaux n'écrivent ni la passphrase ni le `streamid` complet.
- PBS ouvre des services HTTP sans mot de passe sur le réseau local (comportement d'origine).
  La box de la joueuse ne doit pas rediriger le port 7520 vers Internet.

## 6. Ce qui dépend de la console (à faire plus tard, avec elle)

| Question | Comment trancher |
| --- | --- |
| Quel chargeur d'ELF tourne sur cette PS4 14.00 ? (voir §8.7 : aucune source officielle de GoldHEN ne cite 14.00) | Demander à la joueuse la version affichée par GoldHEN au démarrage, puis essayer d'envoyer un petit ELF sur le port 9090 (BinLoader de GoldHEN) ou 9021 (elfldr) |
| PBS démarre-t-il et sort-il bien du 720p60 ? | Lancer `pbs-remote-stream.elf`, ouvrir `http://<ip-ps4>:7520/` depuis un téléphone du même Wi-Fi |
| Images B, débit réel, IDR à la demande | Enregistrer 30 s de `/video.h264` et le passer à `ffprobe` |
| Notre `.elf` tourne-t-il à côté de PBS ? | Premier essai réel de l'émetteur |

## 7. Avancement des modules

| Module | État |
| --- | --- |
| Analyse H.264 (`emitter/src/h264.c`) | **testé sur Windows** : SPS, types de tranches, unités d'accès, découpage réseau quelconque, reprise sur IDR, remise des SPS/PPS |
| Multiplexeur MPEG-TS (`emitter/src/tsmux.c`) | **testé sur Windows** : 600 images identiques à l'original après décodage par ffmpeg ; PAT/PMT toutes les 100 ms, PCR à chaque image |
| Crypto (`emitter/src/crypto.c`) | **testé sur Windows** : 18 vecteurs officiels, 5 707 cas comparés à OpenSSL, auto-test au démarrage |
| Client SRT chiffré (`emitter/src/srt.c`) | **testé sur Windows contre MediaMTX 1.9.3 et comparé à ffmpeg/libsrt** (§8) ; 74 min sans coupure, débordement de l'horodatage compris |
| Reconnexion (`emitter/src/emitter.c`) | **testée sur Windows** : serveur coupé 7 s, nouveaux essais à 1, 2, 4, 8 s, reprise sur IDR |
| Couche système pour la console (`emitter/src/plat.c`, branche `__ORBIS__`) | **compile pour la cible `x86_64-scie-ps4` avec les en-têtes du SDK** (clang 22, sans avertissement) ; jamais lié ni exécuté sur PS4 |
| Lecteur PBS (`emitter/src/pbs.c`) et programme (`emitter/src/main.c`) | **testés sur Windows contre un faux PBS et MediaMTX** : coupure, 503, PBS absent ou figé, balayage des ports, image clé chaque seconde, arrêt propre, aussi sous UBSan |
| Payload `.elf` (`emitter/ps4/build.sh`) | **compilé et lié** avec le SDK sous LLVM 18.1.8 (comme PBS) et LLVM 22 : mêmes 58 imports, mêmes symboles ; ELF64 PIE, dépend de `libkernel_web`, `libSceLibcInternal`, `libSceNet`, tous ses symboles résolus ; **jamais lancé sur PS4** |
| Essai sur la PS4 | pas commencé |

Constat fait pendant les tests : MediaMTX ignore sans répondre une clé AES-256 si la
poignée de main n'annonce pas la taille de clé dans son champ « chiffrement » (libsrt le
fait). L'émetteur l'annonce toujours.

## 8. Audit du 15 décembre 2026

Relecture complète de l'émetteur avant la suite. Tout a été vérifié **sur Windows
uniquement**, sauf mention « cible PS4 » (compilation seule, sans exécution).

### 8.1 SRT et MediaMTX 1.9.3

- Poignée de main relevée octet par octet sur une vraie session ffmpeg/libsrt → MediaMTX, puis
  comparée à la nôtre par un analyseur Python indépendant (`tests/test_srt_interop.py`) :
  version 5, champ de chiffrement, extensions HSREQ/KMREQ/CONFIG, MTU 1500, fenêtre 8192,
  latence 200 ms, en-tête KM `12202901…0404` identiques. Seules différences : version libsrt
  annoncée (1.5.1 chez nous, 1.5.6 chez ffmpeg) et drapeaux HSREQ (`0x3f` / `0xbf` : le bit en
  plus de ffmpeg annonce qu'il sait aussi recevoir, sans objet pour un émetteur).
- Bibliothèque SRT de MediaMTX lue (gosrt 0.7.0) : son horloge de livraison part de
  l'horodatage de la poignée de main de l'appelant ; nos horodatages partent donc de 0, comme
  libsrt. **Débordement à 2³² µs (71,6 min) vérifié en vrai** : 74 min d'émission, une seule
  connexion, 2 145 423 paquets, 90 s relues autour du débordement sans erreur et identiques à
  la source (`tests/test_srt_long.py`).
- Débordement des numéros de séquence (2³¹) testé avec un départ forcé à 2³¹ − 2000.

### 8.2 Sécurité

| Point | Constat | Correction |
| --- | --- | --- |
| AES, CTR, Key Wrap, SHA-1, HMAC, PBKDF2 | justes sur 5 707 cas aléatoires comparés à OpenSSL/hashlib | auto-test au démarrage : en cas d'échec, aucune émission |
| PBKDF2 | sel de plus de 64 octets tronqué en silence | renvoie une erreur, vérifiée par l'appelant |
| Effacement des secrets | KEK, SEK, clé enveloppée et requête pas effacées sur tous les chemins d'erreur | effacés sur tous les chemins (`wipe:`) |
| Débordement de tampon | `streamid` long : écriture hors du paquet de poignée de main possible | tampon de 1024 octets et contrôle de longueur |
| Usure de la clé | aucune limite | arrêt propre après 2²⁵ paquets, nouvelle session = nouvelle clé |
| Hasard sur la console | `arc4random_buf` du SDK = ancien générateur RC4 de FreeBSD 9 | remplacé par le générateur du noyau (`KERN_ARND`), repli `/dev/urandom`, refus sinon |
| Journaux | aucun secret : vérifié dans les journaux de MediaMTX et de l'émetteur (0 occurrence) | — |
| Fichiers de test | secrets aléatoires écrits dans `emitter/build/` (ignoré), effacés en fin de test | — |
| AES par tables | pas à temps constant (fuite possible par le cache, sans intérêt pratique ici : personne d'autre ne lance de code sur la console pendant l'émission) | noté dans `crypto.h` |

Restent à savoir : ffmpeg (tests et `tests/local/simuler-source.ps1`) reçoit la passphrase dans
son URL, donc visible dans la liste des processus du PC qui le lance. C'est la seule façon de
la donner à ffmpeg ; l'émetteur, lui, la lit dans un fichier.

### 8.3 Comparaison avec ffmpeg/libsrt (même serveur, même source)

| Cas | ffmpeg/libsrt | Notre émetteur |
| --- | --- | --- |
| Connexion AES-128 / AES-256 | acceptée, flux déchiffré identique | idem |
| Mauvaise passphrase | refus, code 1002 | refus, code 1002 |
| Mauvais mot de passe de publication | refus, code 1002 | refus, code 1002 |
| 3 % de pertes | 114 paquets perdus, 116 renvoyés | 115 perdus, 120 renvoyés, flux intact |
| Fin propre | SHUTDOWN envoyé | SHUTDOWN envoyé |
| Serveur coupé | ffmpeg s'arrête (la boucle de `simuler-source.ps1` le relance) | se reconnecte seul, repart sur un IDR |

MediaMTX renvoie le même code 1002 pour les deux refus : l'émetteur ne peut pas savoir lequel
des deux secrets est faux, ffmpeg non plus.

### 8.4 MPEG-TS

Corrigé : PAT/PMT ajoutés **toutes les 100 ms** et plus seulement devant les IDR (norme
TR 101 290) ; PTS calés sur une grille 60 i/s (ffmpeg signalait un PTS en double à la fin d'un
envoi). Vérifié : PID 0 / 0x1000 / 0x100, type 0x1B, PCR sur la vidéo à chaque image (écart
max 16,7 ms, limite 40 ms), compteurs de continuité, indicateur d'accès aléatoire sur chaque
IDR, SPS/PPS devant chaque IDR, PES alignés avec PTS seul (pas d'images B, donc DTS = PTS).
MediaMTX publie et relit le flux sans erreur.

### 8.5 Interface de PBS-Payload (lue, non modifiée)

| Besoin | Ce que fait PBS (`payload/src/common/http/server.c`) |
| --- | --- |
| Lire le flux | `GET /video.h264` sur `127.0.0.1:<port>` (7520, sinon les 10 suivants) : réponse `200` sans longueur, `Connection: close`, Annex B qui commence sur un IDR, SPS/PPS devant chaque IDR |
| Fin du flux | PBS ferme la connexion quand l'encodeur redémarre (changement de génération) ou si le lecteur est trop lent (64 images d'avance perdues) : il faut relire en boucle, en repartant sur un IDR |
| Image clé | `POST /video/keyframe` (réponse `{}`) ; PBS en redemande aussi seul après 2 s sans IDR |
| Places | 8 lecteurs média au plus, sinon `503 Busy` : attendre puis réessayer |
| Lenteur | envoi bloquant 5 s maximum, tampon d'envoi de 64 Ko : l'émetteur doit lire sans s'arrêter (fil dédié) |

### 8.6 Portage sur la console (Orbis)

- Cible compilée : `x86_64-scie-ps4`, en-têtes FreeBSD 9.3 du SDK `ps4-payload-dev/sdk`,
  mêmes options que `orbis-clang` : **0 erreur, 0 avertissement** (`run_all.py`, variable
  `PS4_SDK_SRC`). La définition `__ORBIS__` choisit la branche console de `plat.c`.
- Fonctions appelées par l'émetteur : toutes fournies par le SDK (libc du SDK, ou bibliothèques
  système `libkernel` / `libSceNet` / `libSceLibcInternal`), la plupart déjà utilisées par PBS
  sur 14.00 : sockets, `select`, `fcntl`, `clock_gettime`, `nanosleep`, `sysctl`, `signal`.
- Adaptations faites : hasard du noyau (§8.2) ; `SIGPIPE` ignoré pour qu'une fermeture par PBS
  ne tue pas le payload ; `getaddrinfo` du SDK = résolveur Sony (`sceNetResolverStartNtoa`),
  IPv4 seulement, ce qui suffit.
- Reste à faire : l'édition de liens (SDK compilé sous Linux ou WSL) et l'essai réel.

### 8.7 GoldHEN et firmware 14.00 : ce qui est sûr, ce qui ne l'est pas

| Source | Ce qu'elle dit |
| --- | --- |
| Dépôt officiel GoldHEN (GitHub, releases) | dernière version publiée : **2.4b18 (octobre 2024)**, sans mention de 14.00. BinLoader sur le port **9090** |
| Sites d'actualité (non officiels) | annoncent une version **2.4b18.13 « avec 14.00 »** chargée par une faille du navigateur, et se contredisent sur sa stabilité |
| PBS-Payload | « validated on hardware » sur 14.00 et 14.02, chargé par un chargeur d'ELF |
| SDK `ps4-payload-dev` | 14.00 dans la liste, **non confirmé** par ses auteurs ; chargeur `elfldr` sur le port 9021 |

Conclusion : rien d'officiel ne confirme GoldHEN sur 14.00 ; on ne le suppose donc pas. Il
faudra relever sur la console la version affichée par GoldHEN et le port qui accepte un ELF
(9090 ou 9021) avant le premier essai.

