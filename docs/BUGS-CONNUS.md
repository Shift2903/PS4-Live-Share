# Bugs connus et limites (1.0.0-beta.1)

## Limites voulues ou impossibles à lever pour l'instant
| Sujet | Détail |
|---|---|
| Pas de son | la capture PBS ne fournit pas le son sur PS4 |
| Jamais essayée avec une vraie PS4 | l'application Windows n'a été testée qu'avec une fausse console. Sur la console, Live Share Libre 01.01 utilise des programmes identiques, à l'octet près, à ceux de la version 01.02 validée |
| Page des spectateurs en HTTP | le code d'accès passe en clair sur Internet ; la vidéo est chiffrée. Mettre un serveur HTTPS devant si besoin |
| Le diagnostic réseau mesure le PC | il ne peut pas mesurer le Wi-Fi de la console ; l'application le dit à chaque fois |
| Exécutable non signé | Windows SmartScreen peut afficher « Windows a protégé votre ordinateur » : « Informations complémentaires » > « Exécuter quand même », après avoir vérifié l'empreinte SHA-256 |
| Antivirus | les programmes faits avec PyInstaller sont parfois signalés à tort. Le code source est public pour vérifier |
| Ouverture de ports | pour une console ou des spectateurs ailleurs, il faut ouvrir des ports dans la box : l'application ne le fait jamais à ta place |

## Points à surveiller
- Les compteurs « paquets perdus » de SRT comptent aussi les paquets renvoyés et bien reçus ensuite : un grand nombre n'est pas forcément un problème si l'image est fluide.
- Dans les tests, la fluidité est mesurée en images affichées par le navigateur : une image abîmée mais affichée compte comme bonne.
- Lancer deux fois les tests en même temps sur le même PC crée de faux échecs (ports et processus partagés).

## Corrigés pendant la préparation de la 1.0 bêta
| Bug | Trouvé par |
|---|---|
| Lecteur intégré bloqué par la politique de sécurité de la page (`frame-ancestors`) | essai de l'interface |
| WebView2 non détecté quand il est installé pour l'utilisateur seul | essai de l'exécutable |
| Test de débit refusé (403) par le serveur de mesure | essai réel du diagnostic |
| Connexion coupée par Windows quand l'API refusait une requête sans lire son contenu | tests automatiques |
| Délai de 2,5 s arrondi à 2 s au lieu de 3 s à l'import d'un ancien `config.ini` | tests automatiques |
| MediaMTX restait lancé si le démarrage échouait à mi-chemin | relecture du code, test écrit avant la correction |
| Mémoire des codes faux sans limite (beaucoup d'adresses différentes) | relecture du code |
| Journal de MediaMTX pas toujours fermé à l'arrêt | relecture du code |
| Nom du ZIP tronqué à la construction | construction |

Bugs des outils de test (pas de l'application) : lien du lecteur mal transmis au navigateur sans fenêtre ; relais réseau simulé arrêté par une erreur UDP propre à Windows (« 10054 ») — ces deux défauts faisaient croire à 7 échecs de l'application.
