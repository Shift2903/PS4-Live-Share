# Faut-il payer un serveur maintenant ?

Étude du 16/12/2026, 21 h. Prix et stocks relus ce soir sur les sites et catalogues officiels. Rien n'a été acheté, créé ni déployé.

> **Choix du 16/12 au soir : un seul spectateur et aucun abonnement. Voir [PLAN-GRATUIT-PC.md](PLAN-GRATUIT-PC.md).** Cette étude reste le plan de secours.

## Réponse

**Non, pas aujourd'hui.** Trois raisons :

1. **Le serveur conseillé n'est pas en vente en ce moment.** Le VPS-1 d'OVH (5,39 € TTC) est en rupture dans tous ses centres, d'après l'API officielle d'OVH. Les VPS-2, 3 et 4 de la même gamme ne restent disponibles qu'à Singapour et Sydney, trop loin.
2. **Un serveur ne corrige pas le défaut actuel.** Les gels du test du 16/12 viennent de la liaison Wi-Fi de la console, donc d'avant le serveur.
3. **On peut faire le premier essai par Internet pour quelques centimes**, avec un serveur OVH facturé à l'heure, ou gratuitement en recevant la console directement sur ton PC.

**5 à 10 € par mois suffisent largement.** Il n'y a aucune raison de prévoir davantage pour un usage privé.

| Besoin | Choix | Coût |
|---|---|---|
| Meilleure solution gratuite | Recevoir directement sur ton PC, si tu es le seul spectateur | 0 € |
| Premier essai par Internet | OVH Public Cloud **d2-2**, à l'heure, supprimé après l'essai | environ **0,02 € TTC par heure** |
| Meilleure solution payante économique | **OVH VPS-1**, sans engagement, dès son retour en stock | **5,39 € TTC/mois** |
| Projet durable | Le même VPS-1 | 5,39 €, ou 4,57 € TTC/mois payé un an d'avance |

## Quand payer

Payer un mois de VPS-1 quand ces quatre points sont vrais :

1. L'émetteur a tenu 30 min **en jeu** avec la réserve de 3 s, sur le réseau local.
2. La vitesse d'**envoi** du Wi-Fi où jouera la console est connue : 10 Mb/s ou plus.
3. Un essai de 30 min à travers Internet a réussi, sur le serveur à l'heure ou sur le PC.
4. Une date de premier vrai direct est fixée.

Si le VPS-1 est encore en rupture ce jour-là : garder la d2-2 au mois (environ 9 € TTC avec l'adresse IPv4) ou prendre IONOS (6 € TTC, plus 10 € au départ).

## Trafic et débit

Référence : 5 Mb/s par spectateur, soit 2,25 Go par heure. Avec 15 % de marge (en-têtes, chiffrement, renvois) : 2,6 Go.

| Spectateurs | Débit sortant | Pendant 1 h | Avec marge | 40 h par mois, avec marge |
|---|---|---|---|---|
| 1 | 5 Mb/s | 2,25 Go | 2,6 Go | 104 Go |
| 2 | 10 Mb/s | 4,5 Go | 5,2 Go | 207 Go |
| 5 | 25 Mb/s | 11,25 Go | 12,9 Go | 518 Go |
| 10 | 50 Mb/s | 22,5 Go | 25,9 Go | 1,04 To |

La console ajoute 2,25 Go **entrants** par heure, quel que soit le nombre de spectateurs. Chez OVH en Europe, le trafic est compris. Prévoir 60 Mb/s de débit réel pour 10 spectateurs.

## Ton hébergement OVH actuel : inutilisable pour la vidéo

`ondewave.fr` dépend chez OVH d'un **nom de domaine** et, s'il est toujours actif, d'un **hébergement web** mutualisé. Je n'ai pas ouvert ton espace client : l'offre exacte n'est pas vérifiée, mais la conclusion est la même pour toutes.

- OVH documente qu'il n'y a **aucun accès root** sur ces offres. Le SSH n'existe que sur les offres hautes.
- MediaMTX est un programme permanent qui écoute en UDP sur ses propres ports. Un hébergement web sert des pages sur les ports 80 et 443.
- **Un VPS est différent :** c'est une machine entière, où l'on installe ce qu'on veut.
- **Le domaine, lui, sert dans tous les cas.** `live.ondewave.fr` marche déjà, et `stream.ondewave.fr` demandera une ligne DNS chez Cloudflare.

## Comparatif

Colonnes communes à toutes les offres avec accès root : MediaMTX s'installe, SRT entrant et WebRTC sortant sont possibles, `stream.ondewave.fr` peut y mener, HTTPS automatique et gratuit par Caddy, flux privé par codes personnels. Le serveur recopie la vidéo sans la réencoder : environ 6 % d'un cœur par spectateur, mesuré sur un vieux processeur i3.

| Offre | Prix mensuel TTC | Frais en plus | Processeur, mémoire, disque | Débit, trafic | Lieu | Spectateurs raisonnables* | Limites |
|---|---|---|---|---|---|---|---|
| **OVH VPS-1 2027** | **5,39 €** ; 4,57 € sur 12 mois | aucun, IPv4 comprise | 2 cœurs, 4 Go, 40 Go | 500 Mb/s, illimité | Gravelines, Roubaix, Strasbourg | 20 | **En rupture ce soir** ; anti-DDoS |
| OVH VPS-2 2027 | 10,19 € | aucun | 4 cœurs, 75 Go | 1 Gb/s, illimité | idem | 40 | En rupture en Europe ; surdimensionné |
| **OVH Public Cloud d2-2** | **0,0125 €/h** ou 6,85 € | IPv4 : 0,0032 €/h (2,36 €/mois) | 1 cœur, 2 Go, 25 Go | 100 Mb/s, sortie comprise en Europe | France | 10 | Facturée tant qu'elle existe, **même éteinte** : il faut la supprimer |
| IONOS VPS S+ | 6 € | 10 € à la mise en service | 1 cœur, 2 Go, 60 Go | 1 Gb/s, illimité | centre non précisé sur la page | 10 | Remboursé sous 30 jours d'après IONOS |
| Infomaniak VPS Lite | 2,70 CHF HT, un an d'avance | prix TTC en euros à confirmer | 1 cœur, 2 Go, 20 Go | 500 Mb/s, illimité | Suisse | 10 | Aucune disponibilité garantie ; UDP à faire confirmer |
| Hetzner Cloud | dès 5,49 € HT (6,59 € TTC) | IPv4 éventuelle | selon modèle | élevé | Allemagne, Finlande | 10 à 20 | Plusieurs modèles affichés indisponibles |
| Oracle Always Free | 0 € | carte bancaire demandée | ARM 2 cœurs, 12 Go ou petite AMD 1 Go | 10 To/mois ; petite AMD 50 Mb/s | Paris | 8 (AMD), plus en ARM | **Aucune place depuis le 14/12** ; reprise d'une machine inactive ; limites ARM divisées par deux en 2026 |
| Oracle payant à l'usage | 0 € dans les quotas ; sinon env. 15 € (ARM 1 cœur, 6 Go) | facture si dépassement | idem | 10 To gratuits, puis 0,008 € HT/Go | Paris | plus de 20 | Quotas de capacité différents, sans garantie de place ; risque de facture ; exclu par ta règle actuelle |
| Hébergement web OVH | déjà payé | | | | | **0** | Impossible, voir plus haut |
| **Ton PC, en direct** | 0 € | électricité | déjà là | réception de 5 Mb/s seulement | chez toi | toi seul | Un port à ouvrir dans ta box ; PC allumé |

\* Estimations d'après le débit de l'offre et la charge mesurée sur ce PC. Aucun de ces serveurs n'a été essayé.

### Classement

Note de 1 (faible) à 5 (excellent).

| Rang | Solution | Coût | Fiabilité | Compatibilité | Facilité | Évolution |
|---|---|---|---|---|---|---|
| 1 | OVH VPS-1 | 4 | 4 | 5 | 4 | 5 |
| 2 | OVH Public Cloud d2-2 | 5 pour un essai, 3 au mois | 4 | 5 | 3 | 5 |
| 3 | IONOS VPS S+ | 3 | 4 | 4 | 4 | 4 |
| 4 | Infomaniak VPS Lite | 4 | 2 | 3 | 4 | 3 |
| 5 | Ton PC en direct | 5 | 2 | 4 | 3 | 1 |
| 6 | Hetzner | 3 | 4 | 4 | 4 | 5 |
| 7 | Oracle gratuit | 5 | 1 | 4 | 2 | 3 |
| 8 | Oracle payant à l'usage | 3 | 3 | 4 | 2 | 5 |
| – | Hébergement web OVH | 5 | – | 0 | – | – |

## La voie gratuite à laquelle on n'avait pas pensé

Si **tu es le seul à regarder**, aucun serveur n'est nécessaire : la console peut envoyer son flux chiffré directement à ton PC à travers Internet. Le lecteur tourne alors sur ton PC.

- **Ce qu'il faudrait :** une redirection du port UDP 8890 de ta box vers ton PC, et une règle du pare-feu Windows. C'est aujourd'hui interdit par tes consignes, donc rien n'a été fait.
- **Protection :** le flux est chiffré, et une source sans la phrase secrète est refusée. Aucun autre port ne serait ouvert.
- **Limites :** PC allumé, adresse de ta box qui peut changer, aucun autre spectateur. À vérifier aussi : que ta box dispose bien d'une adresse IPv4 à elle.

## Points de vigilance chez OVH

- La documentation d'OVH cite elle-même le **live streaming** parmi les usages que son anti-DDoS peut bloquer à tort. Des profils plus tolérants existent, en bêta. C'est un risque à tester au premier long direct.
- Le stock de la d2-2 n'a pas pu être vérifié : il s'affiche dans l'espace client.
- L'installation a été essayée sous Ubuntu 26.04 (WSL) ; sur le serveur, prendre 24.04 ou 26.04 et lancer `essai-serveur.sh` aussitôt.
- Une instance Public Cloud éteinte reste facturée. Après un essai : **la supprimer**, puis vérifier la page de facturation.

## Sources

- OVH : [offre VPS](https://www.ovhcloud.com/fr/vps/), [catalogue public VPS](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=FR), [stock du VPS-1](https://api.ovh.com/1.0/vps/order/rule/datacenter?ovhSubsidiary=FR&planCode=vps-2027-model1), [tarifs Public Cloud](https://www.ovhcloud.com/fr/public-cloud/prices/), [pas de root en hébergement web](https://docs.ovhcloud.com/en/guides/web-cloud/web-hosting/ssh-on-webhosting), [anti-DDoS et faux positifs](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/dedicated-servers/anti-ddos-vac-profiling)
- Oracle : [Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [questions fréquentes](https://www.oracle.com/cloud/free/faq/), [liste de prix](https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=EUR), [baisse des limites en 2026 (InfoQ)](https://infoq.com/news/2026/07/oracle-cloud-free-tier-limits/)
- [IONOS](https://www.ionos.fr/serveurs/vps), [Infomaniak](https://www.infomaniak.com/fr/hebergement/vps-lite), [Hetzner](https://www.hetzner.com/cloud/)
- Scaleway : page de prix illisible ce soir, offre non classée
