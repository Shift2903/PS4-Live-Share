# Rapport de tests de l'application Windows (1.0.0-beta.1)

> **Sections 1 à 6 : mesuré sur un seul PC, avec une fausse console et un réseau simulé.** Les essais avec la vraie PS4 sont dans la [section 7](#7-essais-réels-avec-la-ps4). Données synthétiques : aucune vraie PS4, aucun vrai réseau domestique, aucune donnée personnelle. Ce n'est **pas** un essai entre deux domiciles.

## 1. Comment c'est simulé
| Élément réel | Remplacé par |
|---|---|
| PS4 et sa capture | `fake_pbs.py` (flux H.264 720p60 de test) + l'émetteur 0.3 compilé pour Windows (même code C que sur la console) |
| Wi-Fi de la console (domicile A) | relais UDP entre l'émetteur et le PC : pertes, retard, gigue, débit limité, coupures |
| Spectateur B à plusieurs km | navigateur Edge sans fenêtre, branché sur une deuxième adresse (127.0.0.2) à travers un second relais réglable |
| Box 49 Mb/s, 4G/5G | réglages du relais B (débit, pertes, retard) |

Ce que la simulation **ne reproduit pas** : la vraie traversée d'une box (NAT, pare-feu, ports à ouvrir), les variations du Wi-Fi réel, la charge de la console pendant un jeu, les réseaux 4G qui changent d'antenne, les vrais serveurs ICE/STUN d'Internet.

## 2. Tests automatiques (`tests/app/test_app.py`)
34 tests, environ 1 minute. Dernières exécutions : **34/34**, deux fois de suite (18/12/2026).

Couvrent : réglages (valeurs refusées, fichier abîmé, import d'un ancien `config.ini`), journaux sans secrets, découverte et test d'une fausse PS4, envoi FTP vérifié avec retour arrière, diagnostic réseau (score honnête, débit non mesuré), direct complet lu par un vrai navigateur, coupure et reprise, mauvais mots de passe refusés, port déjà pris, MediaMTX tué puis relancé, échec au démarrage sans processus restant, API protégée par jeton et `Host`.

## 3. Campagne longue (`tests/app/campagne.py --heures 5`)
**Durée réelle : 5,00 h** (18/12/2026, 00:03 → 05:03). **171 scénarios exécutés, 171 réussis, 0 échec.** 20 scénarios, 8 ou 9 passages chacun.

| Scénario | Passages | Résultat (dernier passage) |
|---|---|---|
| démarrer / arrêter | 9/9 | – |
| coupure Wi-Fi console 3 s | 9/9 | image revenue en 1,5 s |
| coupure Wi-Fi console 12 s | 9/9 | revenue en 11,1 s |
| Wi-Fi console moyen (1 % pertes, 30 ± 15 ms) | 9/9 | 60 im/s, 0 gel |
| Wi-Fi console mauvais (5 % pertes, 60 ± 40 ms) | 9/9 | 60 im/s, 0 gel |
| envoi de A limité à 8 Mb/s | 9/9 | 60 im/s |
| **envoi de A à 3 Mb/s pendant 60 s** | 9/9 | **image figée pendant la limitation** (gel de 55 s), revenue seule à 60 im/s après |
| spectateur B, box 49 Mb/s (20 ± 5 ms) | 9/9 | 60 im/s, 0 gel |
| spectateur B en 4G (1 % pertes, 60 ± 30 ms, 20 Mb/s) | 9/9 | 58 im/s, 0 gel |
| **spectateur B en 4G faible (3 Mb/s)** | 9/9 | **gels pendant la limitation** (jusqu'à 31 s), revenue seule après |
| coupure du spectateur B 5 s | 9/9 | revenue, 60 im/s |
| A et B dégradés en même temps | 8/8 | 59,6 im/s, 0 gel |
| 4 spectateurs pour 3 places | 8/8 | le 4e refusé, puis accepté quand une place se libère |
| lecteur fermé puis rouvert | 8/8 | – |
| flux de la console coupé puis repris | 8/8 | revenu en 12,3 s |
| mauvaise configuration | 8/8 | refusée avec un message clair |
| port déjà utilisé | 8/8 | refusé avec un message clair |
| serveur vidéo tué brutalement | 8/8 | erreur affichée, aucun processus restant |
| application redémarrée | 8/8 | – |
| endurance 20 min, 2 spectateurs, réseau variable | 8/8 | 60 im/s chacun, 0 gel ; mémoire MediaMTX +0,4 Mo en 20 min |

**Ce qu'il faut retenir :**
- La vidéo demande environ 4,5 Mb/s. **En dessous, l'image se fige** : c'est attendu, la version 1.0 n'adapte pas la qualité. Elle repart seule quand le débit revient.
- Les compteurs « paquets perdus » de SRT sont élevés avec 1 à 5 % de pertes (environ 21 000 en 60 s), mais ces paquets sont renvoyés et l'image reste fluide.
- Les chiffres d'images négatifs dans `rapport.md` pendant les limitations à 3 Mb/s sont un artefact de mesure : le lecteur se reconnecte et son compteur repart à zéro.
- La fluidité est mesurée en images affichées, pas en qualité d'image.

## 4. Ressources (CPU, mémoire)
Voir la section 4 bis (relevé continu de 30 min). Pendant les 15 premières minutes de la campagne : application 44–49 Mo, MediaMTX 48–56 Mo, CPU de chacun sous 4 % d'un PC de bureau. Le relevé s'est ensuite arrêté à cause d'un défaut de l'outil de mesure (corrigé). Sur les 8 passages d'endurance (répartis sur les 5 h), la mémoire de MediaMTX n'a pas augmenté de plus de 0,4 Mo par passage, et aucun processus n'est resté après la campagne.

## 4 bis. Relevé continu de 30 minutes (18/12/2026, 05:05 → 05:34)
57 mesures, une toutes les 30 s, pendant un direct avec 2 spectateurs et un réseau variable :

| Programme | Mémoire début → fin (max) | CPU moyen (max) |
|---|---|---|
| Application | 48 → 50 Mo (50) | 2,5 % (3,5) |
| MediaMTX | 58 → 61 Mo (62) | 3,0 % (6,2) |
| Navigateur de test | 55 → 55 Mo | – |

59,7 images/s pour chaque spectateur, 0 gel, 1 seul MediaMTX du début à la fin, aucun processus restant après. Une hausse de 3 Mo en 30 min ne permet pas de conclure à une fuite ; un relevé de plusieurs heures serait nécessaire pour l'exclure.

**Durée totale de test automatisé : 5 h 30** (campagne 5,00 h + relevé 0,50 h), plus environ 10 exécutions de la suite rapide.

## 5. Bugs trouvés pendant les tests
Voir [BUGS-CONNUS.md](BUGS-CONNUS.md) : 9 défauts de l'application corrigés, 3 défauts des outils de test corrigés, aucun défaut connu restant dans les scénarios simulés.

## 6. Ce qui n'a pas pu être testé
| Sans vraie PS4 | Sans vrai Internet entre deux domiciles |
|---|---|
| L'application Windows avec la vraie console | Traversée des box (ports, NAT) |
| Recherche de la console (UDP 987) sur un vrai réseau | Spectateur réellement en 4G/5G |
| Envoi des réglages par le FTP de GoldHEN | Sécurité de la page exposée sur Internet |
| Charge de la console pendant un jeu | Débit réel du Wi-Fi de la console |

Protocole du premier essai réel : [ESSAI-REEL.md](ESSAI-REEL.md).

## 7. Essais réels avec la PS4
18/12/2026, PS4 Fat 14.00, GoldHEN 2.4b18.14, console et PC sur la même box (Wi-Fi). Faits par le propriétaire du projet, d'après le journal de l'application.

| Essai | Résultat |
|---|---|
| **Nouvel utilisateur** : application Windows ouverte pour la première fois, « Préparer », « Vérifier », « Détecter », « Tester », « Envoyer les réglages », « Démarrer le direct », puis Live Share Libre 01.01 ouverte sur la console | réussi : console trouvée, réglages envoyés et vérifiés, **image reçue 3 s** après la connexion de la console. 2 gels d'environ 2 s, avec un téléchargement en cours sur la console |
| Arrêt : « Arrêter le direct », puis Rond dans Live Share Libre | propre des deux côtés, aucun processus restant sur le PC |
| **Console éteinte puis rallumée**, jailbreak, Live Share Libre ouverte **en premier** | réussi : direct 20 s après le démarrage côté PC, **aucun gel** |

Pas encore essayé en vrai : console ou spectateurs sur une autre box (mode à distance), 30 min en jeu avec cette application, autres consoles et firmwares.

## Refaire les tests
```powershell
python -m unittest tests/app/test_app.py -v
python tests/app/campagne.py --heures 5
```
Ne pas lancer les deux en même temps sur le même PC.
