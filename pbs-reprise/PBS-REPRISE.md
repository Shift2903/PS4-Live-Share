# Copie modifiée de PBS : reprise après un jeu quitté
État au 17/12/2026 : tourne sur la PS4 14.00 (icône 01.02) ; la reprise elle-même n'a pas encore été déclenchée sur la console. L'original n'est pas modifié.

**Pourquoi.** Le 16/12, à la fermeture du jeu, `ReadVideo` a rendu `80a70009` et PBS s'est arrêté proprement. Or un deuxième lancement de PBS sans redémarrer la console a déjà échoué.

**Ce qui change** (`reprise.patch`, un seul fichier, `payload/src/platform/ps4/main.c`) : sur cette erreur seulement, PBS ferme la capture, attend 2 s et la rouvre, avec sa propre procédure de reprise. Trois essais au plus ; le compteur repart à zéro après 30 s de capture normale. Toute autre erreur arrête PBS comme avant. Le journal du lancement précédent est gardé dans `capture-precedent.txt` (l'original l'efface à chaque démarrage).

**Construire** (WSL, sources de PBS + patch) : `PS4_PAYLOAD_SDK=… LLVM_CONFIG=/usr/bin/llvm-config-18 bash payload/build.sh ps4 stream`. Sans `LLVM_CONFIG`, un compilateur plus récent est pris. Avec clang 18, l'original recompilé a les mêmes sections de code et de données que l'ELF validé sur la console.
PKG : `AVEC_REPRISE=1 icone-ps4/construire.sh 01.02 emitter/build/icone/sortie-reprise`.

**Tests.** `test_reprise.py` : l'original échoue aux 3 cas de reprise, la copie réussit les 5 cas. `test_chaine.py` : deux pannes, avec l'émetteur 0.3 et MediaMTX 1.22.1 ; environ 2 s d'arrêt à chaque fois, direct jamais coupé.

**Pas prouvé.** Que la vraie console accepte de rouvrir la capture après un jeu quitté, ni que 2 s suffisent.

**Retour arrière.** Installer un PKG plus récent construit sans `AVEC_REPRISE`. Licence : GPL-3.0-or-later, comme PBS ; le patch doit accompagner tout partage de l'ELF.
