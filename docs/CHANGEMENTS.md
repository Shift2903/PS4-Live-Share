# Changements

## 1.0.0-beta.2 (18/12/2026)
- **Application en anglais et en espagnol** : elle suit la langue de Windows ; menu en haut à droite pour changer (choix gardé). Messages du moteur, page des spectateurs et onglet Avancement traduits.
- Guide utilisateur en anglais ([docs/en](en/USER-GUIDE.md)) et en espagnol ([docs/es](es/GUIA-USUARIO.md)) ; README.txt et LEEME.txt dans le ZIP.
- Onglet Avancement à jour (88 %, essais réels du 18/12/2026).
- Tests : 38 tests automatiques, dont un qui refuse toute phrase affichée sans traduction.
- Aucun changement des programmes de la console.

## 1.0.0-beta.1 (publiée le 18/12/2026)
- **Nouvelle application Windows** (`app/`) : fenêtre unique, préparer, vérifier les prérequis, détecter et tester la PS4, envoyer les réglages par FTP, démarrer/arrêter le direct, lecteur intégré, spectateurs à distance avec code, diagnostic réseau (rapide et approfondi), journaux, barre d'avancement réelle.
- Exécutable Windows construit avec PyInstaller (MediaMTX 1.22.1 inclus, vérifié par empreinte).
- Tests : 34 tests automatiques, campagne de 5 h avec réseau simulé à deux domiciles, puis deux essais réels avec la PS4 (18/12/2026).
- Documentation : guide utilisateur, documentation développeur, schémas, analyse des risques pour la console, contribution, sécurité.
- Aucun changement des programmes de la console : Live Share Libre 01.01 reste telle quelle (capture, émetteur et arrêt identiques à la version 01.02 validée).
