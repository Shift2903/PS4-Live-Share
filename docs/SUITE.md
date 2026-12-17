# Ce qu'il reste à faire (16/12/2026, 23 h 45)
**Acquis sur la console, 16/12 :** icône 01.01, direct par l'adresse publique de la box (console et PC derrière la même box) en 720p60 avec 3 s de délai pendant 2 min, jeu lancé puis quitté sans arrêt de la capture, arrêt par l'icône.

## Essais sur la console du 17/12 au soir (01.02)
- Jeu lancé puis quitté : capture et direct sans coupure.
- Mode repos puis réveil : la capture s'arrête, l'icône relance tout sans redémarrer ; direct revenu en 10 s environ.
- Pas encore vu en vrai : la reprise automatique après `80a70009`.

## Reste à essayer
Sur le Wi-Fi de la console.

**17/12, 9 h 18 :** capture restée active 9 h 40 d'affilée (sans doute sans jeu).
Mode d'emploi pour la personne qui joue : `docs/FICHE-CONSOLE.md`.

**17/12, soir :** la capture, encore active à 11 h 52, s'était arrêtée avant 20 h sans mode repos, extinction ni jeu ; l'icône 01.01 a demandé un redémarrage. Cause inconnue, journal effacé au lancement suivant. La 01.02 garde maintenant ce journal.

## À décider
- **Adresse de la box : activé le 17/12.** Un nom non publié suit l'adresse (`tools/dns/suivre_adresse.py`, lancé par la fenêtre de réception toutes les 5 min). Réglage de la console changé. **Validé le 17/12 à 20 h 04 : la console trouve ce nom** ; retour : `python tests/local/out/console_nom.py <ip> retour` (hors dépôt).
- **Surveillance de la VM Oracle :** inutile depuis le choix du PC.

## Limites connues
- Pas de son : PBS désactive l'audio sur PS4.
- Le PC doit être allumé, avec `Regarder-le-direct.cmd` ouvert (il retient la veille). Le direct se regarde sur ce PC seulement.
- Après un arrêt complet de la console : GoldHEN et BinLoader à réactiver.

## Pour plus tard, une fois que tout marche (demandé le 16/12/2026)
**Page de configuration**, pour partager le projet en open source : chacun règle selon sa connexion, sans toucher au code.
- **Déjà réglable dans `config.ini` :** délai, adresse et port du PC. Il manque seulement la page.
- **À étudier :** résolution, images par seconde et débit. La résolution et la cadence de PBS sont fixées à la compilation (720p, ou 1080p expérimental) : il faudrait plusieurs versions ou modifier PBS.
- **À prévoir aussi :** création des mots de passe à l'installation, test de débit qui propose un réglage, guide d'installation, licences (PBS est en GPL-3.0-or-later).

Ne pas commencer avant que l'usage normal soit validé. Le son passe aussi à la fin.

## Le son : étudié le 17/12, mis de côté
- Le programme de capture (PBS) n'a le son que sur PS5. Sur PS4, son auteur l'a désactivé, y compris dans sa dernière version ; aucune solution publique trouvée.
- Il faudrait trouver soi-même les fonctions audio du firmware 14.00, modifier PBS dans le processus du Remote Play (risque pour la capture vidéo), puis ajouter un encodeur Opus à l'émetteur et synchroniser le tout, avec des redémarrages à chaque essai.
- À reprendre si PBS ajoute un jour le son sur PS4.
