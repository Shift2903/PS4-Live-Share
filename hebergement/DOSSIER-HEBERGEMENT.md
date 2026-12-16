# Héberger PS4 Live Share sur Internet

Dossier du 16/12/2026. Rien n'a été acheté, créé, déployé ni modifié en ligne : tout est prêt, mais à l'arrêt.

> **Mise à jour du 16/12 au soir : voir [CHOIX-SERVEUR.md](CHOIX-SERVEUR.md).** Le VPS-1 est en rupture de stock partout, et la conclusion est devenue : ne pas payer tout de suite. Ce dossier reste valable pour l'architecture, la sécurité et l'installation.

## L'essentiel

- **Choix recommandé : un VPS OVH « VPS-1 », 5,39 € TTC par mois, sans engagement**, dans un centre français (Gravelines, Roubaix ou Strasbourg). Le site et le domaine restent où ils sont.
- **Ce choix sort de ta règle des 0 €.** La seule voie gratuite sérieuse, Oracle, n'a toujours pas de machine disponible à Paris, et Oracle peut reprendre une machine gratuite jugée inactive.
- **L'installation a été testée sur PC**, dans une machine Ubuntu jetable : déploiement complet par SSH, refus des inconnus, retrait d'un spectateur, vidéo 720p60 reçue en WebRTC. Elle n'a **pas** été testée sur un vrai VPS ni à travers Internet.
- La mise en ligne demande un achat, un enregistrement DNS et un changement de réglage sur la console : trois actions qui attendent ton accord.

## 1. Architecture retenue

```text
Console (PBS + notre émetteur)
   │  SRT chiffré AES-128, UDP 8890, sortie seulement
   ▼
VPS OVH, stream.ondewave.fr
   ├─ MediaMTX 1.22.1 : reçoit le SRT, distribue en WebRTC (UDP 8189, repli TCP 8189)
   └─ Caddy : HTTPS 443, ne laisse passer que l'entrée du lecteur (/live/whep)
   ▲
   │  WebRTC chiffré
Navigateur du spectateur ← page du lecteur : live.ondewave.fr (Cloudflare Pages, gratuit, déjà en ligne)
```

- **Aucun port à ouvrir** chez la joueuse ni chez le spectateur : les deux appellent le serveur.
- Le serveur **ne réencode rien**, il recopie. Un petit processeur suffit.
- Le site est séparé du serveur : si le VPS tombe, la page s'ouvre encore et affiche que le live est indisponible.

**Charge mesurée sur ce PC (i3-7100T de 2017), flux d'essai 720p60 :**

| Spectateurs | Processeur (100 % = un cœur) | Mémoire de MediaMTX |
|---|---|---|
| 1 | 14 à 16 % | 28 Mo |
| 5 | 32 % | 50 Mo |
| 10 | 56 à 59 % | 123 Mo |

**Trafic :** environ 2 Go sortants par heure et par spectateur à 4,5 Mb/s. Pour 100 h par mois, 200 Go.

## 2. Les deux meilleures alternatives

**A. Infomaniak VPS Lite, la moins chère des payantes.** 1 cœur, 2 Go de mémoire, 500 Mb/s, trafic illimité, hébergé en Suisse. Prix affiché : 2,70 (CHF) HT par mois, payé un an d'avance. Un comparatif tiers donne 3,00 € HT en paiement mensuel, soit environ 3,60 € TTC. Pas de garantie de disponibilité ni de sauvegarde. Le guide du pare-feu montre qu'on ajoute ses propres règles, mais **ne cite pas l'UDP** : à faire confirmer par leur support avant d'acheter. Les mêmes fichiers d'installation devraient convenir.

**B. Oracle Always Free, 0 €.** Techniquement suffisant, et le projet est déjà préparé pour. Deux obstacles : aucune machine libre à Paris depuis le 14/12, et une machine considérée comme inactive pendant 7 jours peut être reprise. Un relais qui ne sert que quelques heures par semaine correspond à ce profil. Bon lot de consolation, mauvaise base pour quelque chose de durable.

## 3. Coût mensuel réel

| Poste | Coût |
|---|---|
| VPS-1 OVH, sans engagement, sans frais d'installation | **5,39 € TTC** (4,49 € HT) |
| Avec 12 mois payés d'avance | 4,57 € TTC |
| Trafic, adresse IPv4, anti-DDoS, sauvegarde hebdomadaire | compris |
| Site du lecteur (Cloudflare Pages), certificat HTTPS | 0 € |
| Domaine `ondewave.fr` | déjà payé, inchangé |

Conseil : prendre **un mois sans engagement**, valider un vrai direct, puis décider.

## 4. Comparaison et avantages

Le SRT et le WebRTC ont besoin d'UDP entrant : c'est ce qui élimine beaucoup d'offres. Latence : estimation entre la console et l'écran, avec le réglage SRT de 500 ms ; aucun de ces serveurs n'a été mesuré.

| Solution | Prix mensuel | Débit et trafic | SRT + WebRTC avec MediaMTX | Latence estimée | Risque principal | Entretien | Verdict |
|---|---|---|---|---|---|---|---|
| **OVH VPS-1** | 5,39 € TTC | 500 Mb/s, illimité | Oui | 0,7 à 1,1 s | Anti-DDoS qui prend le flux pour une attaque | Faible | **Retenu** |
| **Infomaniak VPS Lite** | env. 3,60 € TTC (tiers) | 500 Mb/s, illimité | Probable, UDP à confirmer | 0,7 à 1,1 s | Pas de garantie de service | Faible | **Alternative A** |
| **Oracle Always Free** | 0 € | 10 To/mois ; 50 Mb/s sur la petite forme | Oui | 0,7 à 1,1 s | Pas de place, reprise si inactif | Moyen | **Alternative B** |
| IONOS VPS S+ | 6 € TTC + 10 € au départ | 1 Gb/s, illimité | Oui en principe | 0,7 à 1,2 s | Pas de centre français affiché | Faible | Correct, plus cher |
| Contabo VPS 4 | 6,40 € TTC, prix promo sur 24 mois | 200 Mb/s, « illimité » avec réserve | Oui en principe | 0,7 à 1,2 s | Prix qui remonte, frais de départ possibles | Faible | Non |
| Hetzner CX23 | 5,99 € HT | 20 To | Oui en principe | 0,7 à 1,2 s | Affiché indisponible | Faible | À revoir si le stock revient |
| netcup VPS 500 | dès 8,26 €, 12 mois | suffisant | Oui en principe | 0,7 à 1,2 s | Engagement | Faible | Trop cher ici |
| Scaleway DEV1-S | env. 9,50 € avec IPv4 (tiers) | 200 Mb/s | Oui en principe | 0,7 à 1,1 s | Prix | Faible | Trop cher ici |
| AWS Lightsail | 5 $ HT environ | 1 To/mois | Oui en principe | 0,7 à 1,1 s | Facturation au-delà du quota | Moyen | Sans avantage sur OVH |
| Fly.io, offre gratuite | 0 € sous 5 $ d'usage, soit **environ 20 h de live par mois** | 0,02 $ par Go | Incertain | inconnue | Réponses UDP perdues depuis l'Europe, signalement sans solution trouvée ; carte bancaire requise | Élevé | Trop fragile |
| Google e2-micro | 0 €, puis facturé | **1 Go/mois** | Oui | plus élevée (États-Unis) | Facture après 30 min de live | Moyen | Non |
| Cloudflare Stream | 1 $ pour 1 000 min vues, plus le stockage | géré | **Non** : un flux reçu en SRT ne peut pas être lu en WebRTC | plusieurs secondes | Ne répond pas au besoin | Très faible | Non |
| Cloudflare Realtime | 0 € jusqu'à 1 000 Go/mois | géré | Pas de SRT : émetteur et lecteur à réécrire | faible | Gros chantier | Élevé | Non pour l'instant |
| Hébergement web OVH mutualisé | selon l'offre | | **Impossible** : ni accès root, ni UDP, ni programme permanent | | | | Non |
| PC ou mini-PC à la maison, avec relais Cloudflare TURN | 0 € + électricité | connexion de la maison | Oui pour MediaMTX ; passage par TURN non testé | variable | Appareil toujours allumé, dépend de la box | Moyen | Secours possible, exclu par le cahier des charges |

**Pourquoi OVH plutôt que moins cher :** environ 1,80 € d'écart par mois avec Infomaniak, pour une disponibilité garantie à 99,9 %, une sauvegarde hebdomadaire, des centres en France, un compte que tu as déjà et l'absence de doute sur l'UDP.

**Inconvénients d'OVH :** il n'est pas gratuit, l'entretien du système est à ta charge (mises à jour de sécurité automatisées par nos scripts), et sa protection anti-DDoS peut gêner un flux vidéo.

## 5. Sécurité et configurations

| Menace | Protection en place |
|---|---|
| Quelqu'un publie à la place de la console | Phrase secrète SRT **et** mot de passe de publication ; une deuxième source est refusée pendant un direct |
| Un inconnu regarde | Code personnel aléatoire de 24 caractères, seule son empreinte est sur le serveur |
| Un lien a fuité | Retrait de cette personne seule, sans couper le direct |
| Interception | SRT en AES-128, WebRTC et HTTPS chiffrés |
| Autre site qui utilise le serveur | Seul `live.ondewave.fr` est accepté par les navigateurs |
| Exploration du serveur | Tout ce qui n'est pas l'entrée du lecteur répond 404 ; RTSP, RTMP et HLS coupés, mesures lisibles seulement depuis le serveur |
| Attaque SSH | Clé obligatoire, mots de passe refusés |
| Conteneur compromis | Aucun privilège, configuration en lecture seule, images figées par empreinte |

**Ports ouverts :** TCP 22 (SSH), 80 et 443 ; UDP 8890 (console) ; UDP et TCP 8189 (vidéo). Rien d'autre. Les ports vidéo restent visibles, car l'adresse de la console et celles des spectateurs changent : c'est le secret qui protège, pas l'adresse.

**À savoir :** retirer un spectateur bloque ses nouvelles connexions, pas une lecture déjà ouverte. L'option `--couper` l'arrête aussi, au prix d'environ 5 s de coupure pour tous.

**Gérer les spectateurs**, depuis le serveur :

```bash
./spectateurs.sh ajouter paul      # affiche son lien une seule fois
./spectateurs.sh retirer paul
./spectateurs.sh lister
```

### Ce qui est réutilisé, ce qui change

| Élément | Décision |
|---|---|
| Site du lecteur, `player.js`, Cloudflare Pages, `live.ondewave.fr` | **Gardé tel quel** |
| Domaine chez OVH, DNS chez Cloudflare | **Gardé** ; un seul enregistrement `stream` à ajouter |
| Caddyfile, pare-feu, principe Docker | **Repris**, avec de petites adaptations |
| MediaMTX 1.9.3 | **Remplacé** par 1.22.1, qui tolère 10 s de silence au lieu de 2 |
| Code spectateur unique | **Remplacé** par un code par personne |
| `tools/oracle/` | Gardé pour l'alternative B ; installe encore l'ancienne version du dossier `cloud/` |
| Hébergement web OVH | Inutile ici |

## 6. Fichiers prêts

Dans `hebergement/` (nouveau dossier, rien n'est remplacé, aucun secret dedans) :

| Fichier | Rôle |
|---|---|
| `deployer-vps.ps1` | Installe tout depuis ce PC, puis rapatrie les secrets hors du dépôt |
| `serveur/setup-vps.sh` | Installation sur le VPS ; peut être relancé |
| `serveur/docker-compose.yml`, `Caddyfile`, `mediamtx.template.yml` | Configuration |
| `serveur/init-secrets.sh`, `generer.sh`, `spectateurs.sh` | Secrets et spectateurs |
| `serveur/serveur.sh`, `EXPLOITATION.md` | Démarrer, arrêter, diagnostiquer, suivre un direct |
| `lecteur/player.js` | Lecteur amélioré, à mettre en ligne plus tard à la place de `website/player.js` |
| `maison/regarder.py` | Regarder depuis ce PC, sans serveur |
| `serveur/open-firewall.sh` | Nécessaire chez Oracle, sans effet gênant ailleurs |
| `essai-serveur.sh` | 22 contrôles à lancer sur le serveur |

**Essais faits sur PC :** installation deux fois de suite par `deployer-vps.ps1`, 22 contrôles sur 22, redémarrage de la machine avec reprise seule, et notre émetteur 0.3 (version PC) connecté 68 s sans perte. L'essai tournait sous Ubuntu 26.04 ; le VPS conseillé est en 24.04. Le certificat Let's Encrypt n'a pas été testé : il exige le vrai nom de domaine.

**Deux défauts trouvés et corrigés grâce à ces essais :** un spectateur ajouté juste après un autre pouvait rester refusé, et un simple avertissement de SSH pouvait arrêter le déploiement.

## 7. Mise en ligne, étape par étape

1. **Commander** un VPS-1 chez OVH : Gravelines, Roubaix ou Strasbourg (pas une « Local Zone »), Ubuntu 24.04, 1 mois sans engagement. Coller la clé **publique** `%USERPROFILE%\.ssh\id_ed25519.pub` à la commande. *(Toi.)*
2. **Vérifier l'accès** avec l'adresse reçue : `ssh ubuntu@ADRESSE`.
3. **Arrêter la tâche Oracle** du PC, pour qu'elle n'installe pas un second serveur. *(Avec ton accord.)*
4. **Ajouter le DNS** chez Cloudflare : type A, nom `stream`, adresse du VPS, **nuage gris**. *(Avec ton accord.)*
5. **Installer**, depuis la racine du projet :

   ```powershell
   .\hebergement\deployer-vps.ps1 -Ip ADRESSE
   ```

6. **Contrôler** avec une courte vidéo H.264 720p60 (`video.h264`) :

   ```powershell
   scp hebergement/essai-serveur.sh video.h264 ubuntu@ADRESSE:
   scp $env:USERPROFILE\.ps4-live-share\secrets-vps.txt ubuntu@ADRESSE:ps4-live-share/a-recuperer.txt
   ssh ubuntu@ADRESSE "sudo apt-get -y install ffmpeg; sudo bash essai-serveur.sh ~/ps4-live-share ~/video.h264; shred -u ~/ps4-live-share/a-recuperer.txt"
   ```

   Attendu : « Résultat : 0 échec(s). »
7. **Créer ton lien** avec `./spectateurs.sh ajouter <prénom>` et l'ouvrir sur un téléphone en 4G, Wi-Fi coupé.
8. **Tester un direct de 30 min depuis le PC** à travers Internet, sans la console.
9. **Préparer la console** : `config.ini` avec `SERVER_HOST=stream.ondewave.fr`, les deux secrets de `secrets-vps.txt` et `SRT_LATENCY_MS=500`. *(Avec ton accord, dans une séance prévue.)*
10. **Faire un vrai direct**, puis décider de garder ou non le VPS.

**Retour arrière :** supprimer l'enregistrement DNS `stream`, remettre l'ancien `config.ini`, résilier le VPS. Le site et l'essai local continuent de fonctionner.

## 8. Risques encore présents

1. **Le Wi-Fi de la console reste la première cause de coupure.** Un meilleur serveur supporte mieux les trous, il ne les supprime pas.
2. **Anti-DDoS d'OVH :** un flux UDP continu peut être pris pour une attaque. À surveiller au premier long direct ; OVH propose des profils de trafic pour l'ajuster.
3. **Trajet par Internet jamais testé** de bout en bout, ni la latence réelle.
4. **Réseaux très fermés** (entreprise, hôtel) : si l'UDP et le TCP 8189 sont bloqués, pas d'image. Un relais TURN serait alors à ajouter.
5. **Serveur unique :** une panne du VPS coupe le direct. Acceptable pour un usage privé.
6. **Après un plantage de l'émetteur**, MediaMTX 1.22.1 peut refuser la nouvelle connexion pendant 10 s au plus.
7. **`verifier-deploiement.ps1`** attend l'ancien format de secrets. Pour le VPS, utiliser `essai-serveur.sh`.

## Sources

Pages officielles lues le 16/12/2026 sauf mention contraire. Les prix peuvent changer.

- OVH : [offre VPS](https://www.ovhcloud.com/fr/vps/), et le catalogue public de l'API OVH pour les prix TTC
- Oracle : [ressources Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- Infomaniak : [VPS Lite](https://www.infomaniak.com/fr/hebergement/vps-lite), [pare-feu](https://faq.infomaniak.com/2822), [prix mensuel selon un tiers](https://comparateurcloud.fr/avis-infomaniak/)
- [IONOS](https://www.ionos.fr/serveurs/vps), [Contabo](https://contabo.com/en/vps/), [Hetzner](https://www.hetzner.com/cloud/), [netcup](https://www.netcup.com/en/server/vps), [AWS Lightsail](https://aws.amazon.com/lightsail/pricing/), [Google Cloud](https://cloud.google.com/free/docs/free-cloud-features)
- Scaleway : prix repris d'un site tiers, page officielle illisible pendant la recherche
- Fly.io : [tarifs](https://fly.io/docs/about/pricing/), [UDP](https://fly.io/docs/networking/udp-and-tcp/), [signalement de pertes UDP](https://community.fly.io/t/udp-replies-from-fly-global-services-lost-on-most-flows-inbound-fine-which-breaks-quic/28933)
- Cloudflare : [Stream et WebRTC](https://developers.cloudflare.com/stream/webrtc-beta/), [Realtime](https://developers.cloudflare.com/realtime/sfu/pricing/), [TURN](https://developers.cloudflare.com/realtime/turn/)
- MediaMTX : [authentification](https://mediamtx.org/docs/usage/authentication)
