# Plan gratuit : la console envoie directement à ton PC

Choix du 16/12/2026 : un seul spectateur, aucun abonnement, au pire un achat unique. Le VPS devient le plan de secours.

```text
PS4 (chez elle) ── SRT chiffré, UDP 8890 ──▶ ta box ──▶ ton PC : MediaMTX + lecteur (localhost)
```

Tout est libre et gratuit : MediaMTX, notre émetteur, notre lecteur. Aucun HTTPS ni site nécessaire : la page reste sur ton PC.

## Étapes
| # | Étape | Qui | Accord requis | État |
|---|---|---|---|---|
| 1 | 30 min en jeu avec la réserve de 3 s | les deux | donné | **fait le 16/12** : 0 coupure, 11,8 s de gel |
| 2 | Vérifier que ta box a sa propre adresse IPv4 (page d'état de la box = adresse vue d'Internet) | toi | non | **fait le 16/12 : identiques** |
| 3 | Adapter `regarder.py` à une source venue d'Internet, nouveaux secrets réservés à cet usage | Claude, sur PC | non | **fait le 16/12** : `regarder.py --internet`, 14 contrôles (`tests/lecteur/test_internet.py`) |
| 4 | Adresse fixe du PC dans la box, puis redirection **UDP 8890 seulement** vers le PC | toi | **oui** | à faire |
| 5 | Pare-feu Windows | – | – | **probablement rien à faire** : une règle autorise déjà MediaMTX sur le réseau « Privé ». À confirmer à l'étape 7 |
| 6 | Un nom qui suit l'adresse de ta box, par exemple `direct.ondewave.fr`, mis à jour par le PC | Claude | **oui (DNS)** | à faire ; inutile pour le premier essai |
| 7 | Essai sans console : fausse source depuis un téléphone en partage 4G/5G | les deux | oui | à faire |
| 8 | Changer `SERVER_HOST` dans `config.ini`, console chez elle, 30 min | les deux | **oui** | à faire |

## Sécurité
Un seul port ouvert, chiffré, qui refuse toute source sans le mot de passe et la phrase secrète. Lecteur, API et page restent fermés à Internet. Limiter la redirection à l'adresse de sa box si la tienne le permet. Fermer MediaMTX hors des directs. Garder MediaMTX à jour.

## Limites
PC allumé et sur ton réseau ; toi seul comme spectateur ; ton adresse peut changer (étape 6).

## Si ta box n'a pas sa propre IPv4
Demander une IPv4 complète à l'opérateur, souvent gratuit. Sinon, étudier un relais UDP gratuit (la vidéo reste chiffrée de bout en bout) : pas encore vérifié. En dernier recours, le VPS de `CHOIX-SERVEUR.md`.

## Réglage de la box (étape 4), Livebox ou équivalent
1. Bail DHCP fixe : toujours donner `192.168.1.10` à ce PC.
2. NAT/PAT, nouvelle règle : port externe **8890**, port interne **8890**, protocole **UDP** (pas « les deux »), équipement : ce PC.
3. Ne rien mettre en DMZ, n'ouvrir aucun autre port.

Pour refermer : supprimer ou désactiver cette seule règle. Quand `regarder.py` est arrêté, rien ne répond sur ce port.

## Au quotidien
`python hebergement/maison/regarder.py --internet --diagnostic`. Le programme prévient si l'adresse de la box a changé et compte les connexions refusées.

## Ce qui a été essayé
Sur une installation réelle (décembre 2026) : règle de box créée, port joignable depuis la 4G, connexion sans secrets refusée comme prévu. L'envoi de la console par Internet depuis un autre domicile n'a pas encore été essayé.
