#!/usr/bin/env bash
# PS4 Live Share — installe tout le serveur sur une VM Ubuntu 24.04 neuve (Oracle Cloud).
# Lancé depuis le PC par tools/oracle/deployer.ps1, ou à la main sur la VM :
#   cd ~/ps4-live-share && sudo ./setup-vm.sh <IP_PUBLIQUE_DE_LA_VM>
#
# Étapes (chacune peut être rejouée sans risque) :
#   1. mises à jour et paquets (Docker vient des dépôts Ubuntu : pas de script curl | sh)
#   2. pare-feu iptables de l'image Oracle (open-firewall.sh), AVANT Docker
#   3. Docker + plugin compose, utilisateur ubuntu ajouté au groupe docker
#   4. secrets (init-secrets.sh) : seulement s'ils n'existent pas encore
#   5. docker compose up -d, puis état des conteneurs
set -euo pipefail
cd "$(dirname "$0")"

[[ $EUID -eq 0 ]] || { echo "À lancer avec sudo." >&2; exit 1; }
PUBLIC_IP="${1:-}"
[[ -n "$PUBLIC_IP" ]] || { echo "Usage : sudo $0 <IP_PUBLIQUE_DE_LA_VM>" >&2; exit 1; }
OWNER="${SUDO_USER:-ubuntu}"
export DEBIAN_FRONTEND=noninteractive
APT=(apt-get -y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)

step() { echo; echo "=== $* ==="; }

# Les scripts copiés depuis Windows peuvent avoir des fins de ligne CRLF.
sed -i 's/\r$//' ./*.sh ./*.yml Caddyfile
chmod +x ./*.sh

step "1/5 Attente de la fin de cloud-init et des mises à jour automatiques"
command -v cloud-init >/dev/null && cloud-init status --wait >/dev/null 2>&1 || true
for _ in $(seq 1 60); do
  fuser /var/lib/dpkg/lock-frontend >/dev/null 2>&1 || break
  sleep 5
done

step "1/5 Paquets"
# iptables-persistent pose une question à l'installation : réponse « oui » donnée d'avance.
echo "iptables-persistent iptables-persistent/autosave_v4 boolean true" | debconf-set-selections
echo "iptables-persistent iptables-persistent/autosave_v6 boolean true" | debconf-set-selections
"${APT[@]}" update
"${APT[@]}" upgrade
"${APT[@]}" install ca-certificates curl openssl iptables-persistent

step "2/5 Pare-feu de la VM"
./open-firewall.sh

step "3/5 Docker"
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  "${APT[@]}" install docker.io docker-compose-v2
fi
systemctl enable --now docker
usermod -aG docker "$OWNER"
docker --version
docker compose version

step "4/5 Secrets"
if [[ -f mediamtx.yml ]]; then
  echo "mediamtx.yml existe déjà : secrets conservés (FORCE=1 ./init-secrets.sh pour les changer)."
else
  sudo -u "$OWNER" ./init-secrets.sh "$PUBLIC_IP"
fi
chown "$OWNER": mediamtx.yml secrets.txt
chmod 600 mediamtx.yml secrets.txt

step "5/5 Lancement"
docker compose pull -q
docker compose up -d
sleep 5
docker compose ps
echo
echo "Serveur installé. Le certificat HTTPS arrive dès que stream.ondewave.fr pointe vers $PUBLIC_IP"
echo "(suivre : docker compose logs -f caddy)."
