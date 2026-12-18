# PS4 Live Share
Regarder sur son PC, en direct par Internet, l'écran d'une PS4 jailbreakée : **720p à 60 images par seconde, chiffré, sans serveur loué et sans PC à côté de la console**.

**English:** watch a jailbroken PS4's screen live on your Windows PC: 720p60, encrypted, no capture card, no rented server. Video only, experimental. The Windows app is in English, French and Spanish. → [User guide in English](docs/en/USER-GUIDE.md)

**Español:** mira en directo la pantalla de una PS4 con jailbreak en tu PC con Windows: 720p60, cifrado, sin capturadora ni servidor alquilado. Solo vídeo, experimental. La aplicación de Windows está en español, inglés y francés. → [Guía de uso en español](docs/es/GUIA-USUARIO.md)

![Aperçu de l’écran « Live Share est lancé »](docs/images/ecran-lance.png)

> [!WARNING]
> **Projet expérimental**, essayé sur une seule console (PS4 Fat, 14.00).
> - Une PS4 s'est éteinte d'un coup à l'ouverture de Live Share Libre **01.00**, jamais publiée. La cause n'est [pas prouvée](docs/PLANTAGE-LIBRE-01.00.md).
> - Plus tard, la même console s'est éteinte plusieurs fois au lancement du jailbreak, avant l'ouverture de Live Share.
>
> Un jailbreak peut faire planter une console et faire perdre des données. Sauvegarde tes parties, et n'essaie jamais sur une console qui n'est pas à toi sans l'accord de son propriétaire. Aucune garantie.

## Pour commencer (débutant)
1. **Sur la PS4** (jailbreak GoldHEN) : installe [**LiveShareLibre-01.01.pkg**](https://github.com/Shift2903/PS4-Live-Share/raw/main/libre/telechargement/LiveShareLibre-01.01.pkg).
2. **Sur le PC Windows** : télécharge l'**[application PS4 Live Share](https://github.com/Shift2903/PS4-Live-Share/releases)** (fichier ZIP), dézippe-la et lance `PS4LiveShare.exe`.
3. Suis le **[guide pas à pas](docs/GUIDE-UTILISATEUR.md)** : l'application trouve la console, lui envoie ses réglages et affiche le direct.

Compte 20 minutes la première fois. Tu n'as besoin d'aucun autre fichier du dépôt.

## Ce que ça fait, ce que ça ne fait pas
| Oui | Non |
|---|---|
| Écran de la PS4 en direct sur un PC Windows, 720p60, 1 à 3 s de décalage | **pas de son** (pas dans cette version) |
| Console chez toi ; chez quelqu'un d'autre par Internet (**prévu, pas encore essayé entre deux domiciles**) | pas de contrôle de la console (ce n'est pas Remote Play) |
| Amis qui regardent depuis chez eux ou en 4G/5G, avec un code (**simulé seulement** dans l'application) | pas de Twitch ni YouTube |
| Gratuit : ton PC sert de serveur ; un serveur loué est possible | ne marche pas sans jailbreak (GoldHEN) |

## Application Windows (nouveau, bêta)
Une fenêtre pour tout faire : préparer, vérifier, trouver la PS4, envoyer ses réglages, démarrer le direct, le regarder, partager un lien, diagnostiquer le réseau, lire les journaux. Une barre d'avancement montre honnêtement ce qui est validé sur PS4, sur PC seulement, ou pas encore.

- **Guide pour débutant :** [docs/GUIDE-UTILISATEUR.md](docs/GUIDE-UTILISATEUR.md)
- **Sur la console :** l'application Windows est faite pour [Live Share Libre](libre/README.md) 01.01, à installer sur la PS4.
- **Télécharger :** [dernière version](https://github.com/Shift2903/PS4-Live-Share/releases) (ZIP pour Windows 10/11, avec son empreinte SHA-256). Depuis les sources : `python app/lancer.py` (voir [docs/DEVELOPPEURS.md](docs/DEVELOPPEURS.md)).
- **État :** testée sur PC avec une fausse console et un réseau simulé : 34 tests automatiques et une campagne de 5 h, 171 scénarios réussis sur 171 ([rapport](docs/TESTS.md)). **Essayée avec la vraie PS4 le 18/12/2026**, comme le ferait un nouvel utilisateur (voir le tableau plus bas). **Jamais encore essayée entre deux domiciles.**
- **Avancement : 88 %**, calculé à partir des validations réellement faites ([`app/progression.json`](app/progression.json)) : une fonction validée sur PS4 compte 1, validée sur PC seulement 0,7, préparée 0,3, à faire 0.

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
| Sur le PC | `Regarder-le-direct.cmd`, réglages préparés à la main | **l'[application Windows](https://github.com/Shift2903/PS4-Live-Share/releases)** (conseillé), ou l'ancien `Live-Share-Libre.cmd` |
| Délai | 3 s | 1, 2 ou 3 s, choisi sur le PC |
| Programmes sur la PS4 | capture, émetteur, arrêt | **exactement les mêmes** |
| État | utilisée sur une vraie console | essayée sur une vraie console avec l'application Windows, y compris ouverte en premier après un redémarrage (18/12/2026) |

### Télécharger
**[LiveShareLibre-01.01.pkg](https://github.com/Shift2903/PS4-Live-Share/raw/main/libre/telechargement/LiveShareLibre-01.01.pkg)** (6,6 Mo, version d'essai) pour la console, et l'**[application Windows](https://github.com/Shift2903/PS4-Live-Share/releases)** pour le PC. Ensuite, suis le **[guide pas à pas](docs/GUIDE-UTILISATEUR.md)**.

> [!CAUTION]
> Essayé sur **une seule console** (PS4 Fat, 14.00), quelques minutes à chaque fois. Il peut faire planter ta PS4. Si elle s'éteint, ne réessaie pas en boucle : [raconte ce qui s'est passé](https://github.com/Shift2903/PS4-Live-Share/issues).

Si ça marche chez toi, ou si tu veux reprendre le projet, dis-le aussi dans les [issues](https://github.com/Shift2903/PS4-Live-Share/issues), avec ton modèle de PS4 et ton firmware. Ce qui manque le plus : des essais sur d'autres consoles, 30 minutes en jeu, et le son.

## Ce qui a vraiment été testé
| Essai | Résultat |
|---|---|
| Émetteur 0.3 sur PS4 Fat 14.00, 30 min sur l'écran d'accueil | aucune coupure |
| Émetteur 0.2 en jeu, 30 min, Wi-Fi moyen | 6 coupures ; la version 0.3 a été faite pour ça |
| Jeu lancé puis quitté, mode repos puis réveil | le direct continue ou repart |
| Réception par Internet : console et PC à la maison, téléphone en 4G, ancien lanceur | fonctionne, avec une coupure de 11 s et quelques gels |
| Live Share Libre 01.01 : ouverture pendant un partage, arrêt, reprise | fonctionne |
| Live Share Libre 01.01 ouverte en premier après un redémarrage complet de la console | fonctionne (18/12/2026), image fluide |
| Émetteur 0.3 pendant 30 min en jeu | **pas testé** |
| Autre modèle de PS4, autre firmware | **pas testé** |
| Console et spectateur dans deux domiciles différents | **pas testé** |
| Application Windows 1.0 bêta + Live Share Libre, parcours complet d'un nouvel utilisateur (préparer, trouver la console, envoyer les réglages, direct, arrêt) | fonctionne (18/12/2026), image 3 s après la connexion, arrêt propre ([détails](docs/TESTS.md#7-essais-réels-avec-la-ps4)) |

## Limites
- **Pas de son** : la capture ne le permet pas sur PS4. [Pourquoi](docs/SUITE.md).
- 720p60 seulement. Le PC qui reçoit doit rester allumé.
- Console ailleurs : un port à ouvrir dans la box du PC (UDP 8890). Spectateurs ailleurs : TCP 8088 et UDP/TCP 8189.
- GoldHEN et BinLoader à réactiver après chaque arrêt complet de la console.

## L'histoire du projet
1. **Un serveur dans le cloud.** Premier plan : un relais gratuit chez Oracle et un site pour regarder. Le serveur gratuit n'était jamais disponible. Le guide reste là : [serveur loué](docs/SERVEUR-LOUE.md).
2. **L'émetteur PS4.** Écrit et testé sur PC contre une fausse console, puis sur la vraie. Les coupures de Wi-Fi ont mené à la 0.3 et à ses 3 secondes de réserve.
3. **Le PC comme serveur.** Pour un seul spectateur, une box et un PC suffisent : plus rien à louer.
4. **L'icône sur la PS4.** Plus besoin de PC pour lancer le partage. Un bug amusant : la même option réseau n'a pas la même valeur sous Linux et sur PS4, ce qui coupait les programmes envoyés.
5. **La capture qui s'arrêtait.** Quitter un jeu pouvait l'arrêter pour de bon : une [petite modification](pbs-reprise/PBS-REPRISE.md) la fait repartir. Testée sur PC, jamais vue à l'œuvre sur la console.
6. **Live Share Libre.** Une première version avec des réglages à la manette a été abandonnée après l'extinction de la console. La suivante ne contient que des programmes déjà utilisés, et sa construction échoue si l'un d'eux change.
7. **L'application Windows.** Tout le côté PC réuni dans une fenêtre, testé 5 h sur réseau simulé, puis essayé avec la vraie console comme un nouvel utilisateur.

## Ce que contient le dépôt
| Dossier | Contenu |
|---|---|
| [`emitter/`](emitter/) | émetteur en C, ses tests et son [protocole d'essai](emitter/ps4/PROTOCOLE-TEST.md) |
| [`pbs-reprise/`](pbs-reprise/) | modification de PBS et ses tests |
| [`icone-ps4/`](icone-ps4/) et [`libre/`](libre/) | les deux applications PS4 |
| [`hebergement/`](hebergement/) | réception sur le PC, et variante sur serveur loué |
| `cloud/`, `website/` | première version : relais et site |
| [`tests/`](tests/), [`tools/`](tools/) | tests sans console, outils réseau et DNS |
| [`app/`](app/) | **application Windows** (Python) et son interface |
| [`docs/`](docs/) | [guide utilisateur](docs/GUIDE-UTILISATEUR.md), [développeurs](docs/DEVELOPPEURS.md), [schémas](docs/SCHEMAS.md), [risques pour la console](docs/RISQUES-CONSOLE.md), [tests](docs/TESTS.md), [bugs connus](docs/BUGS-CONNUS.md), [feuille de route](docs/FEUILLE-DE-ROUTE.md), [contrat vidéo](docs/SPEC-SOURCE.md) |

```
python -m unittest tests/app/test_app.py   # application Windows, sans console
python tests/libre/test_installer.py      # installateur, contre une fausse console
python tests/static/check_config.py       # cohérence des fichiers
python3 tests/icone/test_lancement.py     # logique de l'application, sous Linux ou WSL
```

## Sécurité
Aucun mot de passe ni adresse réelle n'est dans ce dépôt : ils sont créés sur ton PC et restent sur ton PC et ta console. Ne publie jamais `config.ini`, `mediamtx.yml` ni `secrets.txt`. Les noms en `ondewave.fr` sont ceux du projet d'origine : remplace-les par les tiens.

Contribuer : [CONTRIBUTING.md](CONTRIBUTING.md). Faille de sécurité : [SECURITY.md](SECURITY.md).

## Licence et crédits
[GPL-3.0-or-later](LICENSE), car le projet s'appuie sur du code sous cette licence.

Merci à [PBS-Payload](https://github.com/seregonwar/PBS-Payload), [OpenOrbis](https://github.com/OpenOrbis/OpenOrbis-PS4-Toolchain), [ps4-payload-dev/sdk](https://github.com/ps4-payload-dev/sdk), [MediaMTX](https://github.com/bluenviron/mediamtx) et GoldHEN. Code écrit avec l'aide de Claude (Anthropic).

Projet indépendant, sans lien avec Sony. Il ne contient ni jeu, ni outil de piratage de jeux, ni jailbreak.
