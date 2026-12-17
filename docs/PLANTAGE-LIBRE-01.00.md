# Extinction de la PS4 à l'ouverture de Live Share Libre 01.00 (17/12/2026, vers 21 h 15)
**Cause exacte : non prouvée.** Aucun journal du noyau n'a été récupéré et la panne n'a pas été reproduite. Ce document sépare ce qui est établi de ce qui est supposé.

## Ce que la 01.00 exécutait au démarrage
1. L'application ouvre l'écran, les images et la manette (même code que la 01.02, avec plus d'images).
2. Elle ouvre un port d'écoute sur 127.0.0.1 (`bind`, `listen`, `accept`) : **nouveau**.
3. Elle envoie `reglage.elf` à BinLoader : **nouveau, jamais essayé sur PS4**.
4. `reglage.elf` lit `config.ini`, cherche l'adresse de la console (UDP, sans envoyer de paquet), répond à l'application et se termine.
5. Sans réglages, l'application s'arrête là et affiche « Première utilisation ».

Le PC n'avait jamais envoyé de réglages. D'après le code, la capture, l'émetteur et le programme d'arrêt n'ont donc **pas** été lancés.

## Établi par lecture du code
- Tout programme compilé avec ps4-payload-sdk agit sur le noyau **avant** son `main` : `kexec`, écriture de trois correctifs, changement puis remise de la racine et de la prison du processus (`crt/kernel.c`, `patch.c`, `rtld.c`). Un programme de 1 ligne prend donc le même risque qu'un gros.
- Ces correctifs sont écrits sans vérifier l'ancien contenu (`before` = 0), puis sautés s'ils sont déjà en place. Au premier envoi après un démarrage, ils sont réellement écrits si GoldHEN ne l'a pas déjà fait.
- La 14.00 est bien prévue par le SDK, et la 01.02 suit ce même chemin avec succès.
- La 01.00 envoyait `reglage.elf` en premier ; la 01.02 envoie la capture en premier.
- Aucun des quatre programmes de la 01.00 n'était identique à ceux validés : capture, émetteur et arrêt avaient aussi été recompilés.

## Causes possibles
| Cause | Pour | Contre | Avis |
|---|---|---|---|
| Démarrage de `reglage.elf` (code noyau du SDK) ou sa fin dans BinLoader | seul programme envoyé ; seul code de la séquence qui touche au noyau | même code de démarrage que la 01.02 | **suspect principal** |
| `main` de `reglage.elf` (connexion UDP, réponse locale) | jamais essayé sur PS4 | appels ordinaires, sans droits spéciaux | possible |
| Port d'écoute ouvert dans l'application | absent de la 01.02 | une application ne devrait pas pouvoir éteindre la console | peu probable |
| GoldHEN ou jailbreak instable juste après l'activation | ces plantages existent ; la console venait de redémarrer | la 01.02 marchait le soir même | possible, non mesurable ici |
| Capture, émetteur, arrêt recompilés | jamais essayés | d'après le code, pas encore lancés | très peu probable |
| Matériel, alimentation | extinction d'un coup | coïncidence avec l'ouverture | non exclu |

## Correction : 01.01
Plutôt que de réparer un suspect sans preuve, la 01.01 **n'ajoute aucun programme**.

| | 01.02 (marche) | 01.00 (extinction) | 01.01 |
|---|---|---|---|
| Application `eboot.bin` | référence | différente | **identique à l'octet près** |
| Capture, émetteur, arrêt | référence | tous recompilés | **identiques à l'octet près** |
| `reglage.elf` | absent | envoyé en premier | **absent** |
| Port d'écoute dans l'application | non | oui | **non** |
| Ordre des envois | capture, arrêt, émetteur | réglage, puis capture, arrêt, émetteur | **comme la 01.02** |
| Différences | – | – | nom, identifiant, version, images |

- Le délai se choisit sur le PC : `Live-Share-Libre.cmd --delai 2` (1, 2 ou 3 s, comme dans SPEC-SOURCE).
- Perdu : réglages à la manette, choix de la qualité (il fallait modifier la capture), délai de 5 s (hors contrat).
- `tests/libre/test_paquet.py` fait échouer la construction si un programme diffère de ceux validés. Il refuse la 01.00.
- La 01.00 est gardée hors du dépôt pour l'analyse. **Ne jamais la relancer pour « voir ».**

## Risques restants
- Le même que la 01.02, pas zéro : chaque envoi touche au noyau d'une console jailbreakée.
- Si la cause était GoldHEN, le jailbreak ou le matériel, la 01.01 n'y change rien.
- Une extinction brutale peut abîmer des données : sauvegarder les parties avant.

# Protocole d'essai console, le plus court possible
À faire seulement avec l'accord du propriétaire. **Au premier comportement anormal : on arrête tout, on ne réessaie pas.**

**Avant**
1. Sauvegarder les parties importantes (clé USB).
2. La console démarre, et les jeux marchent normalement.
3. Supprimer l'application Live Share Libre 01.00, et `LiveShareLibre-01.00.pkg` dans `/data/pkg`.
4. Déposer la 01.01, puis relire le fichier : somme `ca9626cccec5a79947b754e51859225b034797af429b4dbc150b7ba9b60fcb16`.

**Étape A : la console est-elle saine ?** Application personnelle seulement.
1. Redémarrer, activer GoldHEN et BinLoader, **attendre 2 minutes** sur le menu, aucun jeu ouvert.
2. Ouvrir Live Share (01.02 ou 01.03, mêmes programmes). Laisser tourner 3 minutes.
3. Si la console s'éteint : Libre n'est pas la seule cause. **Fin des essais.**

**Étape B : ouvrir Libre sans rien envoyer.** Le partage tourne déjà, donc l'application ne doit envoyer aucun programme.
1. Ouvrir Live Share Libre 01.01. Attendu : « Live Share est lancé » en quelques secondes.
2. Attendre 1 minute. Vérifier que l'image arrive toujours sur le PC.

**Étape C : un arrêt, une reprise.** Deux envois déjà validés avec la 01.02.
1. Rond, attendre « Live Share est arrêté », attendre 30 secondes.
2. Croix, attendre « Live Share est lancé ». Fin.

**Étape D : démarrage complet, un autre jour.** Redémarrer, attendre 2 minutes, ouvrir Libre en premier.

| Ce qui se passe | Conclusion permise |
|---|---|
| A échoue | console, GoldHEN ou programmes communs ; la 01.00 n'explique pas tout |
| A passe, B ou C échoue | inattendu : mêmes programmes ; arrêter et analyser |
| A à D passent | 01.01 utilisable ; `reglage.elf` encore plus suspect, mais toujours pas prouvé |

## Résultats du 17/12/2026 (soir)
- **A, application personnelle : réussi.** Direct stable plus de 3 min 30, un gel de 2,8 s.
- **B, ouverture de Libre 01.01 pendant le partage : réussi.** Pas d'extinction, même connexion gardée.
- **C, arrêt puis reprise depuis Libre : réussi**, l'image est revenue sur le PC.
- **D, Libre ouverte en premier après un redémarrage : pas encore fait.**
- La cause de l'extinction de la 01.00 reste non prouvée.

## Arrêt des essais (17/12/2026, après l'étape C)
- Après un redémarrage, la console s'est éteinte **plusieurs fois au lancement du jailbreak**, avant l'ouverture d'une application Live Share. L'étape D n'a pas été faite.
- Cela rend l'hypothèse « jailbreak ou console instable » plus sérieuse pour la 01.00, sans la prouver ni innocenter `reglage.elf`.
- **Essais arrêtés** : un risque nul pour la console ne peut pas être garanti.
