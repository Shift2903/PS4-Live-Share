# Premier essai sur la console : protocole progressif et réversible

**État :** `ps4-live-share.elf` est compilé et ses dépendances sont vérifiées, mais il
**n'a jamais tourné sur une PS4**. Rien de ce qui suit n'a encore été fait.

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
| `3-ps4-live-share.elf` | l'émetteur | 5 |

Une sauvegarde de l'émetteur compilé avec LLVM 22 se trouve dans
`emitter/build/ps4-llvm22-sauvegarde/`.

## 0. À relever sur la console (aucune action risquée)

| Quoi | Où le lire |
| --- | --- |
| Version du firmware | Paramètres → Système → Informations système (doit afficher 14.00) |
| GoldHEN et sa version | message affiché après l'exploit, ou menu GoldHEN dans les Paramètres |
| Adresse IP | Paramètres → Réseau → Afficher l'état de la connexion |

Rien d'officiel ne confirme GoldHEN sur 14.00 (voir `docs/AUDIT-PS4.md` §8.7) : la version
réellement affichée est donc à noter.

## 1. Sonde depuis le PC (lecture seule)

Le PC doit être sur le même réseau que la console.

```powershell
powershell -ExecutionPolicy Bypass -File emitter\ps4\sonder-ps4.ps1 -Ip <ip-de-la-console>
```

Le script ouvre puis referme une connexion sur chaque port, sans rien envoyer. Il dit lequel
accepte un programme : 9090 (BinLoader de GoldHEN) ou 9021 (elfldr). Il indique aussi si
le FTP (2121) et PBS (7520) sont là.

## 2. Valider le chargeur avec un programme inoffensif

On envoie l'exemple `hello_world` du SDK, qui affiche seulement une notification.

```powershell
powershell -ExecutionPolicy Bypass -File emitter\ps4\envoyer-elf.ps1 -Ip <ip> -Port 9021 -Elf emitter\build\ps4-test-kit\1-hello_world.elf
```

Succès : une notification apparaît sur l'écran. Si seul le port 9090 est ouvert, on vérifie
d'abord, sur la documentation du chargeur, qu'il accepte un `.elf`. S'il n'accepte que des
`.bin`, on charge d'abord elfldr par ce port, puis on passe par le 9021.

## 3. PBS-Payload seul

1. Envoyer `emitter\build\ps4-test-kit\2-pbs-remote-stream.elf` au chargeur, comme à
   l'étape 2.
2. Attendre quelques secondes que PBS démarre la capture.
3. Ouvrir `http://<ip>:7520/` depuis un téléphone ou le PC : la page de PBS doit s'afficher.
4. Enregistrer 30 s de flux et le vérifier :

```powershell
ffmpeg -i http://<ip>:7520/video.h264 -t 30 -c copy pbs.h264
```
```powershell
ffprobe -v error -show_entries stream=width,height,r_frame_rate,has_b_frames,bit_rate pbs.h264
```

Attendu : 1280×720, 60 i/s, `has_b_frames=0`. Le débit réel est à noter (PBS est réglé sur
10 Mb/s ; la spec conseille 4,5 Mb/s).

## 4. Réglages de l'émetteur

1. Copier `emitter/ps4/config.example.ini` en `config.ini` **hors du dépôt**.
2. Y recopier `PUBLISH_PASS` et `SRT_PASSPHRASE` depuis `secrets.txt`.
3. Le déposer par FTP (GoldHEN, port 2121) dans `/data/ps4-live-share/config.ini`.
4. Pour un premier essai sans le serveur, `SERVER_HOST` peut viser un MediaMTX lancé sur le
   PC du même réseau.

## 5. Émetteur à côté de PBS

```powershell
powershell -ExecutionPolicy Bypass -File emitter\ps4\envoyer-elf.ps1 -Ip <ip> -Port 9021 -Elf emitter\build\ps4-test-kit\3-ps4-live-share.elf
```

| Vérification | Attendu |
| --- | --- |
| Journal `/data/ps4-live-share/emitter.log` (FTP) | `flux PBS ouvert`, `source : 1280x720`, `connecté (chiffrement AES-128)` |
| MediaMTX | `is publishing to path 'live', 1 track (H264)` |
| Lecteur | image du jeu, 1280×720, 60 i/s |
| 30 min de jeu | pas de saccade ; noter si le jeu ralentit |

## 6. Arrêt et retour en arrière

- **Arrêt propre :** créer par FTP un fichier vide `/data/ps4-live-share/stop`. L'émetteur
  ferme sa session SRT en moins d'une seconde et s'arrête.
- **Arrêt complet :** redémarrer la console. PBS et l'émetteur disparaissent.
- **Nettoyage :** supprimer `/data/ps4-live-share/` par FTP.
