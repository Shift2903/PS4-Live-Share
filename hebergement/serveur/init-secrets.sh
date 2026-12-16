#!/usr/bin/env bash
# Crée les secrets du serveur. Usage : ./init-secrets.sh <IP_PUBLIQUE>   (FORCE=1 pour tout changer)
# Écrit secrets.env (gardé sur le serveur) et a-recuperer.txt (pour le PC, puis à effacer du serveur).
set -euo pipefail
cd "$(dirname "$0")"; umask 077
IP="${1:-}"
[[ "$IP" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || { echo "Usage : $0 <IP_PUBLIQUE>" >&2; exit 1; }
for o in "${BASH_REMATCH[@]:1}"; do (( 10#$o <= 255 )) || { echo "IP invalide : $IP" >&2; exit 1; }; done
if [[ "${IP_PRIVEE_OK:-0}" != 1 && "$IP" =~ ^(0|10|127|169\.254|192\.168|172\.(1[6-9]|2[0-9]|3[01])|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7]))\. ]]; then
  echo "$IP est une adresse privée : il faut l'IP publique du serveur." >&2; exit 1
fi
[[ ! -f secrets.env || "${FORCE:-0}" == 1 ]] || { echo "secrets.env existe déjà (FORCE=1 pour tout changer)." >&2; exit 1; }
gen() { local s=""; while (( ${#s} < $1 )); do s+="$(openssl rand -base64 48 | tr -dc 'A-Za-z0-9')"; done; printf '%s' "${s:0:$1}"; }
PUB="$(gen 24)"; PHRASE="$(gen 32)"
cat > secrets.env <<F
PUBLIC_IP=$IP
PUBLISH_HASH=$(printf '%s' "$PUB" | openssl dgst -sha256 -binary | base64)
SRT_PASSPHRASE=$PHRASE
SRT_READ_PASSPHRASE=$(gen 32)
F
cat > a-recuperer.txt <<F
# PS4 Live Share — à garder sur le PC, hors du dépôt, puis à effacer du serveur. NE PAS partager.
PUBLISH_PASS=$PUB
SRT_PASSPHRASE=$PHRASE
F
[[ "${FORCE:-0}" != 1 ]] || : > spectateurs.txt
./generer.sh
echo "Secrets créés (rien n'est affiché). Ajoute un spectateur : ./spectateurs.sh ajouter <prénom>"
