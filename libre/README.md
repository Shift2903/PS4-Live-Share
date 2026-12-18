# Live Share Libre
Envoie l'écran d'une PS4 jailbreakée vers **ton PC**, en 720p à 60 images par seconde, chiffré, sans louer de serveur. Le délai se règle sur le PC. Vidéo seulement, **pas de son**. Un seul PC regarde.

## Avant de commencer
- Une PS4 avec GoldHEN, son option **BinLoader** et son serveur **FTP**. Essais réels seulement sur une PS4 Fat en **14.00**. La capture annonce aussi 6.72, 11.00 et 14.02 ; les autres versions sont refusées.
- Un PC Windows 10 ou 11 avec l'**[application PS4 Live Share](https://github.com/Shift2903/PS4-Live-Share/releases)** (ZIP à dézipper, rien d'autre à installer).
- Un envoi Internet stable du côté de la console : environ 5 Mb/s, 10 pour être tranquille.

> **N'utilise jamais la version 01.00 :** une PS4 s'est éteinte d'un coup à son ouverture. Voir [l'analyse](../docs/PLANTAGE-LIBRE-01.00.md). La 01.01 ne contient que des programmes déjà utilisés sur une vraie console. Le risque d'un plantage n'est jamais nul sur une console jailbreakée : **sauvegarde tes parties avant.**

## Installation
1. Sur la console, active GoldHEN, BinLoader et le serveur FTP. Installe [`LiveShareLibre-01.01.pkg`](telechargement/LiveShareLibre-01.01.pkg), **sans l'ouvrir**.
2. Sur le PC, ouvre `PS4LiveShare.exe` : **Préparer**, onglet Console > **Détecter** > **Envoyer les réglages**, puis **Démarrer le direct**. Les mots de passe sont créés sur ton PC et envoyés à la console par FTP, sur ton réseau. Détails : [guide pas à pas](../docs/GUIDE-UTILISATEUR.md).
3. Attends 2 minutes après l'activation de GoldHEN, puis ouvre **Live Share Libre** sur la console.
4. Tu peux ensuite couper le serveur FTP de GoldHEN.

Ensuite, il suffit de cliquer sur « Démarrer le direct » sur le PC et d'ouvrir l'application sur la console.

**Ancienne méthode, sans l'application Windows :** télécharge le projet (**Code → Download ZIP**), installe [Python 3](https://www.python.org/downloads/) et ouvre `Live-Share-Libre.cmd`. Les sections ci-dessous sur le délai et l'installateur concernent cette méthode.

## Regarder par Internet
Dans la box du PC, ouvre **un seul port : UDP 8890 vers l'adresse de ce PC**, et donne au PC une adresse fixe dans la box. Choisis « ailleurs, par Internet » dans l'installateur. Si l'adresse de ta box change, utilise un nom de domaine qui la suit, ou relance `Live-Share-Libre.cmd --refaire`. Ça ne marche pas si ton opérateur partage ton adresse IPv4 avec d'autres clients (CGNAT).

## Changer le délai
Ouvre un terminal dans le dossier du projet, avec le serveur FTP de la console activé :
```
Live-Share-Libre.cmd --delai 2
```
Puis, sur la console : Rond pour arrêter, Croix pour relancer.

| Liaison de la console | Délai |
|---|---|
| Très bonne, ou câble | 1 ou 2 s |
| Wi-Fi normal (conseillé) | 3 s |

Image fixe : 720p60, 10 Mb/s demandés (le débit réel est souvent plus bas). La qualité n'est pas réglable : il faudrait changer la capture.

## Problèmes fréquents
- **« GoldHEN n'a pas répondu » :** réactive GoldHEN et BinLoader.
- **« Envoi non confirmé » :** les réglages manquent sur la console ; lance `Live-Share-Libre.cmd --envoyer`.
- **« Redémarre la console » :** la capture ne peut être lancée qu'une fois par démarrage si elle s'arrête sur une erreur.
- **Après un mode repos :** rouvre l'application. **Après un arrêt complet :** réactive d'abord GoldHEN.
- **Rien n'arrive par Internet :** vérifie le port UDP 8890, l'adresse fixe du PC et le pare-feu de Windows.

## Ce qui est vérifié
| Élément | PC | PS4 |
|---|---|---|
| Programmes (application, capture, émetteur 0.3, arrêt) | oui | oui, dans l'icône 01.02, dont ils sont la copie exacte |
| Live Share Libre 01.01 : ouverture pendant un partage, arrêt, reprise | oui | oui |
| Live Share Libre 01.01 ouverte en premier après un redémarrage | oui | oui (18/12/2026) |
| Délai de 3 s | oui | oui |
| Délai de 1 ou 2 s, installateur `Live-Share-Libre.cmd` | oui | **pas encore** |
| Avec l'application Windows (réglages envoyés par elle, direct, arrêt) | oui | oui (18/12/2026) |

Après ces essais, la console s'est éteinte plusieurs fois au lancement du jailbreak, et les essais ont été arrêtés.

## Vérifier ou construire le PKG
Pour vérifier le fichier téléchargé, compare `Get-FileHash LiveShareLibre-01.01.pkg` dans PowerShell avec [la somme SHA-256](telechargement/LiveShareLibre-01.01.pkg.sha256).

Pour le construire, il faut Linux ou WSL, OpenOrbis 0.5.4 et les programmes déjà construits de `emitter/` et `pbs-reprise/`. Les étapes sont dans `libre/construire.sh` (sources dans `libre/src`, écrans par `libre/images.py`).

**01.02 en préparation** (pas publiée, jamais lancée sur la console) : touche Triangle pour voir l'adresse IP de la console et tester la connexion au PC, écrans en trois langues. Tests sur PC : `python tests/libre/test_infos.py`.

La construction compare chaque programme à celui utilisé sur la console. Avec d'autres versions des outils, elle refusera donc le résultat : c'est voulu, car un programme différent n'a jamais été essayé. Tests : `tests/libre/`.

## Sécurité et droit
- Le flux est chiffré (SRT, AES-128) et le port n'accepte que tes mots de passe. `config.ini` les contient : ne le partage jamais.
- Partage seulement ta console, avec l'accord de la personne qui joue.
- Jailbreaker une console est à tes risques. Ce projet n'est lié ni à Sony ni à GoldHEN, et ne contient aucun jeu ni outil de piratage de jeux.

## Licences et sources du PKG
Sources de ce que contient le PKG : `icone-ps4/src` (application et arrêt), `emitter/src` avec `emitter/v0.3/v0.3.patch` (émetteur), PBS-Payload au commit [`fdfa22e14f3e`](https://github.com/seregonwar/PBS-Payload/tree/fdfa22e14f3e) avec `pbs-reprise/reprise.patch` (capture), et OpenOrbis 0.5.4. Si un lien ne marche plus, demande les sources dans les issues.

Live Share Libre est sous **GPL-3.0-or-later** (fichier `LICENSE`), car il contient du code qui l'impose.
| Composant | Licence |
|---|---|
| [PBS-Payload](https://github.com/seregonwar/PBS-Payload) (commit `fdfa22e14f3e`), modifié (voir `pbs-reprise/`) | GPL-3.0-or-later |
| [OpenOrbis](https://github.com/OpenOrbis/OpenOrbis-PS4-Toolchain) (affichage, outils du PKG) | GPL-3.0 |
| [ps4-payload-dev/sdk](https://github.com/ps4-payload-dev/sdk) | voir son dépôt |
| `libc.prx`, `libSceFios2.prx`, `right.sprx` : remplacements libres d'OpenOrbis, pas des fichiers de Sony | GPL-3.0 |
| [MediaMTX](https://github.com/bluenviron/mediamtx) 1.22.1, téléchargé à part | MIT |
