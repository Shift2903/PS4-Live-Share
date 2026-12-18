# Schémas du projet

Tous les schémas sont en Mermaid : GitHub les affiche directement.

## 1. Architecture globale
```mermaid
flowchart LR
  subgraph PS4["PS4 jailbreakée (GoldHEN)"]
    APP4[Application Live Share Libre<br>icône sur la console] -->|envoie à BinLoader| PBS[Capture<br>PBS modifié]
    APP4 -->|envoie à BinLoader| EM[Émetteur 0.3]
    PBS -->|H.264 brut<br>127.0.0.1:7520| EM
    CFG[(config.ini<br>/data/ps4-live-share)] --> EM
  end
  EM -->|SRT chiffré AES<br>UDP 8890| MTX
  subgraph PC["PC Windows : application PS4 Live Share"]
    UI[Interface<br>fenêtre WebView2] <-->|API locale + jeton| CTRL[Contrôle Python]
    CTRL -->|démarre, surveille| MTX[MediaMTX 1.22.1]
    CTRL --> PAGE[Page des spectateurs<br>+ relais WHEP]
    PAGE <-->|WHEP 127.0.0.1| MTX
    CTRL -.->|FTP 2121, sur clic| CFG
  end
  MTX -->|WebRTC<br>UDP/TCP 8189| V1[Lecteur intégré]
  MTX -->|WebRTC| V2[Spectateurs<br>navigateur]
```

## 2. Trajet de la vidéo, de la PS4 au PC
```mermaid
sequenceDiagram
  participant E as Encodeur de la PS4 (Remote Play)
  participant P as PBS (capture)
  participant M as Émetteur
  participant X as MediaMTX (PC)
  participant L as Lecteur (navigateur)
  E->>P: images H.264 déjà compressées
  P->>M: GET /video.h264 (127.0.0.1:7520)
  M->>M: découpe en images, ajoute SPS/PPS, MPEG-TS
  M->>X: SRT chiffré, réserve 1 à 3 s, renvoi des paquets perdus
  L->>X: offre WebRTC (WHEP), code spectateur
  X->>L: vidéo RTP (sans réencodage)
  Note over M,X: une image clé demandée chaque seconde (POST /video/keyframe)
```

## 3. Mode local (gratuit, même box)
```mermaid
flowchart LR
  PS4[PS4] -- Wi-Fi --> BOX((Box))
  BOX -- Wi-Fi ou câble --> PC[PC : application]
  PC --> ECRAN[Lecteur intégré]
  PS4 -. "SRT vers l'adresse locale du PC (ex. 192.168.1.10:8890)" .-> PC
```
Rien à régler dans la box. Conseillé : réserver l'adresse du PC dans la box (bail fixe), sinon il faut renvoyer les réglages quand elle change.

## 4. Mode distant (serveur personnel)
```mermaid
flowchart LR
  subgraph MaisonA["Maison de la console"]
    PS4[PS4] --> BOXA((Box A))
  end
  subgraph MaisonPC["Maison du PC (serveur personnel)"]
    BOXP((Box du PC)) -- "UDP 8890 redirigé" --> PC[PC : application]
  end
  subgraph Ailleurs["Spectateur ailleurs (box ou 4G/5G)"]
    NAV[Navigateur]
  end
  BOXA -- Internet --> BOXP
  NAV -- "TCP 8088 (page)<br>UDP/TCP 8189 (vidéo)" --> BOXP
```
Le PC qui reçoit joue le rôle de serveur. Les redirections se font à la main dans la box ; l'application ne les fait jamais. Un serveur loué peut remplacer ce PC ([SERVEUR-LOUE.md](SERVEUR-LOUE.md)).

## 5. Échanges entre PBS, l'émetteur, MediaMTX et le lecteur
```mermaid
sequenceDiagram
  participant P as PBS
  participant M as Émetteur
  participant X as MediaMTX
  participant R as Relais de la page
  participant L as Lecteur
  M->>P: GET /video.h264
  P-->>M: 200, flux sans fin (503 si 8 lecteurs)
  M->>X: SRT : poignée de main, clé chiffrée, streamid publish:live
  X-->>M: accepté (sinon refus 1002 : mauvais secret)
  loop chaque seconde
    M->>P: POST /video/keyframe
  end
  L->>R: POST /live/whep (Authorization: viewer + code)
  R->>X: même requête sur 127.0.0.1
  X-->>R: 201 + réponse SDP
  R-->>L: 201 (503 si maximum de spectateurs)
  L->>X: ICE puis vidéo (UDP 8189)
```

## 6. Installation
```mermaid
flowchart TD
  A[Télécharger le ZIP de l'application] --> B[Décompresser, ouvrir PS4LiveShare.exe]
  B --> C{SmartScreen ?}
  C -- oui --> C1[Informations complémentaires<br>Exécuter quand même] --> D
  C -- non --> D[Installer / Préparer]
  D --> E[Vérifier les prérequis]
  E --> F{Tout est vert ?}
  F -- non --> F1[Suivre la solution affichée] --> E
  F -- oui --> G[Onglet Console : Détecter la PS4<br>ou taper son adresse]
  G --> H[Envoyer les réglages à la console<br>FTP de GoldHEN activé]
  H --> I[Installer LiveShareLibre-01.01.pkg sur la PS4<br>une seule fois]
```

## 7. Démarrage d'un direct
```mermaid
flowchart TD
  A[PC : ouvrir l'application] --> B[Démarrer le direct]
  B --> C[MediaMTX démarre<br>État : en attente de la console]
  D[PS4 : jailbreak, GoldHEN, BinLoader<br>attendre 2 min] --> E[Ouvrir Live Share Libre sur la PS4]
  E --> F{Partage déjà actif ?}
  F -- non --> G[Envoi : capture, arrêt, émetteur]
  F -- oui --> H[Rien n'est envoyé]
  G --> I[L'émetteur se connecte au PC]
  H --> I
  C --> I
  I --> J[État : en direct, image dans le lecteur]
```

## 8. Arrêt
```mermaid
flowchart TD
  A{Que faut-il arrêter ?} -->|le PC seulement| B[Arrêter le direct<br>ou fermer la fenêtre]
  B --> B1[MediaMTX arrêté, ports libérés<br>la console réessaie seule]
  A -->|l'envoi depuis la console| C[PS4 : rouvrir Live Share Libre, appuyer sur Rond]
  C --> C1[L'émetteur s'arrête<br>la capture reste jusqu'au repos]
  A -->|tout| D[PS4 : mode repos]
  D --> D1[Tout s'arrête sur la console<br>jailbreak gardé]
```

## 9. Diagnostic en cas d'échec
```mermaid
flowchart TD
  S[Pas d'image] --> A{État dans l'application ?}
  A -->|Arrêté / Erreur| A1[Démarrer le direct<br>lire le message, puis les journaux]
  A -->|En attente de la console| B{Vérifier les prérequis : tout vert ?}
  B -- non --> B1[Corriger : adresse du PC changée,<br>port occupé, pare-feu]
  B -- oui --> C{Onglet Console : Tester}
  C -->|rien ne répond| C1[Console éteinte, autre box,<br>isolation Wi-Fi]
  C -->|capture fermée| C2[Ouvrir Live Share Libre sur la PS4<br>jailbreak actif ?]
  C -->|capture figée| C3[Mode repos puis relancer]
  C -->|capture active| C4[Réglages de la console différents :<br>Envoyer les réglages]
  A -->|Image figée| D[Diagnostic réseau<br>délai 3 s, console près de la box]
  A -->|En direct mais spectateur sans image| E[Redirections de la box,<br>ou réseau qui bloque l'UDP]
```

## 10. Interactions des composants du PC
```mermaid
flowchart LR
  subgraph app/liveshare
    APP[application.py<br>fenêtre, API locale] --> REG[reglages.py<br>reglages.json]
    APP --> SRV[serveur.py<br>MediaMTX + page]
    APP --> CON[console_ps4.py<br>recherche, test, FTP]
    APP --> NET[reseau.py<br>pings, débits]
    APP --> PRO[progression.py]
    APP --> JOU[journal.py<br>secrets masqués]
    SRV --> SYS[systeme.py<br>Job Windows, veille, ports]
    APP --> SYS
  end
  UI[interface/app.js] -->|POST /api/... + X-Jeton| APP
  SRV --> MTX[mediamtx.exe]
  SRV --> SPEC[interface/spectateur<br>lecteur WebRTC]
```
