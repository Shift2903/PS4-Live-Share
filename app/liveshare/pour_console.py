"""Dossier à envoyer à la personne qui a la console, quand elle est chez quelqu'un d'autre.

Le PC ne peut pas joindre une console derrière une autre box : c'est elle qui dépose config.ini avec le FTP de GoldHEN,
depuis un téléphone (ou un PC) branché sur son Wi-Fi. Les instructions ne contiennent aucun mot de passe."""
from .reglages import DOSSIER_CONSOLE

LIEN_PKG = "https://github.com/Shift2903/PS4-Live-Share/tree/main/libre/telechargement"

TEXTES = {
    "A-LIRE.txt": f"""PS4 Live Share : à faire sur la PS4 (une seule fois)
====================================================

Ce dossier vient de la personne qui va regarder ta console sur son PC.
Il te faut : la PS4 avec son jailbreak (GoldHEN), et un téléphone ou un PC sur le même Wi-Fi que la PS4.

1. Sur la PS4, installe Live Share Libre si ce n'est pas déjà fait :
   {LIEN_PKG}
2. Fais le jailbreak, puis dans le menu de GoldHEN active le « serveur FTP ».
   Note l'adresse IP de la PS4 : Paramètres > Réseau > Afficher l'état de la connexion.
3. Sur ton téléphone, installe une appli FTP gratuite (cherche « FTP client » dans le store).
   Connecte-toi : adresse = l'IP de la PS4, port 2121, utilisateur et mot de passe vides (ou « anonymous »).
4. Ouvre le dossier {DOSSIER_CONSOLE} (crée-le s'il n'existe pas) et dépose-y le fichier config.ini de ce dossier.
5. Tu peux couper le FTP. Quand la personne te dit que son direct est démarré, ouvre Live Share Libre sur la PS4.

Avec Live Share Libre 01.02 ou plus récent : appuie sur Triangle pour voir l'adresse IP de la console
et tester la connexion au PC.

Attention : config.ini contient les mots de passe du direct. Ne le publie pas, ne le partage avec personne d'autre.
Après chaque redémarrage complet de la PS4, il faut refaire le jailbreak avant d'ouvrir Live Share Libre.
""",
    "READ-ME.txt": f"""PS4 Live Share: to do on the PS4 (once only)
============================================

This folder comes from the person who will watch your console on their PC.
You need: the jailbroken PS4 (GoldHEN), and a phone or PC on the same Wi-Fi as the PS4.

1. On the PS4, install Live Share Libre if it isn't already installed:
   {LIEN_PKG}
2. Run the jailbreak, then turn on the "FTP server" in the GoldHEN menu.
   Write down the PS4's IP address: Settings > Network > View Connection Status.
3. On your phone, install a free FTP app (search for "FTP client" in the store).
   Connect: address = the PS4's IP, port 2121, empty user and password (or "anonymous").
4. Open the {DOSSIER_CONSOLE} folder (create it if it doesn't exist) and put the config.ini file from this folder in it.
5. You can turn FTP off. When the other person says their stream is started, open Live Share Libre on the PS4.

With Live Share Libre 01.02 or newer: press Triangle to see the console's IP address
and test the connection to the PC.

Warning: config.ini contains the stream passwords. Don't publish it, don't share it with anyone else.
After each full restart of the PS4, run the jailbreak again before opening Live Share Libre.
""",
    "LEEME.txt": f"""PS4 Live Share: qué hacer en la PS4 (una sola vez)
==================================================

Esta carpeta viene de la persona que va a mirar tu consola en su PC.
Necesitas: la PS4 con jailbreak (GoldHEN), y un teléfono o un PC en el mismo Wi-Fi que la PS4.

1. En la PS4, instala Live Share Libre si aún no lo está:
   {LIEN_PKG}
2. Haz el jailbreak y luego, en el menú de GoldHEN, activa el «servidor FTP».
   Apunta la dirección IP de la PS4: Ajustes > Red > Ver estado de la conexión.
3. En tu teléfono, instala una aplicación FTP gratuita (busca «FTP client» en la tienda).
   Conéctate: dirección = la IP de la PS4, puerto 2121, usuario y contraseña vacíos (o «anonymous»).
4. Abre la carpeta {DOSSIER_CONSOLE} (créala si no existe) y pon en ella el archivo config.ini de esta carpeta.
5. Ya puedes desactivar el FTP. Cuando la otra persona te diga que su directo ha empezado, abre Live Share Libre en la PS4.

Con Live Share Libre 01.02 o más reciente: pulsa Triángulo para ver la dirección IP de la consola
y probar la conexión con el PC.

Atención: config.ini contiene las contraseñas del directo. No lo publiques ni lo compartas con nadie más.
Tras cada reinicio completo de la PS4, vuelve a hacer el jailbreak antes de abrir Live Share Libre.
""",
}


def ecrire(dossier, config):
    """Écrit config.ini et les instructions dans `dossier` (créé au besoin)."""
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "config.ini").write_text(config, encoding="utf-8", newline="\n")
    for nom, texte in TEXTES.items():
        (dossier / nom).write_text(texte, encoding="utf-8", newline="\r\n")
    return dossier
