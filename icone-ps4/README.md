# Icône « Live Share » pour la PS4
État au 16/12/2026, 23 h 25 : 01.00 installée et affichée sur la PS4 14.00, mais l'envoi à GoldHEN était coupé. 01.01 corrige l'envoi, déposée dans `/data/pkg`, **pas encore essayée sur la console**.

À l'ouverture : vérifie PBS, le lance s'il manque, lui demande une reprise si l'image est figée, puis lance l'émetteur. Rond arrête l'envoi sans fermer PBS ; Croix relance.
Les programmes passent par le BinLoader de GoldHEN (`127.0.0.1:9090`), jamais sondé à vide. Le PKG ne contient ni adresse ni secret : `config.ini` reste dans `/data/ps4-live-share`.

- Logique : `src/lancement.c`, tests `python3 tests/icone/test_lancement.py` (WSL, 16 cas).
- Construire : `python icone-ps4/images.py <sortie>/img/assets <sortie>/img/icon0.png <sortie>/img/apercus <version>`, puis `construire.sh <version> <sortie>` sous WSL.
- Mise à jour : même identifiant (`LIVS00001`), version plus haute, installée par-dessus.

## À prouver sur la console
1. L'installation et l'affichage sur 14.00.
2. Une appli peut-elle joindre le BinLoader ?
3. Que fait PBS quand un jeu se ferme ? Le 16/12, son journal montre qu'il n'a pas été tué : la lecture vidéo a rendu `80a70009` (« AvcapCapacity ») après 90 629 images, au moment où le jeu a été quitté, et PBS traite toute erreur de lecture de ce genre comme définitive. Il s'est refermé proprement (`Stop`, `Close`, `Term` à 0). Reste à voir si un nouveau lancement passe sans redémarrage ; il a échoué le 15/12 après un arrêt propre.
4. Le comportement après le mode repos.

PBS-Payload et OpenOrbis sont sous GPL-3.0 : fournir les sources si le PKG est un jour distribué.

## Journal des versions
- **01.00** : `MSG_NOSIGNAL` vaut `0x4000` dans OpenOrbis (valeur de Linux), soit « sans attendre » sur la PS4 : programme de capture reçu tronqué (« server busy »). Panne reproduite dans `test_lancement.py`. Écran noir vu ensuite à la réouverture, cause non prouvée.
- **01.01** : bonne valeur `0x20000`, envois partiels poursuivis, 3 s de repos entre deux envois, image affichée avant tout chargement, message système si l'affichage échoue, version écrite à l'écran.
- **01.02** (dossier `sortie-reprise`) : 01.01 avec la copie de PBS qui reprend après un jeu quitté, voir `pbs-reprise/PBS-REPRISE.md`. Déposée dans `/data/pkg` le 17/12/2026 avec l'accord de l'utilisateur, installée et essayée le soir même (jeu quitté, mode repos, voir `docs/SUITE.md`). Retour : supprimer l'application, puis réinstaller la 01.01.
