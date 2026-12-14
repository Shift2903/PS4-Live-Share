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
- **Test sur le PC** contre MediaMTX 1.9.3 (le même banc que README §11) : le serveur doit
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
| Quel chargeur d'ELF tourne sur cette PS4 14.00 ? Aucune version de GoldHEN annonçant 14.00 n'a été trouvée sur la page officielle ; PBS dit l'avoir validé sur 14.00. | Demander à la joueuse le menu affiché (GoldHEN, elfldr…) et sa version |
| PBS démarre-t-il et sort-il bien du 720p60 ? | Lancer `pbs-remote-stream.elf`, ouvrir `http://<ip-ps4>:7520/` depuis un téléphone du même Wi-Fi |
| Images B, débit réel, IDR à la demande | Enregistrer 30 s de `/video.h264` et le passer à `ffprobe` |
| Notre `.elf` tourne-t-il à côté de PBS ? | Premier essai réel de l'émetteur |

## 7. Avancement des modules

| Module | État |
| --- | --- |
| Analyse H.264 (`emitter/src/h264.c`) | **testé sur Windows** : SPS, types de tranches, unités d'accès, découpage réseau quelconque, reprise sur IDR, remise des SPS/PPS |
| Multiplexeur MPEG-TS (`emitter/src/tsmux.c`) | **testé sur Windows** : 600 images identiques à l'original après décodage par ffmpeg |
| Crypto (`emitter/src/crypto.c`) | **testé sur Windows** : 18 vecteurs officiels |
| Client SRT chiffré (`emitter/src/srt.c`) | **testé sur Windows contre MediaMTX 1.9.3** : AES-128 et AES-256 acceptés, fausse passphrase et faux mot de passe refusés, 3 % de pertes réparées, flux relu identique à la source |
| Reconnexion (`emitter/src/emitter.c`) | **testée sur Windows** : serveur coupé 7 s, nouveaux essais à 1, 2, 4, 8 s, reprise sur IDR |
| Client HTTP local vers PBS | à écrire |
| Programme console + compilation `.elf` | à écrire (nécessite le SDK PS4 sous WSL ou Linux) ; la partie POSIX de `plat.c` (DNS, `arc4random_buf`, sockets) n'a jamais été compilée pour la console |
| Essai sur la PS4 | pas commencé |

Constat fait pendant les tests : MediaMTX ignore sans répondre une clé AES-256 si la
poignée de main n'annonce pas la taille de clé dans son champ « chiffrement » (libsrt le
fait). L'émetteur l'annonce toujours.
