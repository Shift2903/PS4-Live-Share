# Audit et bilan du 16/12/2026 au soir

Travail fait sur PC seulement. Aucun contact avec la console, aucun achat, compte, DNS, déploiement, commit ni push.

## Avancement : environ 70 %

Estimation pondérée, pas une mesure.

| Bloc | Poids | Acquis | Pourquoi |
|---|---|---|---|
| Capture et émetteur sur la console | 35 | 29 | 30 min sans coupure de session, mais sur l'écran d'accueil ; la 0.3 n'a pas tourné en jeu |
| Serveur | 20 | 16 | Tout passe dans une machine Linux locale ; jamais installé sur un vrai serveur |
| Lecteur et accès privé | 15 | 13 | Lecteur amélioré testé sur PC, pas encore en ligne |
| Résistance au Wi-Fi | 15 | 9 | Réserve de 3 s mesurée sur PC, pas sur la console |
| Trajet par Internet | 15 | 3 | Tout est préparé, rien n'est essayé |

## Audit

| Fonctionnalité | État réel | Preuve concrète | Travail restant | Sans PS4 ? |
|---|---|---|---|---|
| Capture 720p60 (PBS) | Terminé | 30 min le 15/12 (RDR2) et le 16/12 | Un lancement par démarrage de la console | Non |
| Émetteur 0.2 | Terminé, remplacé | 30 min le 15/12, 6 coupures | Aucun | – |
| Émetteur 0.3 | Partiel | 30 min le 16/12, 0 coupure de session ; 10 suites sur 10 sur PC | Essai en jeu, intégration dans `emitter/` | Intégration : oui |
| Réserve de 3 s | Partiel | 87,5 % d'images intactes contre 74,1 % sur PC | Essai sur la console | Non |
| Lecture de PBS pendant les coupures | Terminé | Console : boucle de l'émetteur 5 ms au pire | Aucun | – |
| Chiffrement SRT | Terminé | Mauvaise phrase secrète refusée ; calculs identiques à OpenSSL | Aucun | – |
| MediaMTX 1.22.1 | Partiel | 30 min avec la console ; 22 contrôles sur 22 sous Linux | Vrai serveur | Oui |
| Lecteur en ligne | Partiel | 30 min le 16/12, une seule connexion | Afficher les trous sans se tromper | Oui |
| Lecteur amélioré | Terminé sur PC | Trous de 8 et 14 s, arrêt, mauvais code, réseau bloqué | Mise en ligne, avec accord | Oui |
| Accès privé | Terminé sur PC | Faux code, autre site et code retiré refusés | Vérifier sur le vrai serveur | Oui |
| Regarder depuis le PC (`regarder.py`) | Terminé sur PC | 10 contrôles sur 10 | Essai avec la console | Non |
| Diagnostic Wi-Fi (`wifi.py`) | Terminé | 13 tests, relevé réel box et Internet | Relevé pendant un direct | Non |
| Démarrage, arrêt, diagnostic du serveur | Terminé sur PC | Quatre situations essayées sous Linux | Vrai serveur | Oui |
| HTTPS avec un vrai certificat | Non commencé | Certificat local seulement | Serveur et DNS | Oui |
| Serveur gratuit Oracle | Bloqué | Aucune place à Paris depuis le 14/12 | Attendre ou abandonner | Oui |
| Trajet par Internet | Non commencé | – | Serveur d'essai | Non |

## Tests de ce soir

| Test | Résultat |
|---|---|
| Réserve 0,5 / 2 / 3 s, mêmes 15 trous en 5 min | 74,1 / 82,7 / 87,5 % d'images intactes |
| Réserve 3 s sans limite de débit | 90,0 % |
| `tests/lecteur/test_regarder.py` | 10 sur 10 |
| `tests/reseau/test_wifi.py` | 13 sur 13 |
| `hebergement/essai-serveur.sh`, Ubuntu 26.04 sous WSL | 22 sur 22 |
| `serveur.sh` : arrêté, démarré, sans et avec source | Conforme, aucun secret affiché |
| Émetteur 0.3 sous Linux, détecteur d'erreurs mémoire, MediaMTX 1.22.1 | Aucune erreur mémoire ; chiffrement, SRT et chaîne complète sans échec ; **coupures : 1 échec** |

**L'échec :** après un redémarrage du serveur pendant une coupure, image revenue en 6,2 s pour une limite de 6 s. L'émetteur s'était reconnecté en 2 s ; le reste est la sonde de mesure, sous Linux avec un programme ralenti. Sous Windows : 5,3 à 5,8 s. La limite n'a pas été modifiée.

**Lecteur, ancien contre nouveau, trou de 8 s :** l'ancien affiche « le stream n'est pas lancé » après 6 s, ferme, et ne revient que 2,6 s après le réseau. Le nouveau affiche « Signal faible » et l'image revient en 1,1 s. Contrepartie : après un vrai arrêt, il met environ 10 s à afficher « Hors ligne ».

## Ce qui reste hypothétique

- La réserve de 3 s améliorera la console autant que le PC.
- Le Wi-Fi de la console sera meilleur dans son logement habituel : 49 Mb/s est un débit, pas une mesure de stabilité.
- OVH ne bloquera pas le flux avec son anti-DDoS.
- Une petite machine à 1 cœur suffit pour 10 spectateurs : calculé, pas essayé.

## Correction, 22 h 45

Les relevés « PC vers Internet » de `wifi.py` avant cette heure ne valent rien : ils visaient `1.1.1.1`, adresse à laquelle la box répond elle-même. L'outil vise maintenant `1.0.0.1`. Les mesures vers la box et la console ne sont pas touchées.
