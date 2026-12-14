# Créer la VM Oracle automatiquement (sans navigateur)

`creer_vm.py` essaie de créer la VM *Always Free* `ps4-live-share` en appelant l'API d'Oracle. Une tâche planifiée Windows le lance toutes les 5 minutes tant que ta session Windows est ouverte. Dès que la VM existe, le script :

- écrit son IP dans `VM-ORACLE-PRETE.txt` sur le Bureau ;
- affiche une alerte ;
- désactive la tâche.

Il n'a besoin que de Python et du module `cryptography`, déjà installés sur ce PC.

## Ce qu'il fait, et ce qu'il refuse de faire

- Il n'essaie que les deux formes gratuites :
  - `VM.Standard.A1.Flex` avec 1 OCPU et 6 Go ;
  - `VM.Standard.E2.1.Micro` si la première n'a pas de place.
- Il utilise Ubuntu 24.04 avec un disque de 50 Go. L'offre gratuite couvre 200 Go.
- La première fois, il crée le réseau gratuit, puis le réutilise aux passages suivants :
  - VCN `ps4-live-share-vcn` ;
  - passerelle Internet ;
  - sous-réseau public ;
  - ports 22, 80 et 443 en TCP, 8890 en UDP, et 8189 en UDP et en TCP.
- Il ne lance rien si `ps4-live-share` existe déjà, ni si **une autre** instance tourne dans le compte. Ce garde-fou protège la limite gratuite.
- Il ne fait aucun appel de mise à niveau du compte et ne crée aucune ressource payante.
- Il pose la clé SSH de ce PC, `~/.ssh/id_ed25519.pub`, sur la VM.

## Et ensuite, tout seul

Quand la VM est créée, le script enchaîne sans intervention :

1. il remplace l'IP publique temporaire par une **IP réservée** `ps4-live-share-ip` : elle est gratuite tant qu'elle est attachée et ne change jamais, donc le DNS reste valable. Si Oracle refuse, la VM garde son IP temporaire ;
2. il lance `deployer.ps1`, qui :
   - attend que la VM accepte SSH ;
   - copie `cloud/` ;
   - exécute `cloud/setup-vm.sh` (paquets, pare-feu, Docker, secrets, démarrage) ;
   - rapatrie `secrets.txt` dans `%USERPROFILE%\.ps4-live-share\`, lisible par toi seul.

Il ne reste alors qu'à faire pointer `stream.ondewave.fr` vers l'IP (DNS Cloudflare, nuage gris) et à lancer la vérification. Pour relancer l'installation à la main :

```powershell
.\tools\oracle\deployer.ps1 -Ip IP_VM
```

## Étape 1 — créer la clé d'API (toi seul, 3 minutes)

C'est un identifiant de ton compte : je ne le crée pas à ta place, et il ne va **jamais** dans le dépôt.

1. Ouvre la console Oracle, puis l'icône de profil en haut à droite, puis **Mon profil**, puis **Clés d'API**, puis **Ajouter une clé d'API**.
2. Choisis **Générer une paire de clés d'API**, puis **Télécharger la clé privée**. Tu obtiens un fichier `.pem`.
3. Clique sur **Ajouter**. Oracle affiche un **aperçu du fichier de configuration** : copie-le.
4. Sur le PC, crée le dossier `C:\Users\<toi>\.oci\`. Places-y :
   - la clé privée, sous le nom `oci_api_key.pem` ;
   - un fichier `config`, **sans extension**, qui contient l'aperçu copié.
5. Dans `config`, remplace la ligne `key_file=...` par :

   ```
   key_file=C:\Users\<toi>\.oci\oci_api_key.pem
   ```

Le fichier doit ressembler à ceci (les valeurs sont les tiennes) :

```
[DEFAULT]
user=ocid1.user.oc1..aaaa…
fingerprint=12:34:…
tenancy=ocid1.tenancy.oc1..aaaa…
region=eu-paris-1
key_file=C:\Users\<toi>\.oci\oci_api_key.pem
```

## Étape 2 — installer la tâche

```powershell
cd "C:\chemin\vers\PS4-Live-Share"
.\tools\oracle\installer-tache.ps1
```

Le script fait d'abord un **essai à blanc** : il lit tes instances et les images, sans rien créer. Il n'installe la tâche que si cet essai réussit.

**Ensuite, dis-moi d'arrêter les essais par le navigateur.** Sinon, les deux méthodes ensemble déclenchent « Too many requests ».

## Suivre et arrêter

```powershell
Get-Content "$env:USERPROFILE\.ps4-live-share\creer-vm.log" -Tail 20 -Wait
```

```powershell
.\tools\oracle\installer-tache.ps1 -Desinstaller
```

Ce que tu verras dans le journal :

| Message | Signification |
|---|---|
| `Pas de place pour …` | Normal : Oracle est plein, le script réessaie au prochain passage |
| `trop de requêtes` | Normal de temps en temps ; si ça arrive à chaque passage, passe à `-Minutes 10` |
| `401 … clé d'API, empreinte ou OCID incorrects` | Revois l'étape 1 |
| `Refus : une autre instance active existe` | Regarde la console : une VM existe déjà sous un autre nom |
| `VM prête : …, IP publique …` | Gagné : suis `docs/CHECKLIST-MISE-EN-LIGNE.md` à partir de l'IP réservée |

## Tests

```powershell
python tests\oracle\test_creer_vm.py
```

Ces tests lancent un faux serveur Oracle local. Il vérifie la signature de chaque requête et rejoue 7 situations :

- pas de place pour A1, puis succès sur E2 ;
- pas de place nulle part ;
- trop de requêtes ;
- instance déjà présente ;
- autre instance active ;
- essai à blanc ;
- ancienne instance supprimée portant le même nom.

Ces tests n'appellent jamais le vrai Oracle.
