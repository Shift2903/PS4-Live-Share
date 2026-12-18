# Documentation développeur

Tout ce qu'il faut pour reprendre le projet sans contacter son auteur. Schémas : [SCHEMAS.md](SCHEMAS.md).

## 1. Vue d'ensemble
| Partie | Langage | Tourne sur | Dossier |
|---|---|---|---|
| Capture vidéo | C (PBS-Payload modifié, GPL-3.0) | PS4 | `pbs-reprise/` (correctif), source d'origine : seregonwar/PBS-Payload |
| Émetteur SRT | C, sans bibliothèque externe | PS4 (et Windows pour les tests) | `emitter/` |
| Application de la console (icône) | C, OpenOrbis | PS4 | `icone-ps4/`, `libre/` |
| **Application Windows** | Python 3.12, HTML/JS | PC | `app/` |
| Serveur vidéo | MediaMTX 1.22.1 (binaire officiel) | PC ou serveur | inclus dans l'application |
| Serveur loué (option) | Docker, Caddy, MediaMTX | VPS Linux | `hebergement/serveur/`, `cloud/` |

Contrat vidéo entre la console et le serveur : [SPEC-SOURCE.md](SPEC-SOURCE.md). **Toute modification de l'émetteur doit le respecter.**

## 2. L'application Windows (`app/`)
```
app/
  lancer.py                 point d'entrée (python app/lancer.py [--navigateur])
  progression.json          avancement réel affiché dans l'onglet « Avancement »
  LISEZMOI.txt, LICENCES-TIERS.txt   copiés dans la version distribuée
  liveshare/
    __init__.py             VERSION
    application.py          Controle (toutes les actions), API locale, fenêtre pywebview
    serveur.py              Direct : MediaMTX, page des spectateurs, relais WHEP, surveillance
    reglages.py             reglages.json, contrôles, config.ini de la console
    console_ps4.py          recherche UDP 987, test 2121/7520, envoi FTP de config.ini
    reseau.py               pings ICMP, gigue, pertes, débits (speed.cloudflare.com), avis
    systeme.py              Job Windows, veille, ports, adresses
    journal.py              journaux quotidiens, secrets masqués
    progression.py          calcul du pourcentage
    chemins.py              dossiers (sources ou exécutable PyInstaller)
  interface/
    index.html, app.css, app.js, logo.svg    interface de l'application
    spectateur/             lecteur WebRTC (copie de hebergement/lecteur, URL WHEP relative)
```

### Fonctionnement
1. `application.main()` prend un verrou (une seule fenêtre), crée `Controle`, lance un petit serveur HTTP sur `127.0.0.1:<port au hasard>` et ouvre une fenêtre WebView2 dessus (pywebview). Sans WebView2 : navigateur par défaut, et l'application s'arrête 60 s après la dernière requête de la page.
2. L'interface appelle `POST /api/<action>` avec l'en-tête `X-Jeton` (tiré au hasard à chaque lancement, injecté dans la page). L'en-tête `Host` doit être `127.0.0.1:<port>` : une page web ouverte ailleurs ne peut pas piloter l'application.
3. **Démarrer** : `serveur.Direct.demarrer()` écrit une configuration MediaMTX dans un dossier temporaire (sans les phrases SRT, passées par variables d'environnement), lance `mediamtx.exe` dans un *Job* Windows (il meurt avec l'application, même tuée), puis sert la page des spectateurs.
4. Un fil lit l'API de MediaMTX toutes les 0,5 s et calcule l'état : `arrete`, `attente`, `direct`, `fige` (plus d'octets depuis 1,5 s), `erreur` (MediaMTX mort).
5. **Arrêter** ou fermer la fenêtre : page arrêtée, MediaMTX terminé, configuration temporaire effacée, veille rendue à Windows.

### Ports
| Port | Protocole | Écoute | Rôle |
|---|---|---|---|
| 8890 (`port_srt`) | UDP | adresse locale du PC | SRT de la console |
| 8088 (`port_page`) | TCP | 127.0.0.1, ou toutes si spectateurs à distance | page + relais WHEP |
| 8189 (`port_video`) | UDP et TCP | 127.0.0.1, ou toutes si spectateurs à distance | vidéo WebRTC |
| au hasard | TCP | 127.0.0.1 | API de MediaMTX, WHEP interne, interface |

### Réglages (`%LOCALAPPDATA%\PS4LiveShare\reglages.json`)
Exemple sans secret : [`app/reglages.exemple.json`](../app/reglages.exemple.json). Les trois secrets (`mot_de_passe`, `phrase`, `code_spectateur`) sont tirés au hasard (128 bits) au premier lancement. Un fichier abîmé est mis de côté (`reglages-abimes-*.json`) et remplacé.

`config.ini` de la console : mêmes clés que celles lues par l'émetteur 0.3 (`emitter/src/config.c`). L'application ne fait que l'écrire.

### Variables d'environnement
| Variable | Rôle |
|---|---|
| `LIVESHARE_DONNEES` | déplace le dossier de données (utilisé par les tests) |
| `MTX_PATHS_LIVE_SRTPUBLISHPASSPHRASE`, `MTX_PATHS_LIVE_SRTREADPASSPHRASE` | posées par l'application pour MediaMTX ; ne pas les définir soi-même |

### Erreurs
- `reglages.Erreur` : problème à montrer tel quel à l'utilisateur (phrase en français simple). L'API répond 400 avec `{"erreur": ...}`.
- Toute autre exception : 500, message générique, trace complète dans le journal.
- Un fil ne meurt jamais en silence : le diagnostic réseau attrape tout et l'écrit.

### Sécurité
- Interface : 127.0.0.1 seulement, jeton + contrôle de `Host`, corps limité à 64 Ko, CSP.
- Page des spectateurs : seuls 4 fichiers et `/live/whep*` existent ; 10 codes faux par minute et par adresse, puis 429 ; maximum de spectateurs.
- Secrets : jamais renvoyés par l'API (`Reglages.publics()`), masqués dans les journaux, jamais écrits dans la configuration de MediaMTX.
- Réglages de la console envoyés seulement vers une adresse privée (192.168…, 10…, 172.16–31…).
- MediaMTX vérifié par SHA-256 dans « Vérifier les prérequis ».
- Limite connue : la page des spectateurs à distance est en HTTP. Le code d'accès passe en clair sur Internet ; la vidéo WebRTC est chiffrée (DTLS-SRTP). Mettre un serveur HTTPS devant (Caddy) si c'est gênant. Voir aussi [../SECURITY.md](../SECURITY.md).

## 3. Lancer depuis les sources
```powershell
py -3.12 -m pip install pywebview==6.2.1 psutil
python app/lancer.py
```
MediaMTX est cherché dans `app/mediamtx/mediamtx.exe`, puis dans `emitter/build/v0.3/mediamtx-1.22.1/`. Téléchargement officiel : `mediamtx_v1.22.1_windows_amd64.zip` sur GitHub (bluenviron/mediamtx), SHA-256 de l'exécutable dans `application.MEDIAMTX_SHA256`.

## 4. Construire la version distribuable
```powershell
py -3.12 -m pip install pyinstaller pillow
python outils-dev/construire_app.py
```
Résultat : `dist/PS4LiveShare-<version>-windows/` et son `.zip` + `.sha256`. Le script refuse un `mediamtx.exe` dont l'empreinte diffère. `build/` et `dist/` ne sont jamais versionnés.

Nouvelle version : changer `VERSION` dans `app/liveshare/__init__.py` et `app/progression.json`, noter les changements dans [CHANGEMENTS.md](CHANGEMENTS.md).

## 5. Tests
| Commande | Durée | Couvre |
|---|---|---|
| `python -m unittest tests/app/test_app.py -v` | 1 min | réglages, journaux, console simulée, FTP, réseau, direct complet avec un vrai navigateur, refus, arrêts brutaux, API |
| `python tests/app/campagne.py --heures 5` | 5 h | 20 scénarios en boucle, réseau simulé A/B, ressources ; rapport dans `build/campagne/` |
| `python tests/app/campagne.py --heures 0 --seulement coupure` | quelques min | un seul scénario |
| `python tests/app/demo_interface.py 47999` | – | interface + fausse console, à ouvrir dans un navigateur |
| `python emitter/tests/run_all.py` | 10 min | émetteur : H.264, MPEG-TS, crypto, SRT, coupures |

Les tests n'utilisent ni console ni Internet (sauf le test de débit, qui n'est pas dans la suite). La fausse console = `emitter/tests/fake_pbs.py` + `ps4-live-share.exe` compilé pour Windows. Le réseau simulé (`tests/app/outils.py`, `Relais`) imite pertes, retard, gigue, débit limité et coupures, sur 127.0.0.x : **ce n'est pas un vrai réseau**.

## 6. Règles du projet
1. Ne jamais prétendre qu'une chose marche sur PS4 sans l'avoir vue marcher sur une PS4.
2. Aucun nouveau programme envoyé à la console sans relire [RISQUES-CONSOLE.md](RISQUES-CONSOLE.md). `tests/libre/test_paquet.py` refuse un paquet dont les programmes diffèrent de ceux validés.
3. Ne jamais toucher au port 9090 de la console sans y envoyer un programme.
4. Aucun secret dans le dépôt : `tools/verifier_publication.py` doit passer avant chaque publication.
5. SRT reste chiffré. Pas de protocole en clair.

## 7. Contribuer et signaler un bug
Voir [../CONTRIBUTING.md](../CONTRIBUTING.md). Bugs connus et suite : [BUGS-CONNUS.md](BUGS-CONNUS.md), [FEUILLE-DE-ROUTE.md](FEUILLE-DE-ROUTE.md).
