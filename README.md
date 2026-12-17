# PS4 Live Share
Regarder sur son PC, en direct par Internet, l'écran d'une PS4 jailbreakée : **720p à 60 images par seconde, chiffré, sans serveur loué et sans PC à côté de la console**.

*Stream a jailbroken PS4's screen to your own PC over the Internet: 720p60 H.264 over encrypted SRT, no rented server, no PC next to the console. Video only. Experimental. Documentation is in French.*

![Aperçu de l’écran « Live Share est lancé »](docs/images/ecran-lance.png)

> [!WARNING]
> **Projet expérimental, essais sur console arrêtés le 17/12/2026.**
> - Une PS4 s'est éteinte d'un coup à l'ouverture de Live Share Libre **01.00**, jamais publiée. La cause n'est [pas prouvée](docs/PLANTAGE-LIBRE-01.00.md).
> - Plus tard, la même console s'est éteinte plusieurs fois au lancement du jailbreak, avant l'ouverture de Live Share.
>
> Un jailbreak peut faire planter une console et faire perdre des données. Sauvegarde tes parties, et n'essaie jamais sur une console qui n'est pas à toi sans l'accord de son propriétaire. Aucune garantie.

## Comment ça marche
```mermaid
flowchart LR
  subgraph PS4
    A[Application Live Share] -->|lance| B[Capture : PBS modifié]
    A -->|lance| C[Émetteur]
    B -->|H.264, en local| C
  end
  C -->|SRT chiffré AES-128<br>UDP 8890| D[Box du PC]
  subgraph PC
    D --> E[MediaMTX] --> F[Lecteur dans le navigateur]
  end
```
1. La **capture** lit l'image déjà encodée par la console. C'est [PBS-Payload](https://github.com/seregonwar/PBS-Payload), avec une petite modification pour repartir après une coupure.
2. L'**émetteur**, écrit pour ce projet en C, met la vidéo en MPEG-TS et l'envoie en SRT chiffré. Il renvoie les paquets perdus, garde environ 3 secondes de réserve contre les coupures de Wi-Fi et se reconnecte seul.
3. Le **PC** reçoit avec [MediaMTX](https://github.com/bluenviron/mediamtx) et affiche le direct dans une page web locale.

## Les deux versions
| | **Live Share** | **Live Share Libre** |
|---|---|---|
| Pour qui | la version d'origine, à usage personnel | la version à installer soi-même |
| Dossier | [`icone-ps4/`](icone-ps4/) | [`libre/`](libre/) |
| Sur le PC | `Regarder-le-direct.cmd`, réglages préparés à la main | `Live-Share-Libre.cmd` : crée les mots de passe, les envoie à la console, ouvre le lecteur |
| Délai | 3 s | 1, 2 ou 3 s, choisi sur le PC |
| Programmes sur la PS4 | capture, émetteur, arrêt | **exactement les mêmes** |
| État | utilisée sur une vraie console | en cours : ouverture, arrêt et reprise essayés une fois |

### Télécharger
**[LiveShareLibre-01.01.pkg](https://github.com/Shift2903/PS4-Live-Share/raw/main/libre/telechargement/LiveShareLibre-01.01.pkg)** (6,6 Mo, version d'essai) puis suis le **[guide d'installation](libre/README.md)**. Le PC a aussi besoin du reste du projet : **Code → Download ZIP**.

> [!CAUTION]
> Essayé sur **une seule console** (PS4 Fat, 14.00), pendant quelques minutes, et **jamais ouvert en premier après un redémarrage**. Il peut faire planter ta PS4. Si elle s'éteint, ne réessaie pas en boucle : [raconte ce qui s'est passé](https://github.com/Shift2903/PS4-Live-Share/issues).

Si ça marche chez toi, ou si tu veux reprendre le projet, dis-le aussi dans les [issues](https://github.com/Shift2903/PS4-Live-Share/issues), avec ton modèle de PS4 et ton firmware. Ce qui manque le plus : des essais sur d'autres consoles, 30 minutes en jeu, et le son.

## Ce qui a vraiment été testé
| Essai | Résultat |
|---|---|
| Émetteur 0.3 sur PS4 Fat 14.00, 30 min sur l'écran d'accueil | aucune coupure |
| Émetteur 0.2 en jeu, 30 min, Wi-Fi moyen | 6 coupures ; la version 0.3 a été faite pour ça |
| Jeu lancé puis quitté, mode repos puis réveil | le direct continue ou repart |
| Réception par Internet, PC en 4G | fonctionne, avec une coupure de 11 s et quelques gels |
| Live Share Libre 01.01 : ouverture pendant un partage, arrêt, reprise | fonctionne |
| Live Share Libre 01.01 ouverte en premier après un redémarrage | **pas testé** |
| Émetteur 0.3 pendant 30 min en jeu | **pas testé** |
| Autre modèle de PS4, autre firmware | **pas testé** |

## Limites
- **Pas de son** : la capture ne le permet pas sur PS4. [Pourquoi](docs/SUITE.md).
- 720p60 seulement. Un seul PC regarde, et il doit rester allumé.
- Un port à ouvrir dans la box du PC : UDP 8890.
- GoldHEN et BinLoader à réactiver après chaque arrêt complet de la console.

## L'histoire du projet
1. **Un serveur dans le cloud.** Premier plan : un relais gratuit chez Oracle et un site pour regarder. Le serveur gratuit n'était jamais disponible. Le guide reste là : [serveur loué](docs/SERVEUR-LOUE.md).
2. **L'émetteur PS4.** Écrit et testé sur PC contre une fausse console, puis sur la vraie. Les coupures de Wi-Fi ont mené à la 0.3 et à ses 3 secondes de réserve.
3. **Le PC comme serveur.** Pour un seul spectateur, une box et un PC suffisent : plus rien à louer.
4. **L'icône sur la PS4.** Plus besoin de PC pour lancer le partage. Un bug amusant : la même option réseau n'a pas la même valeur sous Linux et sur PS4, ce qui coupait les programmes envoyés.
5. **La capture qui s'arrêtait.** Quitter un jeu pouvait l'arrêter pour de bon : une [petite modification](pbs-reprise/PBS-REPRISE.md) la fait repartir. Testée sur PC, jamais vue à l'œuvre sur la console.
6. **Live Share Libre.** Une première version avec des réglages à la manette a été abandonnée après l'extinction de la console. La suivante ne contient que des programmes déjà utilisés, et sa construction échoue si l'un d'eux change.

## Ce que contient le dépôt
| Dossier | Contenu |
|---|---|
| [`emitter/`](emitter/) | émetteur en C, ses tests et son [protocole d'essai](emitter/ps4/PROTOCOLE-TEST.md) |
| [`pbs-reprise/`](pbs-reprise/) | modification de PBS et ses tests |
| [`icone-ps4/`](icone-ps4/) et [`libre/`](libre/) | les deux applications PS4 |
| [`hebergement/`](hebergement/) | réception sur le PC, et variante sur serveur loué |
| `cloud/`, `website/` | première version : relais et site |
| [`tests/`](tests/), [`tools/`](tools/) | tests sans console, outils réseau et DNS |
| [`docs/`](docs/) | [contrat vidéo](docs/SPEC-SOURCE.md), [état et suite](docs/SUITE.md), analyses |

```
python tests/libre/test_installer.py      # installateur, contre une fausse console
python tests/static/check_config.py       # cohérence des fichiers
python3 tests/icone/test_lancement.py     # logique de l'application, sous Linux ou WSL
```

## Sécurité
Aucun mot de passe ni adresse réelle n'est dans ce dépôt : ils sont créés sur ton PC et restent sur ton PC et ta console. Ne publie jamais `config.ini`, `mediamtx.yml` ni `secrets.txt`. Les noms en `ondewave.fr` sont ceux du projet d'origine : remplace-les par les tiens.

## Licence et crédits
[GPL-3.0-or-later](LICENSE), car le projet s'appuie sur du code sous cette licence.

Merci à [PBS-Payload](https://github.com/seregonwar/PBS-Payload), [OpenOrbis](https://github.com/OpenOrbis/OpenOrbis-PS4-Toolchain), [ps4-payload-dev/sdk](https://github.com/ps4-payload-dev/sdk), [MediaMTX](https://github.com/bluenviron/mediamtx) et GoldHEN. Code écrit avec l'aide de Claude (Anthropic).

Projet indépendant, sans lien avec Sony. Il ne contient ni jeu, ni outil de piratage de jeux, ni jailbreak.
