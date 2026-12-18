# Feuille de route

## Version actuelle (1.0 bêta)
Vidéo seulement, 720p60, une seule console validée (PS4 Fat 14.00).

## Prochaines étapes, dans l'ordre
1. **Premier essai réel de l'application Windows** avec la console (protocole court dans [ESSAI-REEL.md](ESSAI-REEL.md)).
2. Essai depuis un vrai autre domicile (5 minutes), puis 30 minutes en jeu avec l'émetteur 0.3.
3. Retours d'autres consoles (firmwares, Slim, Pro).
4. HTTPS facultatif pour la page des spectateurs (champ `certificat` / `cle` déjà prévu dans les réglages).
5. Page de configuration de la qualité (délai, résolution) : seulement si elle ne demande pas de modifier la capture.

## Plus tard, peut-être
- **Son** : PBS n'a pas le son sur PS4. Il faudrait l'ajouter dans la capture, puis un encodeur Opus dans l'émetteur. L'architecture le permet : MediaMTX et le lecteur WebRTC acceptent une piste audio sans changement ; l'émetteur a déjà un multiplexeur MPEG-TS qui peut porter une deuxième piste.
- Diffusion vers plusieurs serveurs, ou relais public.
- Application de lecture pour téléphone.

Ce qui ne sera pas fait : un service cloud obligatoire ou payant.
