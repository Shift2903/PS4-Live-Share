# Premier essai sur la console : protocole progressif et réversible

**État :** `ps4-live-share.elf` (v0.2) est compilé et audité (`AUDIT-ELF.md`) et a passé tous
les tests sur PC. Il **n'a jamais tourné sur une PS4**. Rien de ce qui suit n'a encore été fait.

Chaque étape ne se fait que si la précédente a réussi, et uniquement avec l'accord de la
joueuse (c'est sa console). Rien n'est installé sur la console : les payloads vivent en
mémoire, et **redémarrer la console efface tout**. Les seuls fichiers écrits sont dans
`/data/ps4-live-share/` (réglages et journal) et se suppriment par FTP.

## Fichiers du premier essai

Ils sont rangés dans `emitter/build/ps4-test-kit/` (hors Git), avec leurs empreintes dans
`SHA256SUMS.txt`. Tous sont compilés avec LLVM 18, la version utilisée par PBS.

| Fichier | Rôle | Étape |
| --- | --- | --- |
| `1-hello_world.elf` | exemple du SDK : affiche une notification, rien d'autre | 2 |
| `2-pbs-remote-stream.elf` | PBS-Payload compilé depuis ses sources, sans modification ; il a passé sa propre vérification | 3 |
| `3-ps4-live-share.elf` | l'émetteur v0.2 | 5 |

Versions précédentes de l'émetteur, gardées en sauvegarde :
- `emitter/build/ps4-llvm18/` : v0.1 compilée avec LLVM 18 ;
- `emitter/build/ps4-llvm22-sauvegarde/` : v0.1 compilée avec LLVM 22.

## Ce qu'on sait déjà de la 14.00, sans console

- **PBS déclare avoir été validé sur des PS4 en 14.00 et 14.02.** Son README le dit, et PBS
  est construit avec le même SDK que nous. Ce n'est pas vérifié ici.
  - Ses outils envoient l'ELF au BinLoader de GoldHEN (port 9090) et lisent par FTP (2121).
  - Ils demandent de ne jamais ouvrir de connexion vide vers le chargeur.
- **Le démarrage du SDK connaît la 14.00.** Les adresses du noyau et le correctif mmap ont
  chacun une entrée 14.00 (`crt/kernel.c`, `crt/patch.c`).
- **Nos 58 fonctions sont exportées par le système en 6.72 et en 9.00.** Aucune liste
  publique n'existe pour la 14.00. 33 d'entre elles servent aussi à PBS.

## 0. À relever sur la console (aucune action risquée)

| Quoi | Où le lire |
| --- | --- |
| Version du firmware | Paramètres → Système → Informations système (doit afficher 14.00) |
| GoldHEN et sa version | message affiché après l'exploit, ou menu GoldHEN dans les Paramètres |
| BinLoader activé | menu GoldHEN → Réglages : « BinLoader Server » (port 9090) |
| FTP activé | menu GoldHEN → Réglages : « FTP Server » (port 2121) |
| Adresse IP | Paramètres → Réseau → Afficher l'état de la connexion |

Rien d'officiel ne confirme GoldHEN sur 14.00 (voir `docs/AUDIT-PS4.md` §8.7) : il faut donc
noter la version réellement affichée.

## 1. Sonde depuis le PC (lecture seule)

Le PC doit être sur le même réseau que la console.

```powershell
powershell -ExecutionPolicy Bypass -File emitter\ps4\sonder-ps4.ps1 -Ip <ip-de-la-console>
```

Le script ouvre puis referme une connexion sur le FTP (2121) et sur les ports de PBS
(7520-7529), sans rien envoyer.

Il **ne touche pas** aux ports des chargeurs, 9090 et 9021 : un chargeur prend toute connexion
pour un envoi de programme. C'est l'étape 2 qui valide le chargeur.

## 2. Valider le chargeur avec un programme inoffensif

On envoie l'exemple `hello_world` du SDK, qui affiche seulement une notification.

```powershell
powershell -ExecutionPolicy Bypass -File emitter\ps4\envoyer-elf.ps1 -Ip <ip> -Port 9090 -Elf emitter\build\ps4-test-kit\1-hello_world.elf
```

**Succès :** une notification apparaît sur l'écran.

**Si rien n'apparaît :**
- Le BinLoader n'accepte peut-être pas ce format d'ELF. On peut alors charger elfldr par le
  9090, puis utiliser `-Port 9021` ici et aux étapes suivantes.
- On n'insiste pas et on note ce qui s'est passé.

## 3. PBS-Payload seul

1. Envoyer `emitter\build\ps4-test-kit\2-pbs-remote-stream.elf` comme à l'étape 2.
2. Attendre quelques secondes que PBS démarre la capture.
3. Ouvrir `http://<ip>:7520/` depuis un téléphone ou le PC : la page de PBS doit s'afficher.
4. Enregistrer 30 s de flux et le vérifier :

```powershell
ffmpeg -i http://<ip>:7520/video.h264 -t 30 -c copy pbs.h264
```
```powershell
ffprobe -v error -show_entries stream=width,height,r_frame_rate,has_b_frames,bit_rate pbs.h264
```

**Attendu :** 1280×720, 60 i/s, `has_b_frames=0`.

Le débit réel est à noter : PBS est réglé sur 10 Mb/s, la limite haute de la spec ; elle
conseille 4,5 Mb/s.

## 4. Réglages de l'émetteur

**Premier essai conseillé : vers un MediaMTX sur le PC, avant le vrai serveur.**

```powershell
python emitter\tests\banc_local.py --console <ip-du-pc>
```

Cette commande :
- prépare `tests\local\out\mediamtx.lan.yml`, avec des secrets de **test** tirés au hasard ;
- prépare `tests\local\out\config-console.ini`, où `SERVER_HOST` vaut l'IP du PC ;
- ne lance rien.

Ensuite :
1. Lancer MediaMTX avec cette config :
   `mediamtx.exe tests\local\out\mediamtx.lan.yml`.
   Windows demandera d'autoriser le pare-feu : c'est à toi de répondre.
2. Déposer `config-console.ini` par FTP en `/data/ps4-live-share/config.ini`. Créer le
   dossier s'il n'existe pas.
3. Pour regarder, ouvrir l'adresse de la ligne « Navigateur » de `tests\local\out\commands.txt`,
   après avoir lancé le petit serveur web indiqué dans ce même fichier.

**Ensuite, vers le vrai serveur :**
1. Copier `emitter/ps4/config.example.ini` en `config.ini` **hors du dépôt**.
2. Y recopier `PUBLISH_PASS` et `SRT_PASSPHRASE` depuis `secrets.txt`.
3. Le déposer par FTP dans `/data/ps4-live-share/config.ini`.

## 5. Émetteur à côté de PBS

```powershell
powershell -ExecutionPolicy Bypass -File emitter\ps4\envoyer-elf.ps1 -Ip <ip> -Port 9090 -Elf emitter\build\ps4-test-kit\3-ps4-live-share.elf
```

| Vérification | Attendu |
| --- | --- |
| Journal `/data/ps4-live-share/emitter.log` (FTP) | `émetteur 0.2`, `flux PBS ouvert`, `source : 1280x720`, `connecté (chiffrement AES-128)` |
| MediaMTX | `is publishing to path 'live', 1 track (H264)` |
| Lecteur | image du jeu, 1280×720, 60 i/s |
| Toutes les 60 s dans le journal | ligne `bilan :` (images envoyées, écartées, retransmis) |
| 30 min de jeu | pas de saccade ; noter si le jeu ralentit |

**Si le journal est vide ou absent :**
- Réglages illisibles : l'erreur est écrite quand même dans
  `/data/ps4-live-share/emitter.log`, en première ligne `réglages (…) :`.
- Aucun journal du tout : le programme n'a pas démarré. Le chargeur ou le démarrage du SDK a
  échoué, par exemple sur une fonction absente du firmware. Noter ce qu'affiche la console.

**Messages utiles :**

| Message | Sens |
| --- | --- |
| `refus du serveur (code SRT 1002) : vérifier SRT_PASSPHRASE et PUBLISH_PASS` | secrets faux |
| `nom introuvable` | DNS |
| `aucune réponse SRT` | serveur ou pare-feu |
| `PBS … ne répond plus` / `503` | PBS bloqué ou occupé |
| `bilan :` avec beaucoup de `retransmis`, image qui saute | Wi-Fi qui perd des paquets : passer `SRT_LATENCY_MS` à 500 (voir `emitter/README.md`, « Limites réseau mesurées ») |

## 6. Arrêt et retour en arrière

- **Arrêt propre :** créer par FTP un fichier vide `/data/ps4-live-share/stop`. L'émetteur
  ferme sa session SRT en moins d'une seconde et s'arrête.
- **Arrêt complet :** redémarrer la console. PBS et l'émetteur disparaissent.
- **Nettoyage :** supprimer `/data/ps4-live-share/` par FTP.

## Ce qui ne peut être vérifié que sur la console

1. Le BinLoader de GoldHEN 14.00 lance bien ces ELF (étape 2).
2. PBS capture sur cette console-là (étape 3).
3. Le démarrage du SDK, la résolution des 58 fonctions et le chargement de `libSceNet`
   en 14.00.
4. La source de hasard : `sysctl` `kern.arandom`, puis `/dev/urandom`. Si les deux manquent,
   le journal dit `pas de source de hasard` et rien n'est envoyé en clair.
5. L'écriture dans `/data/ps4-live-share/`, le Wi-Fi ou l'Ethernet réel, la charge
   processeur et la mémoire (environ 9,5 Mio de mémoire statique) pendant le jeu, et la
   tenue sur 30 min et plus.
