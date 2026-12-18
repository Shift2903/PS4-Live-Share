# Changements

## En préparation : 1.0.0-beta.3 et Live Share Libre 01.02 (pas encore publiées)
- **Console à distance par défaut** : l'application suppose que la PS4 est chez quelqu'un d'autre. « Préparer » trouve l'adresse Internet de la box du PC.
- **Dossier pour la console** (onglet Console) : `config.ini` et des instructions en français, anglais et espagnol, pour la personne qui a la PS4 (appli FTP sur son téléphone, port 2121). Les instructions ne contiennent aucun mot de passe.
- **Live Share Libre 01.02** : touche **Triangle**, qui montre l'adresse IP de la console, dit si `config.ini` est lisible et teste si le PC répond. Le test envoie une première demande SRT, sans mot de passe, au port du direct. Les écrans suivent la langue de la console (FR, EN, ES).
  - Sources à part (`libre/src`, `libre/images.py`) : l'icône d'origine (`icone-ps4/`) n'est plus touchée.
  - Programmes envoyés au chargeur de GoldHEN identiques à la 01.01, à l'octet près, vérifiés par `tests/libre/test_paquet.py`. Seule l'application change ; elle utilise en plus la bibliothèque réseau du système (`libSceNet`).
  - Testée sur PC seulement : le test de connexion répond « joignable » face à un vrai serveur SRT (ffmpeg) et au MediaMTX 1.22.1 du projet. **Jamais lancée sur la console.**
- Tests : 43 tests de l'application, 22 tests de la touche Triangle.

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
