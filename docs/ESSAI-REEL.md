# Premier essai réel de l'application Windows avec la PS4

**Seulement avec l'accord du propriétaire de la console.** Durée : 15 minutes. Au premier comportement anormal de la console (extinction, écran figé, message d'erreur système) : **on arrête tout, on ne réessaie pas**.

## Ce qui est nouveau pour la console dans cet essai
**Rien.** L'application Windows ne lance aucun programme sur la PS4. La console utilise **Live Share Libre 01.01** (identifiant `LIVS00002`), dont les programmes sont identiques, à l'octet près, à ceux de la version 01.02 déjà validée. Ce qui est nouveau est **sur le PC** : l'application qui reçoit.

Seuls contacts du PC avec la console, et seulement sur un clic :
- « Détecter » : une question UDP sur le port 987 (la même que l'application officielle PS Remote Play) ;
- « Tester » : ouverture d'une connexion sur 2121 (FTP) et 7520 (capture) ;
- « Envoyer les réglages » : dépôt de `config.ini` par FTP (l'ancien est gardé en `config.avant.ini`).

## Avant
1. Sauvegarder les parties de la console.
2. La console démarre et les jeux marchent normalement, sans jailbreak.
3. Fermer l'ancien `Regarder-le-direct.cmd` s'il est ouvert (mêmes ports).

## Étape 1 : PC seul (aucun contact avec la console)
1. Ouvrir `PS4LiveShare.exe`.
2. Onglet Réglages > coller l'ancien `config.ini` dans « Reprendre une console déjà réglée ». La console n'aura alors **rien** à changer.
3. « Vérifier les prérequis » : tout doit être vert, sauf ce qui concerne Internet si on reste sur la même box.
4. « Démarrer le direct » : « En attente de la console ».

## Étape 2 : console, comme d'habitude
1. Jailbreak, GoldHEN, BinLoader. **Attendre 2 minutes.**
2. Ouvrir Live Share Libre 01.01.
3. Attendu : l'image arrive dans l'application en moins de 20 secondes. Laisser tourner 5 minutes, avec un jeu lancé.

**Si la console s'éteint pendant le jailbreak** : ce n'est pas l'application ; ne pas insister ([RISQUES-CONSOLE.md](RISQUES-CONSOLE.md)).

## Étape 3 : arrêt
1. PC : « Arrêter le direct ». La console réessaie seule de se connecter : c'est normal et sans risque.
2. PC : « Démarrer le direct ». L'image doit revenir sans rien toucher sur la console.
3. Console : rouvrir Live Share Libre, Rond. Puis mode repos.

## À noter pour le bilan
| Question | Réponse |
|---|---|
| Temps entre l'ouverture de Live Share Libre et l'image | |
| Gels pendant 5 minutes (nombre, durée) | |
| L'image est-elle revenue à l'étape 3.2 ? | |
| Comportement anormal de la console ? | |

Optionnel, un autre jour : « Détecter » et « Tester » avec la console allumée (contacts réseau seulement), puis « Envoyer les réglages » avec le FTP de GoldHEN activé.
