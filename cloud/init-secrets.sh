#!/usr/bin/env bash
# Génère mediamtx.yml à partir du modèle, avec des secrets aléatoires.
# Usage : ./init-secrets.sh <IP_PUBLIQUE_DE_LA_VM>
#         FORCE=1 ./init-secrets.sh <IP>   pour régénérer (invalide les anciens jetons)
set -euo pipefail
cd "$(dirname "$0")"

PUBLIC_IP="${1:-}"
if [[ ! "$PUBLIC_IP" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
  echo "Usage : $0 <IP_PUBLIQUE_DE_LA_VM>   (ex. $0 203.0.113.10)" >&2
  exit 1
fi
IFS=. read -r o1 o2 o3 o4 <<<"$PUBLIC_IP"
for o in "$o1" "$o2" "$o3" "$o4"; do
  if [[ "$o" =~ ^0[0-9] ]] || (( 10#$o > 255 )); then
    echo "IP invalide : $PUBLIC_IP" >&2
    exit 1
  fi
done
if (( o1 == 10 || o1 == 127 || o1 == 0 || (o1 == 172 && o2 >= 16 && o2 <= 31) \
      || (o1 == 192 && o2 == 168) || (o1 == 169 && o2 == 254) || (o1 == 100 && o2 >= 64 && o2 <= 127) )); then
  echo "$PUBLIC_IP est une adresse privée : il faut l'IP PUBLIQUE de la VM (console Oracle)." >&2
  exit 1
fi

if [[ -f mediamtx.yml && "${FORCE:-0}" != "1" ]]; then
  echo "mediamtx.yml existe déjà. Relancez avec FORCE=1 pour régénérer tous les secrets." >&2
  exit 1
fi

command -v openssl >/dev/null || { echo "openssl est requis (sudo apt install openssl)." >&2; exit 1; }

gen() { openssl rand -base64 96 | tr -dc 'A-Za-z0-9' | head -c "$1"; }

PUBLISH_PASS="$(gen 24)"
VIEWER_TOKEN="$(gen 20)"
SRT_PASSPHRASE="$(gen 32)"
SRT_READ_PASSPHRASE="$(gen 32)"   # ferme la lecture SRT ; n'est donnée à personne

umask 077
sed -e "s|__PUBLISH_PASS__|${PUBLISH_PASS}|" \
    -e "s|__VIEWER_TOKEN__|${VIEWER_TOKEN}|" \
    -e "s|__SRT_PASSPHRASE__|${SRT_PASSPHRASE}|" \
    -e "s|__SRT_READ_PASSPHRASE__|${SRT_READ_PASSPHRASE}|" \
    -e "s|__PUBLIC_IP__|${PUBLIC_IP}|" \
    mediamtx.template.yml > mediamtx.yml

if grep -q '__[A-Z_]*__' mediamtx.yml; then
  echo "Erreur : un marqueur n'a pas été remplacé dans mediamtx.yml." >&2
  rm -f mediamtx.yml
  exit 1
fi

SRT_URL="srt://stream.ondewave.fr:8890?streamid=publish:live:ps4:${PUBLISH_PASS}&passphrase=${SRT_PASSPHRASE}&pkt_size=1316"
VIEW_URL="https://live.ondewave.fr/#token=${VIEWER_TOKEN}"

cat > secrets.txt <<EOF
# PS4 Live Share — secrets générés le $(date -u +%Y-%m-%dT%H:%M:%SZ)
# NE PAS partager ce fichier. Seul le lien spectateur se donne aux amis.

PUBLISH_PASS=${PUBLISH_PASS}
SRT_PASSPHRASE=${SRT_PASSPHRASE}
VIEWER_TOKEN=${VIEWER_TOKEN}

URL de publication SRT (source vidéo) :
${SRT_URL}

Lien spectateur à partager :
${VIEW_URL}
EOF

echo "OK : mediamtx.yml et secrets.txt générés (droits 600)."
echo
echo "Lien spectateur : ${VIEW_URL}"
echo "URL SRT et mots de passe : voir secrets.txt"
echo
echo "Appliquez avec : docker compose up -d   (ou docker compose restart mediamtx si déjà lancé)"
