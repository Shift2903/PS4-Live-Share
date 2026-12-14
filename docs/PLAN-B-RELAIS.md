# Plan B : où faire tourner le relais si Oracle reste plein

Recherche du 14/12/2026. Le critère est strict : **0 € par mois, durablement**, pour un flux de 4,5 Mb/s regardé par un seul spectateur. Ce flux représente environ **2 Go sortants par heure de live**, soit 60 à 100 Go par mois pour un usage régulier.

## Résumé

| Option | Gratuit durablement ? | Trafic sortant gratuit | Changements dans le projet | Verdict |
|---|---|---|---|---|
| **Oracle Always Free (actuel)** | Oui | 10 To/mois | Aucun | **Garder** : il faut seulement obtenir la VM |
| Oracle : essais par script (API) au lieu du navigateur | Oui | 10 To/mois | Aucun (script sur le PC) | **Recommandé** pour obtenir la VM plus vite |
| Cloudflare Realtime (SFU) | Oui, dans la limite gratuite | 1 000 Go/mois (SFU + TURN) | **Lourds** : plus de SRT, plus de MediaMTX, nouvelle API | Plan C seulement |
| Google Cloud, e2-micro gratuite | La VM oui, le trafic non | **1 Go/mois** | Aucun | **Non** : facturé après environ 30 min de live par mois |
| AWS (offre depuis juillet 2025) | Non : 6 mois ou crédits épuisés | Selon les crédits | Aucun | **Non** : pas durable |
| Héberger le relais sur un PC chez toi | — | — | — | **Exclu** par le cahier des charges (pas de PC chez le joueur) |

## Détails

### Oracle : rester, mais mieux réessayer

- « Out of capacity » veut dire qu'Oracle n'a plus de machine physique libre pour cette forme dans la zone demandée. D'après des retours d'utilisateurs, de la capacité se libère au fil des jours. Ce n'est pas immédiat.
- Une VM *Always Free* doit être créée dans la **région d'origine** (Paris pour ce compte). Une autre région ne donne pas de VM gratuite, et ouvrir un second compte enfreint les conditions d'Oracle.
- Les essais actuels passent par le navigateur, deux fois par heure, uniquement quand le PC, Chrome et la session Claude sont ouverts. Un **script en ligne de commande** pourrait réessayer toutes les quelques minutes, avec une attente croissante après chaque échec, depuis une tâche planifiée Windows, sans navigateur. Il faut pour cela une **clé d'API Oracle** : c'est un identifiant, donc c'est toi qui la crées (Profil → Clés d'API) et qui la gardes hors du dépôt. Attention : des essais trop rapprochés déclenchent « Too many requests » (vu le 14/12 à 22 h 35). Il faut donc espacer les essais, par exemple toutes les 5 minutes.
- **Fait** : ce script existe, voir [`tools/oracle/LISEZMOI.md`](../tools/oracle/LISEZMOI.md).
- La forme **E2.1.Micro** (1 Go de RAM) suffit pour un seul spectateur : MediaMTX ne réencode rien.

### Cloudflare Realtime (plan C)

- 1 000 Go sortants gratuits par mois, partagés entre le SFU et le TURN. Au-delà, 0,05 $ par Go.
- La source devrait publier en **WebRTC** au lieu de SRT. Le WebRTC est chiffré, donc la règle « jamais de protocole non chiffré » reste respectée. En revanche, c'est bien plus difficile à produire depuis une console qu'un flux MPEG-TS sur SRT.
- Il faudrait un petit service (un Worker Cloudflare) pour créer les sessions et vérifier le code spectateur. Le lecteur et la spec de la source seraient à réécrire.
- À n'envisager que si Oracle reste bloqué plusieurs semaines.

### Écartées

- **Google Cloud** : la VM e2-micro est gratuite (régions des États-Unis seulement), mais seulement 1 Go sortant par mois est offert. Un seul live dépasse cette limite.
- **AWS** : depuis juillet 2025, les nouveaux comptes ont des crédits et une offre gratuite de 6 mois, puis le compte expire ou devient payant.

## Sources

- [Cloudflare Realtime SFU — tarifs](https://developers.cloudflare.com/realtime/sfu/pricing)
- [Google Cloud — offre gratuite Compute Engine](https://cloud.google.com/free/docs/compute-getting-started)
- [AWS — nouvelle offre gratuite (juillet 2025)](https://aws.amazon.com/about-aws/whats-new/2025/07/aws-free-tier-credits-month-free-plan)
- [SSD Nodes — « Out of host capacity » chez Oracle et script de nouvel essai](https://www.ssdnodes.com/learn/oracle-out-of-host-capacity-retry-script)
