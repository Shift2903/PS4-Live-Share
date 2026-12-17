#!/usr/bin/env bash
# Ouvre les ports nécessaires dans le pare-feu iptables de l'image Ubuntu d'Oracle Cloud.
# (Les règles du VCN / Security List dans la console Oracle restent à faire à part : voir docs/SERVEUR-LOUE.md.)
# Usage : sudo ./open-firewall.sh      (peut être relancé sans créer de doublons)
#
# À propos de Docker : les ports publiés par docker-compose sont redirigés vers les
# conteneurs par la chaîne FORWARD, que Docker gère lui-même. Les règles INPUT
# ci-dessous couvrent le trafic destiné à la VM elle-même ; elles sont gardées pour
# que le serveur fonctionne aussi sans Docker et pour que les ports ouverts soient
# visibles d'un coup d'œil (sudo iptables -L INPUT -n).
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "À lancer avec sudo." >&2
  exit 1
fi

# proto:port:commentaire
RULES=(
  "tcp:80:http-acme"
  "tcp:443:https-whep"
  "udp:8890:srt-ingest"
  "udp:8189:webrtc-udp"
  "tcp:8189:webrtc-tcp"
)

changed=0
for r in "${RULES[@]}"; do
  IFS=: read -r proto port comment <<<"$r"
  # La vérification reprend exactement la règle insérée, commentaire compris :
  # iptables -C ne reconnaît une règle que si toutes ses options sont identiques.
  rule=(-p "$proto" --dport "$port" -m state --state NEW
        -m comment --comment "ps4-live-share:$comment" -j ACCEPT)
  if iptables -C INPUT "${rule[@]}" 2>/dev/null; then
    echo "déjà ouvert : $proto/$port"
  else
    # Insertion en tête de chaîne : l'image Oracle termine INPUT par un REJECT.
    iptables -I INPUT 1 "${rule[@]}"
    echo "ouvert     : $proto/$port ($comment)"
    changed=1
  fi
done

if [[ $changed -eq 0 ]]; then
  echo "Aucun changement : rien à enregistrer."
  exit 0
fi

if ! command -v netfilter-persistent >/dev/null; then
  echo "netfilter-persistent absent : sudo apt install iptables-persistent pour garder les règles." >&2
  exit 0
fi

# Docker déjà actif : un enregistrement complet figerait aussi ses règles internes
# (adresses de conteneurs qui changent à chaque démarrage). On n'enregistre donc pas.
# (grep sans -q : il lit toute la sortie, sinon pipefail rendrait le test faux)
if iptables -S 2>/dev/null | grep -- '-N DOCKER' >/dev/null; then
  echo "Docker est actif : règles appliquées, mais pas enregistrées pour le redémarrage." >&2
  echo "Les conteneurs n'en dépendent pas (ils passent par la chaîne FORWARD de Docker)." >&2
  exit 0
fi

netfilter-persistent save
echo "Règles enregistrées (persistent au redémarrage)."
