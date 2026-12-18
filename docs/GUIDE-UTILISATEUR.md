# Guide d'utilisation : PS4 Live Share pour Windows

**Français** · [English](en/USER-GUIDE.md) · [Español](es/GUIA-USUARIO.md)

Ce guide est fait pour quelqu'un qui n'a jamais fait ça. Compte 20 minutes la première fois.

## 1. C'est quoi ?
PS4 Live Share affiche **sur ton PC l'écran d'une PS4**, en direct : 720p, 60 images par seconde, avec 1 à 3 secondes de décalage. La PS4 peut être chez toi ou chez quelqu'un d'autre. Un ami peut aussi regarder depuis chez lui.

**Ce que ça ne fait pas**
- **Pas de son** dans cette version.
- Pas de contrôle de la console à distance (ce n'est pas Remote Play).
- Pas de diffusion sur Twitch ou YouTube.
- Ça ne marche **qu'avec une PS4 jailbreakée** (GoldHEN). Sans jailbreak, impossible.

> **Attention.** Un jailbreak peut faire planter une console et lui faire perdre des données. Lis [RISQUES-CONSOLE.md](RISQUES-CONSOLE.md). N'essaie jamais sur une console qui n'est pas à toi sans l'accord de son propriétaire.

## 2. Ce qu'il te faut
| | Minimum | Testé |
|---|---|---|
| PC | Windows 10 ou 11, 64 bits | Windows 10 (21H2) |
| PS4 | jailbreakée, GoldHEN avec BinLoader et FTP | **une seule** : PS4 Fat, firmware 14.00, GoldHEN 2.4b18.14 |
| Réseau | PS4 et PC sur une box (Wi-Fi ou câble) | Wi-Fi 2,4 GHz pour la PS4 |
| Débit montant (si la console est ailleurs) | 6 Mb/s chez la console | – |

Les autres firmwares et modèles (Slim, Pro) ne sont **pas vérifiés**.

## 3. Installer l'application sur le PC
1. Télécharge `PS4LiveShare-<version>-windows.zip` sur la [page des versions](https://github.com/Shift2903/PS4-Live-Share/releases).
2. Conseillé : clic droit sur le ZIP > **Propriétés** > coche **Débloquer** > OK. Windows posera moins de questions ensuite.
3. Clic droit sur le ZIP > **Extraire tout**. Choisis un dossier, par exemple `Documents`.
4. Ouvre le dossier et double-clique sur **PS4LiveShare.exe**.
5. Si Windows affiche **« Windows a protégé votre ordinateur »** ou **« Éditeur inconnu »** : clique sur *Informations complémentaires*, puis *Exécuter quand même* (ou *Exécuter*). C'est normal : l'application n'est pas signée par un certificat payant. Pour être sûr d'avoir le bon fichier, compare son empreinte : `Get-FileHash PS4LiveShare-<version>-windows.zip` dans PowerShell doit donner la même valeur que celle de la page des versions.
6. L'application suit la langue de Windows. Pour la changer : menu en haut à droite (Français, English, Español).

Rien n'est installé dans Windows : l'application reste dans son dossier. Tes réglages vont dans `%LOCALAPPDATA%\PS4LiveShare`.

## 4. Préparer (une seule fois)
1. Onglet **Direct** > **Installer / Préparer**. L'application crée des mots de passe tirés au hasard et les réglages de la console.
2. **Vérifier les prérequis.** Chaque ligne est verte, orange ou rouge. Pour chaque ligne qui n'est pas verte, la solution est écrite dessous.

## 5. Installer Live Share Libre sur la PS4 (une seule fois)
1. Sur la PS4 : jailbreak, puis GoldHEN. Attends **2 minutes**.
2. Installe le paquet `LiveShareLibre-01.01.pkg` avec le *Package Installer* de GoldHEN (voir [libre/README.md](../libre/README.md)).

## 6. Trouver la PS4
Onglet **Console** :
1. **Détecter la PS4.** La console doit être allumée et sur la même box que le PC.
2. Si rien n'est trouvé, tape son adresse à la main. Sur la PS4 : *Paramètres > Réseau > Afficher l'état de la connexion > Adresse IP* (par exemple `192.168.1.20`).
3. **Tester la connexion.** Tu vois si le FTP de GoldHEN et la capture répondent.

La recherche ne trouve que les consoles **de ta maison**. Une console chez quelqu'un d'autre ne peut pas être trouvée depuis ton PC : c'est normal.

## 7. Envoyer les réglages à la console
1. Dans GoldHEN, active le **serveur FTP**.
2. Onglet **Console** > **Envoyer les réglages à la console**.

Il faut le refaire seulement si tu changes de délai, de ports, ou si l'adresse du PC change.

## 8. Regarder le direct
1. PC : onglet **Direct** > **Démarrer le direct**. L'état passe à « En attente de la console ».
2. PS4 : ouvre **Live Share Libre**, attends « Live Share est lancé », appuie sur PS et lance ton jeu.
3. L'image arrive dans l'application en quelques secondes. Débit, pertes et spectateurs sont affichés à droite.

**La première fois**, Windows peut demander l'autorisation du pare-feu pour *mediamtx* : coche **Réseaux privés** et accepte. Sans ça, l'image ne peut pas arriver.

## 9. Si la console est chez quelqu'un d'autre
> ⚠️ **Pas encore essayé en conditions réelles** : ce mode a seulement été simulé sur un PC. Le premier essai entre deux domiciles reste à faire.

C'est le réglage par défaut depuis la 1.0.0-beta.3 : l'application suppose que la console est ailleurs.

1. Dans **ta** box, redirige le port **UDP 8890** vers ton PC. Chaque box est différente : cherche « redirection de port » dans son interface.
2. Onglet **Console** : **Créer le dossier pour la console**. L'application trouve l'adresse Internet de ta box toute seule (tu peux la changer, ou mettre un nom DNS, dans l'onglet **Réglages**).
3. Envoie ce dossier **en privé** à la personne qui a la PS4 : il contient les mots de passe du direct.
4. Elle suit `A-LIRE.txt` (ou `READ-ME.txt`, `LEEME.txt`) : avec une appli FTP sur son téléphone, elle dépose `config.ini` dans `/data/ps4-live-share` sur la console. Une seule fois.
5. Lance **Vérifier les prérequis** : il dit si l'adresse visée par la console est bien la tienne.
6. Avec Live Share Libre 01.02, elle appuie sur **Triangle** : la console montre son adresse IP et teste si ton PC répond (direct démarré, port redirigé). *La 01.02 n'a pas encore été essayée sur une vraie console.*

Rien n'est à régler dans la box de l'autre maison.

## 10. Faire regarder un ami
> ⚠️ **Pas encore essayé en conditions réelles** : ce mode a seulement été simulé sur un PC. Le premier essai entre deux domiciles reste à faire.

1. Onglet **Réglages** : coche *Des spectateurs regardent depuis une autre box ou en 4G/5G*.
2. Dans ta box, redirige **TCP 8088** et **UDP + TCP 8189** vers ton PC.
3. Onglet **Direct** > **Lien pour un spectateur**. Envoie ce lien à ton ami seulement : il contient le code d'accès.
4. Il l'ouvre dans Chrome, Edge, Firefox ou Safari.

Chaque spectateur à distance utilise environ **5 Mb/s de ton débit montant**. Le diagnostic réseau te dit combien tu peux en accueillir. Maximum par défaut : 4.

## 11. Arrêter proprement
| Ce que tu veux | Comment |
|---|---|
| Arrêter de regarder | **Arrêter le direct**, ou ferme la fenêtre |
| Arrêter l'envoi depuis la console | PS4 : rouvre Live Share Libre, appuie sur **Rond** |
| Tout arrêter sur la console | PS4 : **mode repos** (le jailbreak reste actif) |

Fermer la fenêtre arrête aussi le serveur vidéo : rien ne reste ouvert sur le PC.

## 12. Problèmes courants
| Problème | Solution |
|---|---|
| Reste sur « En attente de la console » | Jailbreak actif ? Live Share Libre ouvert sur la PS4 ? Lance « Vérifier » puis l'onglet Console > Tester |
| « L'adresse du PC a changé » | **Préparer**, puis **Envoyer les réglages**. Pour éviter ça : bail fixe dans la box |
| « Port déjà utilisé » | Une autre copie de l'application (ou l'ancien `Regarder-le-direct.cmd`) est ouverte. Ferme-la |
| L'image se fige souvent | Diagnostic réseau ; délai 3 s ; rapproche la PS4 de la box (la PS4 Fat n'a que le 2,4 GHz) |
| Image figée plus de 10 s puis rien | Sur la PS4 : mode repos, puis rouvre Live Share Libre |
| Un ami ne voit rien | Redirections manquantes, ou son réseau bloque la vidéo : qu'il essaie en 4G/5G |
| Rien ne s'affiche dans la fenêtre | Lance `PS4LiveShare.exe --navigateur` : l'interface s'ouvre dans ton navigateur |
| La console s'éteint | **Arrête.** Lis [RISQUES-CONSOLE.md](RISQUES-CONSOLE.md) |

## 13. Après une erreur
1. Clique **Arrêter le direct**, puis **Démarrer le direct**.
2. Toujours rien : ferme l'application et rouvre-la.
3. Côté PS4 : mode repos, réveil, rouvrir Live Share Libre. **Ne relance pas la capture plusieurs fois de suite.**
4. Pour demander de l'aide : bouton **Journaux**, et joins `application-<date>.log` à ton message. Les mots de passe n'y sont jamais écrits ; vérifie quand même qu'il n'y a rien de personnel.

## 14. Désinstaller
1. Ferme l'application.
2. Supprime son dossier (celui avec `PS4LiveShare.exe`).
3. Supprime `%LOCALAPPDATA%\PS4LiveShare` (tape-le dans la barre d'adresse de l'Explorateur).
4. Si tu as fait des redirections de ports dans ta box, supprime-les.
5. Sur la PS4 : supprime l'application Live Share Libre, et le dossier `/data/ps4-live-share` par FTP si tu veux.
