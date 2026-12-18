# Risques pour la console : analyse technique

**À lire avant tout essai sur une PS4.** Personne ne peut garantir qu'un programme maison ne fera jamais planter une PS4 jailbreakée. Ce document dit ce qui touche à la console, ce qui s'est passé lors des essais, et ce que le projet fait pour réduire les risques.

Sources : lecture du code (PBS-Payload au commit `fdfa22e14f3e`, SDK ps4-payload-dev, notre émetteur), et les essais réels sur **une seule** console : PS4 Fat, firmware 14.00, GoldHEN 2.4b18.14. Aucune nouvelle expérience sur console n'a été faite pour ce document.

## 1. Ce qui s'est passé (17/12/2026)

| Moment | Ce qui tournait | Résultat |
|---|---|---|
| Live Share 01.02 / 01.03 ouvert, plusieurs fois | capture PBS + émetteur 0.3 | direct reçu sur le PC, pas d'extinction |
| Live Share Libre **01.00** ouvert | un nouveau programme `reglage.elf`, envoyé en premier | **extinction complète** |
| Live Share Libre 01.01 (programmes identiques à la 01.02) | ouverture pendant le partage, arrêt, reprise | réussi |
| **Lancement du jailbreak** après un redémarrage, 7 fois environ | aucun programme Live Share | **extinctions répétées**, avant toute ouverture de Live Share |

Le dernier point est le plus important : la console s'est éteinte **pendant le jailbreak lui-même**, alors qu'aucun fichier du projet n'avait encore été lancé. Le jailbreak est donc, à lui seul, une cause d'extinction prouvée sur cette console. Pour la 01.00, la cause reste **non prouvée** (voir [PLANTAGE-LIBRE-01.00.md](PLANTAGE-LIBRE-01.00.md)).

## 2. Ce qui touche réellement à la console, dans l'ordre

| Étape | Qui | Ce qui est fait | Niveau de risque |
|---|---|---|---|
| 1. Jailbreak | outil externe (pas ce projet) | faille du système pour prendre la main sur le noyau | **élevé** : une faille qui rate fait souvent planter le noyau, donc éteindre la console. Observé ici. |
| 2. GoldHEN | outil externe | correctifs du noyau, chargeur de programmes (BinLoader) | moyen |
| 3. Démarrage de chaque programme du projet | code du SDK, avant notre `main` | `kexec`, trois correctifs du noyau (écrits sans relire l'ancien contenu), racine et « prison » du processus changées puis remises | moyen : **chaque** envoi passe par là, même un programme d'une ligne |
| 4. Capture (PBS modifié) | `pbs-remote-stream.elf` | relit puis modifie des « portes de débogage » du noyau (refuse si les octets ne sont pas ceux attendus pour ce firmware), change ses droits, s'attache au processus système `SceRemotePlay` avec `ptrace`, y exécute des appels pour ouvrir la capture vidéo, puis se détache et remet les portes | **le plus délicat du projet** : un processus système est arrêté et piloté de l'extérieur |
| 5. Émetteur | `ps4-live-share.elf` | lit la vidéo sur 127.0.0.1:7520, chiffre, envoie en SRT | faible : appels réseau ordinaires, aucun accès au noyau après le démarrage |
| 6. Arrêt | `arret.elf` | crée le fichier d'arrêt de l'émetteur | faible (mais passe aussi par l'étape 3) |
| Application Windows | ce PC | recherche UDP 987, test de 2121 et 7520, FTP | très faible : rien n'est lancé sur la console, le port 9090 n'est jamais touché |

## 3. Causes plausibles des extinctions

| Cause | Arguments | Ce que le projet y peut |
|---|---|---|
| **Échec du jailbreak** | prouvé : extinctions avant toute ouverture de Live Share | rien : outil externe. Attendre 2 min après GoldHEN, ne pas relancer en boucle |
| Démarrage d'un nouveau programme (étape 3) juste après le jailbreak | `reglage.elf` (01.00) était nouveau et envoyé en premier | **aucun nouveau programme** depuis la 01.01 ; une vérification refuse toute construction dont les programmes diffèrent de ceux validés |
| Capture : `SceRemotePlay` arrêté trop longtemps ou laissé dans un mauvais état | code lu : PBS signale lui-même un état « incertain » si l'arrêt se passe mal ; d'où la règle « un seul lancement de PBS par démarrage » | ne jamais relancer PBS après une erreur ; repos ou redémarrage avant un nouvel essai |
| Portes du noyau pas remises (arrêt brutal de la capture) | PBS l'écrit dans son journal (`restore pending`) | même règle ; ne pas tuer la capture à la main |
| Mémoire : programme laissé en vie après un arrêt | l'émetteur s'arrête par fichier d'arrêt ; la capture reste jusqu'au repos | l'application n'envoie aucun programme si le partage tourne déjà |
| Console fatiguée (chaleur, alimentation, disque) | extinction franche possible | non mesurable ici ; aérer la console |

Ce qui est **peu probable** d'après le code : l'application Windows (elle ne lance rien sur la console), l'émetteur après son démarrage (il ne touche pas au noyau), le réseau (un Wi-Fi mauvais coupe l'image, il n'éteint pas la console).

## 4. Différences entre versions qui marchaient et celle qui a planté

| | 01.02 (marche) | 01.00 Libre (extinction) | 01.01 Libre et application actuelle |
|---|---|---|---|
| Programmes envoyés | capture, arrêt, émetteur | **`reglage.elf` en premier**, puis tous recompilés | identiques à la 01.02, à l'octet près |
| Port d'écoute dans l'application console | non | oui | non |
| Réglages | fichier `config.ini` | à la manette, via `reglage.elf` | fichier `config.ini`, écrit par l'application Windows |

C'est pour cela que la nouvelle application Windows **prépare les réglages sur le PC** et les dépose par FTP : la console n'a aucun nouveau programme à lancer.

## 5. Ce que l'application fait pour réduire les risques

- Elle ne lance **jamais** de programme sur la console, ne touche **jamais** au port 9090 (BinLoader), et n'écrit qu'un seul fichier : `/data/ps4-live-share/config.ini`, en gardant l'ancien (`config.avant.ini`) et en relisant le fichier avant de le mettre en place.
- Les contacts avec la console n'ont lieu que sur un clic : « Détecter », « Tester », « Envoyer les réglages ».
- Le délai est limité à 1, 2 ou 3 s, comme dans [SPEC-SOURCE.md](SPEC-SOURCE.md).

## 6. Règles pour le propriétaire de la console

1. **Sauvegarder les parties** avant tout essai (clé USB ou PS Plus) : une extinction brutale peut abîmer des données.
2. Après le jailbreak et GoldHEN, **attendre 2 minutes** sur le menu avant d'ouvrir Live Share Libre.
3. **Un seul lancement de la capture par démarrage.** Après une erreur : mode repos ou redémarrage, puis recommencer.
4. Utiliser le **mode repos** plutôt que l'arrêt complet : le jailbreak reste actif.
5. **Au premier comportement anormal, on arrête.** Pas de « on réessaie pour voir ».
6. Si le jailbreak lui-même éteint la console plusieurs fois de suite : ne pas insister. Ce n'est pas Live Share.

## 7. Ce qui reste expérimental

- Une seule console testée. Autres firmwares et modèles (Slim, Pro) : **non vérifiés**.
- Démarrage complet avec Live Share Libre ouvert en premier (« étape D ») : **réussi le 18/12/2026**, sans extinction. Un seul essai : ça ne prouve pas que le risque est nul.
- 30 minutes en jeu avec l'émetteur 0.3 : **pas encore fait**.
- Risque d'une extinction : **réduit, pas nul**.
