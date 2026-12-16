#!/usr/bin/env bash
# Installe tout sur un VPS Ubuntu 24.04 neuf (OVH, Oracle, IONOS…). Peut être relancé sans risque.
# Usage : sudo ./setup-vps.sh <IP_PUBLIQUE>
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID -eq 0 ]] || { echo "À lancer avec sudo." >&2; exit 1; }
IP="${1:?Usage : sudo $0 <IP_PUBLIQUE>}"
OWNER="${SUDO_USER:-root}"; HOME_O="$(getent passwd "$OWNER" | cut -d: -f6)"
export DEBIAN_FRONTEND=noninteractive
APT=(apt-get -y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold -o DPkg::Lock::Timeout=300)
step() { echo; echo "=== $* ==="; }
sed -i 's/\r$//' ./*.sh ./*.yml Caddyfile; chmod 700 . ./*.sh; chown -R "$OWNER": .

step "1/6 Mises à jour et paquets"
command -v cloud-init >/dev/null && cloud-init status --wait >/dev/null 2>&1 || true
echo "iptables-persistent iptables-persistent/autosave_v4 boolean true" | debconf-set-selections
echo "iptables-persistent iptables-persistent/autosave_v6 boolean true" | debconf-set-selections
"${APT[@]}" update; "${APT[@]}" upgrade
"${APT[@]}" install ca-certificates curl openssl python3 iptables iptables-persistent unattended-upgrades

step "2/6 Mises à jour de sécurité automatiques"
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades

step "3/6 SSH : clé obligatoire"
# Seulement si une clé est déjà installée, sinon on se fermerait la porte.
if ! command -v sshd >/dev/null; then echo "pas de serveur SSH sur cette machine"
elif [[ -s "$HOME_O/.ssh/authorized_keys" ]]; then
  mkdir -p /etc/ssh/sshd_config.d
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\nMaxAuthTries 3\n' > /etc/ssh/sshd_config.d/00-ps4-live-share.conf
  mkdir -p /run/sshd
  if sshd -t; then systemctl reload ssh 2>/dev/null || true; echo "mots de passe SSH refusés, clés seulement"
  else rm -f /etc/ssh/sshd_config.d/00-ps4-live-share.conf; echo "réglage SSH refusé par sshd : annulé" >&2; fi
else echo "ATTENTION : aucune clé SSH pour $OWNER, réglage SSH laissé tel quel" >&2; fi

step "4/6 Réseau"
printf 'net.core.rmem_max=8388608\nnet.core.wmem_max=8388608\n' > /etc/sysctl.d/90-ps4-live-share.conf
sysctl -q -p /etc/sysctl.d/90-ps4-live-share.conf || true
./open-firewall.sh      # nécessaire chez Oracle, sans effet gênant ailleurs

step "5/6 Docker"
command -v docker >/dev/null && docker compose version >/dev/null 2>&1 || "${APT[@]}" install docker.io docker-compose-v2
systemctl enable --now docker
[[ "$OWNER" == root ]] || usermod -aG docker "$OWNER"
docker --version; docker compose version

step "6/6 Secrets et lancement"
[[ -f secrets.env ]] && { echo "secrets conservés"; ./generer.sh; } || ./init-secrets.sh "$IP"
chown -R "$OWNER": .
docker compose pull -q; docker compose up -d; sleep 5; docker compose ps
echo; echo "Installé. Il reste : DNS stream -> $IP, puis ./spectateurs.sh ajouter <prénom>"
