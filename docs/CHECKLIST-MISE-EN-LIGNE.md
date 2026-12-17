# Checklist de mise en ligne

À cocher dans l'ordre. Chaque étape renvoie à la section du [guide du serveur loué](SERVEUR-LOUE.md) qui la détaille. Coût visé : **0 €/mois**, sans jamais cliquer sur « Upgrade » chez Oracle.

## Déjà fait (14/12/2026)

- [x] Compte Oracle Cloud créé, région Paris, alerte budget « alerte-1-euro » active.
- [x] Débit montant mesuré depuis le PC : 65 à 69 Mbit/s (un flux de 4,5 à 10 Mbit/s passe largement).
- [x] Site spectateur en ligne sur Cloudflare Pages, projet `ps4-live-share`, séparé de la boutique.
- [x] DNS : `live.ondewave.fr` → CNAME `ps4-live-share.pages.dev` (proxifié). Ancien CNAME vers OVH et TXT `ovhcontrol` supprimés.
- [x] `verifier-deploiement.ps1` : toute la partie site est au vert sur `https://live.ondewave.fr`.
- [x] `python tests/static/check_config.py` : aucun échec.

## 1. VM Oracle (bloqué : « Out of capacity » à Paris)

- [x] Clé d'API Oracle créée et tâche d'essais automatiques installée le 14/12/2026 (`tools/oracle/LISEZMOI.md`).

> **Tout le bloc 1, ainsi que les blocs 3 et 4, sont automatiques** : à la création, la tâche attache l'IP réservée, puis lance `tools/oracle/deployer.ps1`, qui installe le serveur. Les cases ci-dessous servent seulement à vérifier (journaux `creer-vm.log` et `deployer.log` dans `%USERPROFILE%\.ps4-live-share\`). Si l'installation a échoué, relance-la : `.\tools\oracle\deployer.ps1 -Ip IP_VM`.

- [ ] Instance `ps4-live-share` créée : Ubuntu 24.04, **VM.Standard.A1.Flex 1 OCPU / 6 Go**, ou en repli **VM.Standard.E2.1.Micro**. Les deux sont *Always Free-eligible*. (guide §1)
- [ ] Clé SSH `ps4-live-share` collée à la création.
- [ ] IP publique **réservée** attachée à la VNIC (gratuite tant qu'elle est attachée). Noter `IP_VM`.
- [ ] Security List : 5 règles d'entrée, source `0.0.0.0/0` (guide §1.1) :
  - [ ] TCP 80
  - [ ] TCP 443
  - [ ] UDP 8890
  - [ ] UDP 8189
  - [ ] TCP 8189

## 2. DNS du serveur

- [ ] Cloudflare : **A `stream` → `IP_VM`, DNS only (nuage gris)**. Pas d'AAAA. (guide §2.1)
- [ ] `Resolve-DnsName stream.ondewave.fr -Server 1.1.1.1` renvoie `IP_VM`.

## 3. Préparation de la VM (guide §3 — faite par `deployer.ps1`)

- [ ] `scp -r cloud ubuntu@IP_VM:ps4-live-share`
- [ ] `sudo apt update && sudo apt -y upgrade && sudo apt -y install ca-certificates curl openssl iptables-persistent`
- [ ] `sudo ./open-firewall.sh` **avant** Docker.
- [ ] Docker installé, `ubuntu` dans le groupe `docker`, `docker run --rm hello-world` OK.

## 4. Serveur (guide §4 — fait par `deployer.ps1`)

- [ ] `./init-secrets.sh IP_VM` (l'IP **publique**, le script refuse une IP privée).
- [ ] `secrets.txt` rapatrié dans `%USERPROFILE%\.ps4-live-share\` **hors du dépôt** (à copier aussi dans un gestionnaire de mots de passe).
- [ ] `docker compose up -d`, puis dans les journaux :
  - [ ] Caddy : `certificate obtained successfully` ;
  - [ ] MediaMTX : SRT sur `:8890`, WebRTC sur `:8889` et `:8189`.

## 5. Vérification depuis le PC (guide §5.1)

- [ ] `verifier-deploiement.ps1 -VmIp IP_VM` : 0 échec.
- [ ] `verifier-deploiement.ps1 -VmIp IP_VM -SecretsFile …` : publication SRT et WHEP 201, candidats `IP_VM:8189/udp`.
- [ ] Pendant la mire de 30 s : vidéo visible sur le PC **et** sur un téléphone en 4G (Wi-Fi coupé).
- [ ] Faux code dans une fenêtre privée : « Code d'accès incorrect ou révoqué ».

## 6. Source réelle

- [ ] Une source qui respecte [SPEC-SOURCE.md](SPEC-SOURCE.md) publie sur l'URL SRT de `secrets.txt`.
- [ ] Image 1280×720, 60 i/s, sans à-coups, pendant 30 min au moins.
- [ ] Coupure réseau de la source de 10 s : reprise toute seule.

## 7. Partage

- [ ] Lien `https://live.ondewave.fr/#token=…` envoyé à l'ami par un canal privé.
- [ ] En cas de fuite : `FORCE=1 ./init-secrets.sh IP_VM && docker compose restart mediamtx` (guide §7), puis mettre à jour l'URL SRT de la source.

## Ce qu'il ne faut jamais faire

- Passer le compte Oracle en *Pay As You Go* ou cliquer sur « Upgrade ».
- Mettre `stream` en nuage orange chez Cloudflare.
- Modifier les enregistrements `ondewave.fr`, `www`, MX, SPF, DKIM, `autoconfig`, `autodiscover`, ou le projet Pages `onde`.
- Versionner `mediamtx.yml`, `secrets.txt` ou une clé privée. `check_config.py` le détecte.
