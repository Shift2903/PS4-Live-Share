# Variante avec un serveur loué : relais et lecteur web
> Guide du premier plan (relais Oracle ou VPS). **Il n'est pas nécessaire** pour la version actuelle, qui reçoit sur ton PC : voir le [README](../README.md).

Diffusion vidéo privée à faible latence sur `https://live.ondewave.fr`, à **0 €/mois** :

```
 Source vidéo (H.264)                 VM Oracle Cloud Always Free               Cloudflare Pages
 ────────────────────                 ───────────────────────────               ────────────────
                       SRT chiffré     ┌──────────────────────────┐   HTTPS     live.ondewave.fr
  émetteur SRT  ─────────────────────▶ │ MediaMTX  :8890/udp      │ ◀────────── index.html
  (sortant,           + identifiants   │   └─ WebRTC :8189 udp/tcp│   (WHEP)    player.js
   aucun port ouvert                   │ Caddy     :443  (TLS)    │ ──────────▶ navigateurs des amis
   chez toi)                           └──────────────────────────┘   vidéo
                                          stream.ondewave.fr
```

- **Ingestion** : SRT sur `udp/8890`, avec un identifiant et un mot de passe (`streamid`) et un chiffrement AES (`passphrase`). La source se connecte vers le serveur : tu n'as aucun port à ouvrir sur ta box.
- **Diffusion** : WebRTC (WHEP), avec environ 0,3 à 1 s de latence. Seul le site `https://live.ondewave.fr` peut l'appeler (CORS). Chaque lecture exige le code spectateur.
- **Site** : des fichiers statiques sur **Cloudflare Pages** (offre gratuite), dans un projet `ps4-live-share` séparé de celui de la boutique. Le site `ondewave.fr`, `www` et la messagerie ne sont pas touchés.

```
PS4-Live-Share/
├── cloud/
│   ├── docker-compose.yml      MediaMTX + Caddy
│   ├── mediamtx.template.yml   config MediaMTX (modèle sans secrets)
│   ├── Caddyfile               HTTPS automatique pour stream.ondewave.fr
│   ├── init-secrets.sh         génère mediamtx.yml + secrets.txt
│   ├── open-firewall.sh        ouvre les ports dans iptables (image Oracle)
│   └── setup-vm.sh             installe tout sur la VM : paquets, pare-feu, Docker, secrets, démarrage
├── website/                    à déployer sur Cloudflare Pages (projet ps4-live-share)
│   ├── index.html
│   ├── style.css
│   ├── player.js               lecteur WHEP, état du direct, reconnexion
│   ├── _headers                en-têtes de sécurité (CSP, noindex, anti-iframe), lus par Pages
│   └── robots.txt
├── tests/local/
│   ├── prepare-local-test.ps1  banc de test sur ton PC Windows (sans VM)
│   └── simuler-source.ps1      source de référence ffmpeg avec reconnexion automatique
├── tests/remote/
│   └── verifier-deploiement.ps1  vérification du déploiement réel, depuis ton PC
├── tests/static/
│   └── check_config.py         cohérence des fichiers et absence de secrets (sans réseau)
├── tests/oracle/
│   └── test_creer_vm.py        tests du script Oracle contre un faux serveur local
├── tools/oracle/
│   ├── creer_vm.py             crée la VM Always Free par l'API Oracle (garde-fous 0 €)
│   ├── installer-tache.ps1     tâche planifiée Windows : un essai toutes les 5 min
│   ├── deployer.ps1            installe le serveur sur la VM depuis le PC (étapes 3 et 4)
│   └── LISEZMOI.md             clé d'API à créer, installation, journal
├── emitter/                    émetteur PS4 (en cours) : H.264 → MPEG-TS → SRT chiffré
│   ├── src/                    modules C11 (H.264, MPEG-TS, crypto, SRT, reconnexion)
│   ├── tests/run_all.py        tous les tests sur le PC (vecteurs crypto, ffmpeg, MediaMTX)
│   └── README.md
├── docs/
│   ├── AUDIT-PS4.md            capture sur PS4 14.00, architecture de l'émetteur, points ouverts
│   ├── CHECKLIST-MISE-EN-LIGNE.md  étapes à cocher jusqu'au premier direct
│   ├── PLAN-B-RELAIS.md        alternatives gratuites si Oracle reste plein
│   └── SPEC-SOURCE.md          contrat de la source vidéo (SRT, H.264 720p60, sans audio)
└── README.md
```

> **Avant chaque commit**, lance `python tests/static/check_config.py` : il vérifie en une seconde que les domaines, les ports et les marqueurs de secrets restent cohérents entre tous les fichiers, et qu'aucun secret n'est suivi par Git. Il renvoie le nombre d'échecs (0 = tout va bien).
>
> **Avant de louer quoi que ce soit**, tu peux tester toute la chaîne sur ton PC : voir l'[étape 0](#0-test-local-sur-ton-pc-facultatif-mais-conseillé).

## État d'avancement

| Partie | État |
|--------|------|
| Serveur relais d'origine (`cloud/` : MediaMTX 1.9.3 + Caddy) | Remplacé par `hebergement/` pour la mise en ligne. Conservé, testé sur un banc local Windows (voir [section 11](#11-ce-qui-a-été-réellement-testé)). Pas encore déployé sur Oracle Cloud |
| Site spectateur (`website/` : lecteur WHEP) | **En ligne** sur Cloudflare Pages (`ps4-live-share.pages.dev`, domaine `live.ondewave.fr`) ; la lecture attend le serveur |
| DNS (`stream` et `live`, chez Cloudflare) | `live` **fait** (CNAME vers Pages) ; `stream` **à faire** dès que la VM existe (section 2.1) |
| Vérification du déploiement (`tests/remote/`) | **Prêt**, testé contre le banc local ; à lancer après le déploiement (section 5.1) |
| Émetteur vidéo sur la PS4 | **Fonctionne** : 0.2 testée 30 min en jeu le 15/12/2026 (6 coupures), 0.3 testée 30 min sur l'écran d'accueil le 16/12 (aucune coupure de session, 29 s de trous dus au Wi-Fi). Restent 30 min en jeu avec la 0.3 et un essai depuis une autre connexion Internet. `emitter/` contient la 0.2 ; la 0.3 est le correctif [`emitter/v0.3/v0.3.patch`](../emitter/v0.3/v0.3.patch) |
| Icône sur la PS4 (`icone-ps4/`) | **01.01 essayée sur la console** le 16/12/2026 : direct lancé, jeu ouvert puis quitté, direct arrêté, le tout sans PC pour lancer (2 min). Suite : [docs/SUITE.md](SUITE.md) |
| Réception gratuite sur un PC (`Regarder-le-direct.cmd`) | **Fonctionne** à travers le port redirigé de la box : [hebergement/PLAN-GRATUIT-PC.md](../hebergement/PLAN-GRATUIT-PC.md) |
| Mise en ligne sur un VPS (`hebergement/` : MediaMTX 1.22.1 + Caddy) | **Préparée**, testée dans une machine Linux locale (22 contrôles). Rien n'est loué. Coûts : [hebergement/CHOIX-SERVEUR.md](../hebergement/CHOIX-SERVEUR.md) |
| Diagnostic du Wi-Fi (`tools/reseau/wifi.py`) | **Prêt** : relevés, comparaison avec les gels, choix du canal |
| Création automatique de la VM (`tools/oracle/`) | Tâche Windows **désactivée** le 16/12/2026 (conservée) : aucune capacité gratuite à Paris depuis le 14/12 |
| Source de référence (`tests/local/simuler-source.ps1`) | **Prête** : mire ffmpeg conforme à la spec, reconnexion 1-2-4-8-10 s testée |

Prochaines étapes : [docs/CHECKLIST-MISE-EN-LIGNE.md](CHECKLIST-MISE-EN-LIGNE.md).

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
   - Réseau : **Create new virtual cloud network** et **Create new public subnet**. Avec un VCN créé dans ce formulaire, la case d'IPv4 publique peut rester grisée : ce n'est pas grave, on attache une IP réservée à l'étape 4 ci-dessous.
   - Clé SSH : ajoute ta clé publique (`~/.ssh/id_ed25519.pub`).
3. Note l'**IP publique** de l'instance (on l'appelle `IP_VM` ci-dessous).
4. Pour que l'IP ne change jamais : **Instance → Attached VNICs → IPv4 Addresses → Edit → Reserved public IP**. Une IP réservée reste gratuite tant qu'elle est attachée à une instance.

> Si Oracle affiche « Out of capacity » pour l'A1, réessaie plus tard. La région Paris n'a qu'un *Availability Domain* : il n'y a pas d'autre choix que d'attendre. La forme **VM.Standard.E2.1.Micro** (1 Go de RAM, aussi *Always Free*) suffit pour relayer un seul flux à un seul spectateur ; c'est la solution de repli.
>
> **Ne clique jamais sur « Upgrade »** : le projet reste en offre gratuite. Une alerte budget à 1 € est en place sur le compte.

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

## 2. DNS chez Cloudflare

Les serveurs DNS de `ondewave.fr` sont chez **Cloudflare**. Le site `ondewave.fr`, `www` (projet Pages de la boutique) et la messagerie OVH (MX, SPF, DKIM, autoconfig…) ne sont **pas** touchés : on n'ajoute que deux lignes.

### 2.1 `stream.ondewave.fr` → la VM

**Tableau de bord Cloudflare → ondewave.fr → DNS → Records → Add record** :

- Type : **A**
- Name : `stream`
- IPv4 address : `IP_VM`
- Proxy status : **DNS only** (nuage **gris**). C'est obligatoire : le proxy Cloudflare (nuage orange) ne transporte que le HTTP, il bloquerait le SRT (UDP 8890), le WebRTC (8189) et le certificat de Caddy.
- TTL : Auto.

> N'ajoute **pas** d'enregistrement AAAA pour `stream`, sauf si tu configures aussi l'IPv6 sur la VM. Sinon, certains navigateurs essaieront une adresse qui ne répond pas.

### 2.2 `live.ondewave.fr` → Cloudflare Pages (fait le 14/12/2026)

L'hébergement OVH gratuit (100 Mo) refuse d'ajouter un domaine de plus au Multisite. Le site spectateur est donc servi par **Cloudflare Pages**, gratuitement :

1. **Workers & Pages → Create application → Pages → Upload assets** : projet `ps4-live-share`, distinct du projet `onde` de la boutique.
2. **ps4-live-share → Custom domains → Set up a custom domain** : `live.ondewave.fr`. Cloudflare crée lui-même l'enregistrement **CNAME `live` → `ps4-live-share.pages.dev`**, proxifié (nuage orange), et le certificat HTTPS.

Ici, le nuage orange est **normal et nécessaire** : c'est Pages qui sert le site. Seul `stream` doit rester gris.

Vérifie depuis ton PC :

```powershell
Resolve-DnsName stream.ondewave.fr -Server 1.1.1.1     # doit afficher IP_VM (pas une IP Cloudflare)
Resolve-DnsName live.ondewave.fr -Server 1.1.1.1       # IP Cloudflare : normal
```

---

## 3. Préparer la VM

> **Automatique** : dès que la tâche planifiée crée la VM, elle attache une IP réservée puis lance
> `tools/oracle/deployer.ps1`, qui fait les étapes 3 et 4 ci-dessous avec `cloud/setup-vm.sh`
> (Docker vient des dépôts Ubuntu). Les secrets sont générés **sur la VM** puis rapatriés dans
> `%USERPROFILE%\.ps4-live-share\secrets.txt`. Pour relancer à la main :
> `.\tools\oracle\deployer.ps1 -Ip IP_VM`. Les étapes détaillées restent utiles en cas de problème.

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

## 5. Mettre en ligne le site spectateur (Cloudflare Pages)

Le site est déjà en ligne. Pour publier une nouvelle version après une modification de `website/` :

1. Fabrique une archive avec les fichiers **à la racine** (pas de dossier `website/` dedans) :

   ```powershell
   Compress-Archive -Path website\* -DestinationPath $env:TEMP\live-site.zip -Force
   ```

   `Compress-Archive` ignore les fichiers dont le nom commence par un point, mais `_headers` est bien inclus.
2. **Cloudflare → Workers & Pages → ps4-live-share → Create deployment** → *Production* → glisse l'archive → **Save and deploy**.
3. Ouvre `https://live.ondewave.fr` : l'écran de connexion doit s'afficher, avec le cadenas HTTPS.

Le fichier `_headers` remplace l'ancien `.htaccess` d'OVH : CSP (`connect-src https://stream.ondewave.fr`, `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `noindex`, `nosniff`, `no-referrer`, HSTS, `no-cache`, et retrait du `Access-Control-Allow-Origin: *` que Pages ajoute par défaut. Le passage de `http://` à `https://` est fait par Cloudflare. Pages ne sert jamais `_headers` aux visiteurs.

Si ton domaine de stream n'est pas `stream.ondewave.fr`, modifie **`whepUrl`** en haut de `player.js` et **`connect-src`** dans `_headers`.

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

Variante sans copier-coller des secrets, avec reconnexion automatique comme une vraie source : copie `secrets.txt` sur le PC (voir §5.1), puis

```powershell
powershell -ExecutionPolicy Bypass -File tests\local\simuler-source.ps1 -SecretsFile $env:TEMP\pls-secrets.txt
```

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

- Le jeton est après le `#` : il n'est **jamais envoyé** au serveur qui héberge la page (Cloudflare Pages) et n'apparaît dans aucun de ses journaux. La page le retire aussitôt de la barre d'adresse.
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
- **Inactivité** : Oracle peut récupérer une VM *Always Free* jugée inactive (CPU durablement très bas sur 7 jours). Le projet reste volontairement en offre gratuite (pas de *Pay As You Go*) : si la VM est récupérée, il suffit de la recréer et de relancer les étapes 3 et 4.
- **Cloudflare Pages** : gratuit, 500 déploiements par mois, bande passante non facturée pour un site statique.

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

Tests exécutés le 14/12/2026 sur le site publié (`https://ps4-live-share.pages.dev`) :

| Test | Résultat |
|------|----------|
| `index.html`, `player.js`, `style.css`, `robots.txt` servis | 200, contenu identique au dépôt |
| `http://` | 301 vers `https://` |
| En-têtes de `_headers` (CSP, X-Frame-Options, noindex, nosniff, Referrer-Policy, Permissions-Policy, HSTS, no-cache) | Présents sur toutes les pages |
| `Access-Control-Allow-Origin` | Absent (le `*` par défaut de Pages est retiré) |
| `/_headers` | Non servi (Pages renvoie la page d'accueil) |
| `whepUrl` de `player.js` | `https://stream.ondewave.fr/live/whep` |

Banc local rejoué le 14/12/2026 au soir avec MediaMTX 1.9.3 (binaire officiel) et la configuration à jour :

| Test | Résultat |
|------|----------|
| `verifier-deploiement.ps1 -Local` avec les secrets de test | 0 échec : 404 masqué, CORS exact, origine étrangère refusée, faux code refusé (400), bon code accepté, publication SRT acceptée, WHEP 201 avec candidats `8189/udp` et `8189/tcp` |
| `simuler-source.ps1` + lecteur dans le navigateur | « En direct », 1280×720, 61 i/s, 4,57 Mb/s, 0 paquet perdu, tampon 16 ms ; jeton retiré de l'adresse |
| ffmpeg de la source tué en plein direct | 1er essai refusé 2 s après (`someone is already publishing`, normal), 2e accepté 4 s après ; le lecteur passe « Hors ligne » puis revient seul « En direct » environ 9 s après la coupure |
| Lien avec un faux code | « Code d'accès incorrect ou révoqué », rien n'est mémorisé |

`simuler-source.ps1` (14/12/2026) : flux produit vérifié avec ffprobe (H.264 High, 1280×720, 60/1, 0 image B, 1 image clé par seconde, aucune piste audio) ; sans serveur, il réessaie après 1 puis 2 s, et les secrets n'apparaissent jamais à l'écran (remplacés par `<secret>`).

Durcissements ajoutés le 14/12/2026, **non testés faute de Docker et de Caddy sur le poste** (le script de vérification les couvre une fois la VM en ligne) : `no-new-privileges` sur les deux conteneurs ; Caddy limité aux méthodes OPTIONS, POST, PATCH et DELETE sur `/live/whep` avec un corps de 64 Ko au plus, et en-tête `Via` retiré. Testé : `init-secrets.sh` refuse désormais une IP mal formée (`300.1.1.1`, `08.1.1.1`) ou privée (`10.x`, `172.16-31.x`, `192.168.x`, `100.64-127.x`, `127.x`).

**Non testé ici** (à vérifier sur la VM avec `verifier-deploiement.ps1`) : Caddy et Let's Encrypt, Docker, les pare-feu Oracle, le passage à travers Internet et les NAT, la lecture WHEP réelle depuis `live.ondewave.fr`, et le plein écran : le bouton appelle bien la fonction du navigateur, mais le navigateur de test ne l'autorise pas.
