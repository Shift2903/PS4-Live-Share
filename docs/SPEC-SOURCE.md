# Spécification de la source vidéo (émetteur)

Ce document décrit **ce que le serveur attend** de n'importe quelle source : ffmpeg, OBS, un encodeur matériel, ou plus tard un émetteur sur la console. C'est un contrat d'interface. Il ne contient aucun code pour la console.

> **État de la partie console (PS4 Fat, firmware 14.00, GoldHEN)** : **la chaîne fonctionne sur le réseau local**. PBS-Payload capture et encode, l'émetteur 0.3 envoie en SRT chiffré : 30 min sans coupure de session le 16/12/2026, sur l'écran d'accueil. Essai court en jeu le 16/12, en passant par l'adresse publique de la box. Reste à essayer depuis une autre connexion Internet. La source de référence, pour tous les tests, est ffmpeg sur le PC : [`tests/local/simuler-source.ps1`](../tests/local/simuler-source.ps1).

## 1. Transport

| Élément | Valeur exigée |
|---|---|
| Protocole | **SRT** en mode *caller* (la source appelle le serveur, aucun port à ouvrir chez soi) |
| Adresse | `stream.ondewave.fr`, port **8890/udp** |
| Identification | `streamid=publish:live:ps4:<PUBLISH_PASS>` |
| Chiffrement | **obligatoire** : `passphrase=<SRT_PASSPHRASE>` (AES, 32 caractères). Une source sans passphrase est refusée. Le SRT ne doit jamais être remplacé par un protocole non chiffré. |
| Paquets | `pkt_size=1316` (7 paquets TS de 188 octets) |
| Latence SRT | De 120 ms à 3 s. **Console : 3 s** (`SRT_LATENCY_MS=3000`), pour rattraper les trous de son Wi-Fi ; l'image a alors environ 3 s de retard. Sur un réseau stable, 200 ms suffisent (`latency=200000` en µs pour ffmpeg) |

`PUBLISH_PASS` et `SRT_PASSPHRASE` viennent de `secrets.txt` sur la VM. Ils ne doivent **jamais** être écrits dans le dépôt, dans le code d'une source, ni dans une capture d'écran.

## 2. Conteneur et vidéo

| Élément | Valeur exigée |
|---|---|
| Conteneur | **MPEG-TS** |
| Codec | **H.264**, profil Baseline, Main ou High, niveau ≤ 4.2 |
| Définition | **1280×720** |
| Cadence | **60 i/s** constante (pas de VFR) |
| Images B | **0** (indispensable pour les décodeurs WebRTC des mobiles et pour la latence) |
| Image clé (IDR) | toutes les **1 s** (60 images), 2 s au maximum. SPS et PPS répétés devant chaque IDR |
| Débit | **4,5 Mb/s CBR** conseillé, de 3 à 10 Mb/s. Le débit montant mesuré (65 Mb/s) laisse de la marge, mais le Wi-Fi de la console peut en avoir moins : mesurer sur place |
| Balayage | progressif |
| Chrominance | 4:2:0, 8 bits |
| Audio | **aucun**. Une piste audio serait ignorée par le lecteur ; ne pas en envoyer économise du débit |

## 3. Comportement attendu

1. **Une seule source à la fois.** Le serveur refuse une 2e connexion (`someone is already publishing`) tant que la 1re est vivante (`overridePublisher: no`).
2. **Reconnexion obligatoire.** Après une coupure ou un refus, réessayer après **1, 2, 4, 8, puis 10 s** et ensuite toutes les 10 s, sans fin. Juste après une coupure, l'ancienne session met environ 2 s à être fermée côté serveur : les 1 à 2 premiers refus sont normaux.
3. **Démarrage sur une image clé.** Le premier paquet vidéo envoyé après une (re)connexion doit être un IDR précédé de SPS/PPS, sinon les spectateurs attendent l'IDR suivant.
4. **Horodatage monotone.** PTS/DTS croissants. À une reconnexion, la source peut repartir de zéro : MediaMTX gère le nouveau flux.
5. **Arrêt propre.** Fermer la connexion SRT à l'arrêt : le lecteur passe en « Hors ligne » en 4 à 7 s.

## 4. Référence exécutable

La commande ffmpeg de référence, qui respecte toute cette spécification, est dans [`tests/local/simuler-source.ps1`](../tests/local/simuler-source.ps1). Ce script ajoute la boucle de reconnexion du §3 et lit les secrets depuis un fichier sans jamais les afficher :

```powershell
powershell -ExecutionPolicy Bypass -File tests\local\simuler-source.ps1 -SecretsFile C:\chemin\secrets.txt
```

## 5. Critères d'acceptation d'une source

Une source est considérée conforme quand, avec le serveur réel :

- [ ] `docker compose logs mediamtx` affiche `is publishing to path 'live', 1 track (H264)` (une seule piste : pas d'audio) ;
- [ ] le lecteur affiche, dans **Infos**, 1280×720, 60 i/s, le débit choisi, et des pertes proches de 0 ;
- [ ] aucune saccade visible pendant 30 min ;
- [ ] après une coupure réseau de 10 s, la vidéo revient seule en moins de 15 s ;
- [ ] une source sans passphrase, ou avec une fausse, est refusée (déjà vérifié côté serveur, SERVEUR-LOUE.md §11).

## 6. Questions ouvertes (partie console)

État au 16/12/2026 : 1, 2 et 3 sont **résolues** (PBS-Payload avec l'encodeur matériel, 720p60 ; pile SRT et AES écrite dans `emitter/`). 4 est encourageante (30 min de RDR2 le 15/12), 5 reste ouverte. Questions d'origine :

1. **Capture** : la console donne-t-elle accès à l'image du jeu en cours, à 720p60, sans carte de capture ? Par quelle interface officielle ou documentée ?
2. **Encodage** : un encodeur H.264 matériel est-il utilisable dans ce contexte, avec les réglages du §2 (B-frames à 0, IDR toutes les secondes) ?
3. **Réseau** : une pile SRT avec chiffrement AES est-elle disponible ou portable ? Sinon, quel relais **chiffré** et local serait acceptable, sachant que le projet exclut un PC chez le joueur ?
4. **Ressources** : l'encodage et l'envoi laissent-ils au jeu assez de CPU, de mémoire et de bande passante ?
5. **Stabilité et risques** : quel est l'impact sur la stabilité de la console et du compte ? Comment l'utilisateur s'en assure-t-il lui-même ?

La source de référence sur le PC reste celle des tests automatiques.
