# Sécurité

## Signaler une faille
Ne publie pas de détails dans une issue publique. Utilise *Security > Report a vulnerability* sur la page GitHub du projet.

## Ce que le projet protège
- La vidéo entre la console et le PC : SRT chiffré AES-128, mot de passe de publication.
- La lecture : code spectateur (128 bits), 10 essais faux par minute et par adresse, nombre de spectateurs limité.
- L'interface de l'application : 127.0.0.1 seulement, jeton tiré au hasard à chaque lancement.
- Les secrets ne sont jamais écrits dans les journaux ni renvoyés par l'interface.

## Limites connues
- La page des spectateurs à distance est en **HTTP** : le code d'accès passe en clair sur Internet (la vidéo WebRTC, elle, est chiffrée). Mets un serveur HTTPS devant si c'est un problème.
- La console doit être jailbreakée : ses services (FTP, BinLoader) n'ont pas de mot de passe. Garde-la sur un réseau de confiance et coupe le FTP de GoldHEN après usage.
- L'application n'est pas signée : vérifie l'empreinte SHA-256 du ZIP publiée avec chaque version.
