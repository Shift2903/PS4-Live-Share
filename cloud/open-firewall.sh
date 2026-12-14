#!/usr/bin/env bash
# Ouvre les ports nécessaires dans le pare-feu iptables de l'image Ubuntu d'Oracle Cloud.
# (Les règles du VCN / Security List dans la console Oracle restent à faire à part : voir README.)
# Usage : sudo ./open-firewall.sh
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "À lancer avec sudo." >&2
  exit 1
fi

# proto:port:commentaire
RULES=(
  "tcp:80:http-acme"
  "tcp:443:https-whep"
  "udp:443:http3"
  "udp:8890:srt-ingest"
  "udp:8189:webrtc-udp"
  "tcp:8189:webrtc-tcp"
)

for r in "${RULES[@]}"; do
  IFS=: read -r proto port comment <<<"$r"
  if iptables -C INPUT -p "$proto" --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null; then
    echo "déjà ouvert : $proto/$port"
  else
    # Insertion en tête de chaîne : l'image Oracle termine INPUT par un REJECT.
    iptables -I INPUT 1 -p "$proto" --dport "$port" -m state --state NEW \
      -m comment --comment "ps4-live-share:$comment" -j ACCEPT
    echo "ouvert     : $proto/$port ($comment)"
  fi
done

if command -v netfilter-persistent >/dev/null; then
  netfilter-persistent save
  echo "Règles enregistrées (persistent au redémarrage)."
else
  echo "netfilter-persistent absent : sudo apt install iptables-persistent pour garder les règles." >&2
fi
