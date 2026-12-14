# PS4 Live Share — relais et lecteur web

Diffusion vidéo privée à faible latence sur `https://live.ondewave.fr`, à **0 €/mois** :

```
 Source vidéo (H.264)                 VM Oracle Cloud Always Free               Hébergement OVH
 ────────────────────                 ───────────────────────────               ───────────────
                       SRT chiffré     ┌──────────────────────────┐   HTTPS     live.ondewave.fr
  émetteur SRT  ─────────────────────▶ │ MediaMTX  :8890/udp      │ ◀────────── index.html
  (sortant,           + identifiants   │   └─ WebRTC :8189 udp/tcp│   (WHEP)    player.js
   aucun port ouvert                   │ Caddy     :443  (TLS)    │ ──────────▶ navigateurs des amis
   chez toi)                           └──────────────────────────┘   vidéo
                                          stream.ondewave.fr
```

- **Ingestion** : SRT sur `udp/8890`, avec un identifiant et un mot de passe (`streamid`) et un chiffrement AES (`passphrase`). La source se connecte vers le serveur : tu n'as aucun port à ouvrir sur ta box.
- **Diffusion** : WebRTC (WHEP), avec environ 0,3 à 1 s de latence. Seul le site `https://live.ondewave.fr` peut l'appeler (CORS). Chaque lecture exige le code spectateur.
- **Site** : des fichiers statiques sur ton hébergement OVH, dans un dossier séparé. Le site `ondewave.fr` n'est pas touché.

```
PS4-Live-Share/
├── cloud/
│   ├── docker-compose.yml      MediaMTX + Caddy
│   ├── mediamtx.template.yml   config MediaMTX (modèle sans secrets)
│   ├── Caddyfile               HTTPS automatique pour stream.ondewave.fr
│   ├── init-secrets.sh         génère mediamtx.yml + secrets.txt
│   └── open-firewall.sh        ouvre les ports dans iptables (image Oracle)
├── website/                    à envoyer sur l'hébergement OVH
│   ├── index.html
│   ├── style.css
│   ├── player.js               lecteur WHEP, état du direct, reconnexion
│   ├── .htaccess               HTTPS forcé, CSP, noindex
│   └── robots.txt
├── tests/local/
│   └── prepare-local-test.ps1  banc de test sur ton PC Windows (sans VM)
├── tests/remote/
│   └── verifier-deploiement.ps1  vérification du déploiement réel, depuis ton PC
└── README.md
```

> **Avant de louer quoi que ce soit**, tu peux tester toute la chaîne sur ton PC : voir l'[étape 0](#0-test-local-sur-ton-pc-facultatif-mais-conseillé).

## État d'avancement

| Partie | État |
|--------|------|
| Serveur relais (`cloud/` : MediaMTX 1.9.3 + Caddy) | **Prêt**, testé sur un banc local Windows (voir [section 11](#11-ce-qui-a-été-réellement-testé)). Pas encore déployé sur Oracle Cloud |
| Site spectateur (`website/` : lecteur WHEP) | **Prêt**, testé en local. Pas encore mis en ligne sur OVH |
| DNS (`stream` et `live`, chez Cloudflare) | **À faire** (section 2) |
| Vérification du déploiement (`tests/remote/`) | **Prêt**, testé contre le banc local ; à lancer après le déploiement (section 5.1) |
| Émetteur vidéo sur la PS4 | **Pas commencé**. Le serveur attend du H.264 dans du MPEG-TS sur SRT chiffré (section 6) ; aucun code console dans ce dépôt |

Aucun secret n'est versionné : `cloud/init-secrets.sh` génère les mots de passe sur la VM, dans des fichiers ignorés par Git (`cloud/mediamtx.yml`, `cloud/secrets.txt`).

---

## 0. Test local sur ton PC (facultatif mais conseillé)

Ce test utilise **exactement** la configuration du serveur (`cloud/mediamtx.template.yml`), adaptée pour n'écouter que sur ton PC. Il demande ffmpeg, Python et le binaire Windows de MediaMTX 1.9.3.

1. Télécharge `mediamtx_v1.9.3_windows_amd64.zip` depuis <https://github.com/bluenviron/mediamtx/releases/tag/v1.9.3> et décompresse-le, par exemple dans `C:\outils\mediamtx\`.
2. Dans PowerShell, à la racine du projet :

   ```powershell
   powershell -ExecutionPolicy Bypass -File tests\local\prepare-local-test.ps1
   ```

   Le script crée `tests\local\out\` (ignoré par Git), avec une config de test, une copie du site et le fichier `commands.txt`. Ce fichier contient des secrets **de test**, différents de ceux de la VM.
3. Ouvre `tests\local\out\commands.txt` et lance les trois commandes dans **trois fenêtres PowerShell** : MediaMTX, le petit serveur web, puis ffmpeg. Remplace `<chemin>` par le dossier de l'étape 1.
4. Ouvre dans Chrome ou Edge le lien `http://localhost:8080/#token=…` donné en bas de `commands.txt`.

Ce que tu dois voir :
- la mire de couleurs et la pastille rouge **EN DIRECT** ;
- dans **Infos** : 1280×720, 60 images/s, environ 4,5 Mb/s ;
- si tu arrêtes ffmpeg (Ctrl+C) : la page passe en **HORS LIGNE** en 5 à 7 s ;
- si tu relances ffmpeg : la page repasse **EN DIRECT** en 3 à 5 s, sans rien toucher.

Pour arrêter le test, fais Ctrl+C dans les trois fenêtres.

> Toute source capable d'envoyer du **H.264 en MPEG-TS sur SRT** fonctionne : ffmpeg, OBS, un encodeur matériel… Les réglages attendus côté source sont décrits à l'[étape 6](#6-réglages-attendus-côté-source).

---

## 1. Créer la VM gratuite (Oracle Cloud Always Free)

1. Crée un compte sur <https://cloud.oracle.com>. Une carte bancaire est demandée pour la vérification, mais rien n'est facturé tant que tu restes dans l'offre *Always Free*.
2. **Compute → Instances → Create instance** :
   - Image : **Canonical Ubuntu 24.04** (ou 22.04)
   - Shape : **Ampere → VM.Standard.A1.Flex**, avec 1 OCPU et 6 Go de RAM (cela suffit largement ; l'offre gratuite va jusqu'à 4 OCPU et 24 Go).
   - Réseau : garde le VCN créé par défaut et coche **Assign a public IPv4 address**.
   - Clé SSH : ajoute ta clé publique (`~/.ssh/id_ed25519.pub`).
3. Note l'**IP publique** de l'instance (on l'appelle `IP_VM` ci-dessous).
4. Pour que l'IP ne change jamais : **Instance → Attached VNICs → IPv4 Addresses → Edit → Reserved public IP**. Une IP réservée reste gratuite tant qu'elle est attachée à une instance.

> Si Oracle affiche « Out of capacity » pour l'A1, réessaie plus tard ou choisis un autre *Availability Domain*. C'est fréquent et sans gravité.

### 1.1 Ouvrir les ports dans la console Oracle (Security List)

**Networking → Virtual Cloud Networks → ton VCN → Subnet public → Default Security List → Add Ingress Rules**, avec la source `0.0.0.0/0` pour chaque ligne :

| Protocole | Port | Rôle |
|-----------|------|------|
| TCP | 80   | Let's Encrypt et redirection vers HTTPS |
| TCP | 443  | API WHEP (HTTPS) |
| UDP | 8890 | Ingestion SRT |
| UDP | 8189 | Média WebRTC |
| TCP | 8189 | Média WebRTC (repli TCP) |

Le port 22 (SSH) est déjà ouvert par défaut.

---

## 2. DNS chez Cloudflare (et site chez OVH)

Les serveurs DNS de `ondewave.fr` sont chez **Cloudflare** (`jasper` et `kayleigh.ns.cloudflare.com`), pas chez OVH : c'est donc dans Cloudflare qu'on ajoute les deux sous-domaines. Le site `ondewave.fr`, `www` et la messagerie OVH (enregistrements MX et SPF) ne sont **pas** touchés : on ajoute seulement des lignes.

### 2.1 `stream.ondewave.fr` → la VM

**Tableau de bord Cloudflare → ondewave.fr → DNS → Records → Add record** :

- Type : **A**
- Name : `stream`
- IPv4 address : `IP_VM`
- Proxy status : **DNS only** (nuage **gris**). C'est obligatoire : le proxy Cloudflare (nuage orange) ne transporte que le HTTP, il bloquerait le SRT (UDP 8890), le WebRTC (8189) et le certificat de Caddy.
- TTL : Auto.

> N'ajoute **pas** d'enregistrement AAAA pour `stream`, sauf si tu configures aussi l'IPv6 sur la VM. Sinon, certains navigateurs essaieront une adresse qui ne répond pas.

### 2.2 `live.ondewave.fr` → l'hébergement mutualisé OVH

1. **Espace client OVH → Web Cloud → Hébergements → ton hébergement → onglet Multisite → Ajouter un domaine ou sous-domaine** :
   - choisis `ondewave.fr` et saisis le sous-domaine `live` ;
   - dossier racine : **`live`** (un dossier à part, distinct de celui de ton site actuel) ;
   - coche **SSL**, mais **pas** la configuration automatique de la zone DNS : elle n'est pas chez OVH.
2. OVH affiche alors les enregistrements à créer ailleurs : en général une adresse IPv4 (celle de l'hébergement, visible aussi dans **Informations générales**) et un enregistrement **TXT `ovhcontrol`** qui prouve que le domaine t'appartient. Crée-les dans Cloudflare, exactement comme OVH les indique :
   - **A** `live` → IPv4 de l'hébergement, Proxy status **DNS only** (nuage gris) ;
   - **TXT** `ovhcontrol.live` (ou le nom exact donné par OVH) → la valeur donnée par OVH.
3. Attends que la ligne passe à l'état *Activé* dans l'onglet Multisite. Dans **Informations générales → Certificat SSL**, régénère le certificat si `live` n'y apparaît pas. Let's Encrypt chez OVH n'y arrive que si `live` pointe directement sur l'hébergement : c'est pour ça qu'on laisse le nuage gris.

> **Pourquoi pas le nuage orange pour `live` ?** Le `.htaccess` redirige vers HTTPS quand la requête arrive en HTTP. Si Cloudflare est en mode SSL « Flexible », il parle en HTTP à OVH, et la redirection tourne en boucle. En DNS only, ce piège n'existe pas.

Vérifie depuis ton PC (la propagation est en général rapide chez Cloudflare) :

```powershell
Resolve-DnsName stream.ondewave.fr -Server 1.1.1.1     # doit afficher IP_VM
Resolve-DnsName live.ondewave.fr -Server 1.1.1.1       # doit afficher l'IP de l'hébergement OVH, pas une IP Cloudflare
```

---

## 3. Préparer la VM

Windows 10 contient déjà `ssh` et `scp` : tout se fait depuis **PowerShell**, sans WSL.

### 3.0 Clé SSH (une seule fois, sur ton PC)

Si tu n'as pas encore de clé, crée-la **avant** de créer la VM (étape 1) :

```powershell
ssh-keygen -t ed25519
```

Appuie sur Entrée à chaque question. La clé publique à coller dans Oracle se trouve dans `C:\Users\<toi>\.ssh\id_ed25519.pub`. Ne donne jamais le fichier **sans** `.pub` : c'est ta clé privée.

### 3.1 Copier le projet sur la VM

Dans PowerShell, à la racine de `PS4-Live-Share` :

```powershell
scp -r cloud ubuntu@IP_VM:ps4-live-share
```

À la première connexion, tape `yes` pour accepter l'empreinte du serveur.

> Les fichiers de `cloud/` doivent garder des fins de ligne Unix (LF), sinon les scripts échouent sur la VM avec `bash\r: No such file or directory`. Ils sont livrés ainsi. Si tu les as modifiés avec un éditeur Windows, corrige-les sur la VM avec `sed -i 's/\r$//' ~/ps4-live-share/*.sh ~/ps4-live-share/*.yml ~/ps4-live-share/Caddyfile`.

### 3.2 Se connecter et ouvrir le pare-feu de la VM

```powershell
ssh ubuntu@IP_VM
```

Tu es maintenant **sur la VM**. Toutes les commandes suivantes s'y tapent.

L'image Ubuntu d'Oracle **bloque tout par défaut** avec iptables (chaîne INPUT), en plus de la Security List. Le script ouvre les ports du projet dans iptables ; on le lance **avant** d'installer Docker, pour que les règles enregistrées ne contiennent pas celles de Docker. Il peut être relancé sans risque : il ne crée pas de doublons et n'enregistre rien si Docker tourne déjà.

> Avec Docker, les ports publiés passent par la chaîne FORWARD, que Docker gère lui-même : la **Security List** reste donc l'étape indispensable. Les règles INPUT servent au trafic destiné à la VM elle-même (et au serveur s'il tourne un jour sans Docker). Ce fonctionnement n'a pas encore été vérifié sur une vraie VM Oracle : `verifier-deploiement.ps1` le confirmera.

```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install ca-certificates curl openssl iptables-persistent
cd ~/ps4-live-share
chmod +x *.sh
sudo ./open-firewall.sh
```

> Pendant l'installation, `iptables-persistent` demande s'il faut enregistrer les règles actuelles : réponds **Oui**.
> N'utilise pas `ufw` sur ces images : il entre en conflit avec les règles iptables d'Oracle.

### 3.3 Installer Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit
```

Reconnecte-toi (`ssh ubuntu@IP_VM`) pour que le droit d'utiliser Docker soit pris en compte, puis vérifie :

```bash
docker run --rm hello-world
```

---

## 4. Déployer MediaMTX et le HTTPS

### 4.1 Générer les secrets

```bash
cd ~/ps4-live-share
./init-secrets.sh IP_VM
```

Le script crée :

- `mediamtx.yml` : la configuration réelle, avec les secrets (droits 600, à ne jamais versionner) ;
- `secrets.txt` : l'URL de publication SRT, les mots de passe et le **lien spectateur** à partager.

```bash
cat secrets.txt
```

### 4.2 (Facultatif) E-mail Let's Encrypt

Dans `Caddyfile`, décommente la ligne `email` et mets-y ton adresse pour recevoir les alertes d'expiration.

### 4.3 Lancer

```bash
docker compose up -d
docker compose logs -f
```

Les journaux doivent montrer :

- côté **caddy** : `certificate obtained successfully` pour `stream.ondewave.fr` ;
- côté **mediamtx** : `[SRT] listener opened on :8890 (UDP)` et `[WebRTC] listener opened on :8889 (HTTP), :8189 (ICE/UDP), :8189 (ICE/TCP)`.

### 4.4 Vérifier le HTTPS et le CORS

Ces commandes se tapent sur la VM ou dans PowerShell sur ton PC, en écrivant `curl.exe` au lieu de `curl`.

```bash
# 1) Mauvais code : réponse 400 avec {"error":"authentication failed: ..."}
curl -i -X POST https://stream.ondewave.fr/live/whep -u viewer:faux \
     -H 'Origin: https://live.ondewave.fr' -H 'Content-Type: application/sdp' --data 'v=0'

# 2) Bon code (VIEWER_TOKEN de secrets.txt) sans flux en cours : réponse 404
curl -i -X POST https://stream.ondewave.fr/live/whep -u viewer:VIEWER_TOKEN \
     -H 'Origin: https://live.ondewave.fr' -H 'Content-Type: application/sdp' --data 'v=0'

# 3) Toute autre URL : 404 (la page lecteur intégrée de MediaMTX est masquée par Caddy)
curl -i https://stream.ondewave.fr/
```

Les réponses 1 et 2 doivent contenir `Access-Control-Allow-Origin: https://live.ondewave.fr`. Une erreur de certificat signifie que Caddy n'a pas encore obtenu son certificat (voir l'étape 4.3).

> MediaMTX 1.9.3 répond **400**, et non 401, à un mauvais code sur WHEP. C'est vérifié en test local, et le lecteur le gère.

---

## 5. Mettre en ligne le site spectateur

1. Ouvre un client FTP/SFTP (FileZilla, ou `lftp` sous WSL) avec les identifiants FTP de l'hébergement OVH (**Hébergements → FTP-SSH**).
2. Envoie **le contenu** de `website/` dans le dossier **`live/`** créé à l'étape 2.2, en y incluant `.htaccess`. Pense à afficher les fichiers cachés dans FileZilla.

   ```bash
   # Exemple avec lftp depuis WSL (remplace ftp.clusterXXX.hosting.ovh.net et ton identifiant)
   lftp -u TON_LOGIN_FTP ftp.clusterXXX.hosting.ovh.net \
        -e "mirror -R --verbose website/ live/; bye"
   ```

3. Ouvre `https://live.ondewave.fr` : l'écran de connexion doit s'afficher, avec le cadenas HTTPS.

Si ton domaine de stream n'est pas `stream.ondewave.fr`, modifie **`whepUrl`** en haut de `player.js` et **`connect-src`** dans `.htaccess`.

### 5.1 Vérifier l'ensemble depuis ton PC

Le script `tests\remote\verifier-deploiement.ps1` contrôle le DNS, le serveur, le site et la chaîne complète, sans rien modifier. Il n'affiche jamais les secrets.

1. Sans les secrets (DNS, certificats, redirections, CORS, en-têtes, refus d'un faux code) :

   ```powershell
   cd tests\remote
   powershell -ExecutionPolicy Bypass -File .\verifier-deploiement.ps1 -VmIp IP_VM
   ```

2. Avec les secrets, pour tester aussi le code spectateur, une vraie publication SRT (mire ffmpeg de 30 s) et la négociation WebRTC :

   ```powershell
   scp ubuntu@IP_VM:ps4-live-share/secrets.txt $env:TEMP\pls-secrets.txt
   powershell -ExecutionPolicy Bypass -File .\verifier-deploiement.ps1 -VmIp IP_VM -SecretsFile $env:TEMP\pls-secrets.txt
   Remove-Item $env:TEMP\pls-secrets.txt
   ```

   Pendant la mire, ouvre le lien spectateur sur le PC **et** sur un téléphone en 4G (Wi-Fi coupé) : c'est le seul moyen de vérifier que la vidéo passe vraiment par le port 8189 depuis Internet.

Chaque ligne `[ECHEC]` donne la piste à suivre. Le script renvoie le nombre d'échecs, 0 si tout va bien.

---

## 6. Réglages attendus côté source

MediaMTX attend du **H.264 dans du MPEG-TS sur SRT**. Pour que la vidéo passe bien en WebRTC :

| Paramètre | Valeur |
|-----------|--------|
| Codec | H.264 (profil Baseline, Main ou High) |
| **B-frames** | **0**, fortement recommandé : sans B-frames, chaque image peut être affichée dès sa réception, ce qui réduit la latence, et les décodeurs des navigateurs (Safari et mobiles notamment) les acceptent sans risque d'à-coups |
| Image clé (GOP) | toutes les 1 à 2 s (60 à 120 images à 60 i/s) ; sinon les spectateurs attendent l'image clé suivante |
| Débit 720p60 | 4 à 6 Mb/s en CBR, à adapter à ton débit montant |
| Conteneur | MPEG-TS, `pkt_size=1316` |
| Audio | aucun, ou il sera ignoré |
| Reconnexion | **obligatoire** : après une coupure ou un refus `someone is already publishing`, réessayer après 1, 2, 4, 8 puis 10 s. Une seule source à la fois : une 2e est refusée tant que la 1re est connectée |

URL de publication (elle figure dans `secrets.txt`) :

```
srt://stream.ondewave.fr:8890?streamid=publish:live:ps4:<PUBLISH_PASS>&passphrase=<SRT_PASSPHRASE>&pkt_size=1316
```

### 6.1 Test de bout en bout avec ffmpeg (simule la source, depuis ton PC)

Sur la VM, affiche les deux valeurs dont tu as besoin :

```bash
grep -E '^(PUBLISH_PASS|SRT_PASSPHRASE)=' ~/ps4-live-share/secrets.txt
```

Sur ton PC, dans **PowerShell**, colle-les entre les guillemets, puis lance la mire 720p60 :

```powershell
$PUBLISH_PASS = "colle-ici-PUBLISH_PASS"
$SRT_PASSPHRASE = "colle-ici-SRT_PASSPHRASE"
ffmpeg -hide_banner -re -f lavfi -i "testsrc2=size=1280x720:rate=60" -c:v libx264 -preset veryfast -tune zerolatency -profile:v high -bf 0 -g 60 -keyint_min 60 -sc_threshold 0 -b:v 4500k -maxrate 4500k -bufsize 2250k -pix_fmt yuv420p -an -f mpegts "srt://stream.ondewave.fr:8890?streamid=publish:live:ps4:${PUBLISH_PASS}&passphrase=${SRT_PASSPHRASE}&pkt_size=1316&latency=200000"
```

ffmpeg affiche une ligne `frame=… fps=60 …` qui avance : le flux part. Laisse la fenêtre ouverte et arrête avec **Ctrl+C**.

Sur la VM, `docker compose logs --tail=5 mediamtx` doit afficher `is publishing to path 'live', 1 track (H264)`.

### 6.1 bis Regarder depuis ton PC

1. Ouvre le **lien spectateur** de `secrets.txt` (`https://live.ondewave.fr/#token=…`) dans Chrome, Edge ou Firefox.
2. En 2 à 5 s, la mire de couleurs apparaît et la pastille passe au rouge **EN DIRECT**.
3. Clique sur **Infos** : tu dois lire `1280×720`, `images/s 60`, et un débit proche de `4.5 Mb/s`. Le nombre de paquets perdus doit rester proche de 0.
4. Teste **Plein écran** (ou double-clic sur la vidéo), puis Échap pour en sortir.
5. Fais Ctrl+C dans ffmpeg : la page passe en **HORS LIGNE** en quelques secondes. Relance ffmpeg : elle repasse **EN DIRECT** toute seule.
6. Pour vérifier la protection, ouvre `https://live.ondewave.fr` dans une fenêtre de navigation privée et saisis un faux code : « Code d'accès incorrect ou révoqué » doit s'afficher.

### 6.2 Test avec OBS

**Paramètres → Stream → Service : Personnalisé**, et colle l'URL SRT complète dans *Serveur* (laisse *Clé* vide). Dans **Sortie**, choisis l'encodeur x264 ou matériel, puis mets **Images B : 0** et **Intervalle d'images clés : 1 s**.

---

## 7. Partager avec les amis

Envoie-leur le **lien spectateur** de `secrets.txt` :

```
https://live.ondewave.fr/#token=XXXXXXXXXXXXXXXXXXXX
```

- Le jeton est après le `#` : il n'est **jamais envoyé** au serveur OVH et n'apparaît dans aucun journal. La page le retire aussitôt de la barre d'adresse.
- Ils peuvent aussi ouvrir `https://live.ondewave.fr` et saisir le code à la main.
- Si le stream n'est pas lancé, la page affiche *Hors ligne* et se connecte **toute seule** dès qu'il démarre.
- Tout est compatible avec Chrome, Edge, Firefox et Safari, sur PC, Android et iPhone.

### Révoquer l'accès (changer les codes)

```bash
cd ~/ps4-live-share
FORCE=1 ./init-secrets.sh IP_VM
docker compose restart mediamtx
cat secrets.txt     # nouveau lien spectateur et nouvelle URL SRT
```

Les anciens liens cessent de fonctionner immédiatement. Pense à mettre à jour l'URL SRT de ta source.

### Un code différent par ami (facultatif)

Dans `mediamtx.yml`, duplique le bloc `viewer` en gardant **le même nom d'utilisateur `viewer`** et en changeant seulement `pass` : MediaMTX accepte n'importe lequel des mots de passe. Tu peux ensuite révoquer un ami seul en supprimant son bloc, puis lancer `docker compose restart mediamtx`.

---

## 8. Sécurité : ce qui protège quoi

| Menace | Protection |
|--------|-----------|
| Quelqu'un publie à ta place | Identifiants `ps4:<PUBLISH_PASS>` + passphrase SRT (AES) |
| Quelqu'un coupe ton direct avec le mot de passe de publication, qui circule en clair dans le `streamid` | `overridePublisher: no` : toute 2e connexion est refusée tant que ta source émet |
| Interception du flux montant | Chiffrement SRT AES-128/256 via `passphrase` |
| Quelqu'un regarde sans y être invité | MediaMTX exige `viewer:<code>` pour chaque lecture (400 en WHEP sinon) |
| Lecture du flux en SRT, non chiffrée, avec le code spectateur | Fermée : `srtReadPassphrase` aléatoire, donnée à personne. Le code spectateur ne sert qu'au lecteur WebRTC |
| Un autre site intègre ton lecteur | CORS limité à `https://live.ondewave.fr` + CSP `frame-ancestors 'none'` |
| Exposition de l'admin MediaMTX | API, métriques, RTSP, RTMP et HLS désactivés ; Caddy n'expose que `/live/whep` |
| Indexation par Google | `noindex` (meta + en-tête), `robots.txt` |

La page web ne contient **aucun secret** : la vraie barrière, c'est MediaMTX. Le code spectateur ne permet que de *regarder*, jamais de publier.

---

## 9. Dépannage

| Symptôme | Cause probable |
|----------|---------------|
| Caddy n'obtient pas de certificat | DNS `stream` pas encore propagé, `stream` en nuage orange chez Cloudflare (il doit être gris), ou ports 80 et 443 fermés dans la Security List ou dans iptables |
| *Serveur injoignable* dans la page | `whepUrl` incorrect, HTTPS cassé, ou CORS : vérifie que l'URL du site est exactement `https://live.ondewave.fr`, sans `www` ni slash final |
| Toujours *Hors ligne* alors que la source émet | La source n'arrive pas : `docker compose logs mediamtx` doit afficher `is publishing to path 'live'`. Vérifie le port 8890/udp (aux deux endroits), le `streamid` et la passphrase |
| *Code d'accès incorrect* | Mauvais jeton, ou secrets régénérés depuis : reprends le lien dans `secrets.txt` |
| Connexion qui ne démarre jamais (reste sur *Réception de la vidéo…*) | Port 8189 bloqué ou mauvaise IP dans `webrtcAdditionalHosts` : relance `init-secrets.sh` avec la bonne IP publique |
| Image qui saccade ou se fige | B-frames activées côté source, ou débit trop élevé pour ta connexion montante : baisse le débit |
| Grand délai avant la première image | Intervalle d'images clés trop long côté source : vise 1 s |
| ffmpeg s'arrête tout de suite, sans erreur claire | Regarde `docker compose logs --tail=20 mediamtx` sur la VM : le message exact y figure (voir ci-dessous) |

Messages de MediaMTX à l'arrivée d'une source SRT refusée (relevés en test réel) :

| Message dans les logs | Signification |
|-----------------------|---------------|
| `closed: connection is encrypted, but not passphrase is defined in configuration` | La source n'a **pas** envoyé de passphrase. Le texte de MediaMTX est trompeur : ajoute `&passphrase=…` |
| `closed: invalid passphrase` | Passphrase fausse |
| `closed: someone is already publishing to path 'live'` | Une source émet déjà. Normal juste après une coupure : l'ancienne session est fermée en quelques secondes et la source qui réessaie passe. Si ça dure, une autre source tourne encore (un ffmpeg de test oublié ?) |
| `closed: authentication failed: authentication failed` | Mot de passe faux dans `streamid`, ou `streamid` sans identifiants (refus après 2 s) |
| `is publishing to path 'live', 1 track (H264)` | Tout est correct |

Commandes utiles :

```bash
docker compose ps
docker compose logs --tail=100 mediamtx
docker compose logs --tail=100 caddy
sudo iptables -L INPUT -n --line-numbers | head -20
```

---

## 10. Limites de l'offre gratuite

- **Trafic sortant Oracle** : 10 To par mois gratuits. À 4,5 Mb/s, un spectateur consomme environ 2 Go par heure : 5 amis pendant 3 h par soir, tous les soirs, représentent environ 1 To par mois.
- **CPU** : MediaMTX ne réencode rien, il ne fait que relayer les paquets. Une petite VM A1 supporte facilement des dizaines de spectateurs.
- **Ton débit montant** : seul le flux unique de la source compte, quel que soit le nombre de spectateurs.
- **Inactivité** : Oracle peut récupérer une VM *Always Free* jugée inactive (CPU durablement très bas). Passer le compte en *Pay As You Go* évite cela, et reste à 0 € si tu ne dépasses pas les limites gratuites.

---

## 11. Ce qui a été réellement testé

Tests exécutés le 13/12/2026 sur un PC Windows, avec le binaire officiel MediaMTX **1.9.3**, la configuration `mediamtx.template.yml` (adresses passées en local) et ffmpeg 9.0.1 :

| Test | Résultat |
|------|----------|
| MediaMTX 1.9.3 charge la configuration sans erreur (toutes les clés reconnues) | OK |
| SRT en mode caller sur UDP 8890, MPEG-TS + H.264 720p60, bon `streamid` + bonne passphrase | Accepté : `1 track (H264)` |
| SRT sans passphrase | Refusé |
| SRT avec une mauvaise passphrase de bonne longueur | Refusé (`invalid passphrase`) |
| SRT avec un mauvais mot de passe | Refusé (`authentication failed`) |
| SRT avec `publish:live` sans identifiants | Refusé |
| WHEP avec un mauvais code | 400 `authentication failed`, affiché « Code incorrect » par le lecteur |
| WHEP avec un bon code, sans flux | 404, affiché « Hors ligne » par le lecteur |
| WHEP sur un autre chemin que `live` | Refusé |
| Préflight CORS depuis l'origine autorisée | 204, `Access-Control-Allow-Origin` exact, en-tête `Authorization` autorisé |
| Lecteur : lien `#token=` → vidéo | 1280×720, 60 images/s, 4,4 Mb/s, 0 perte ; jeton retiré de l'adresse |
| Lecteur : arrêt de la source | Passe en « Hors ligne » en environ 6 s |
| Lecteur : redémarrage de la source | Repasse « En direct » seul, en environ 3 s |
| Lecteur : rechargement de la page | Reconnexion sans ressaisir le code |
| Coupure réseau de 10 s de la source (processus gelé) | Ancienne session fermée par MediaMTX en 2 s ; la source se reconnecte seule 1 s après la fin de la coupure |
| Source tuée puis relancée 0,2 s après (ancienne session encore ouverte) | 2 refus `someone is already publishing`, puis acceptée au 3e essai, 3,4 s après l'arrêt |
| 2e source avec les mêmes identifiants valides | Refusée ; la 1re continue |
| Bon mot de passe + fausse passphrase pendant le direct | Refusée ; la source en cours n'est **pas** coupée (avec `overridePublisher: yes`, elle l'était) |
| 300 tentatives hostiles (bon mot de passe, fausse passphrase) pendant la reconnexion de la source | La source se reconnecte au 1er essai et n'est plus coupée |

| `init-secrets.sh` lancé dans bash, puis configuration générée chargée par MediaMTX | OK ; refus de l'écraser sans `FORCE=1` ; refus d'une IP invalide |
| `verifier-deploiement.ps1 -Local` contre le banc local | Tous les contrôles OK, dont publication SRT et WHEP 201 avec candidats `8189/udp` et `8189/tcp` |
| Même script avec de faux secrets | Échecs détectés : code spectateur refusé, publication SRT rejetée ; secrets masqués |
| Même script contre un vrai site HTTPS derrière Cloudflare | Détection de Cloudflare, vérification du certificat et des redirections OK |
| Lecture SRT avec le code spectateur (`srtReadPassphrase` actif), sans passphrase puis avec celle de publication | Refusée les deux fois ; publication et lecteur WebRTC inchangés (vidéo 1280×720 affichée) |
| `open-firewall.sh` relancé, avec un faux `iptables` (pas de Linux sur le poste de test) | Aucun doublon au 2e passage ; rien n'est enregistré si Docker tourne déjà ; refus sans sudo |

**Non testé ici** (à vérifier sur la VM avec `verifier-deploiement.ps1`) : Caddy et Let's Encrypt, Docker, les pare-feu Oracle, le passage à travers Internet et les NAT, le `.htaccess` sur OVH, et le plein écran : le bouton appelle bien la fonction du navigateur, mais le navigateur de test ne l'autorise pas.
