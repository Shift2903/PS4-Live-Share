#!/usr/bin/env bash
# Gestion des spectateurs : un code par personne, retirable sans déranger les autres.
#   ./spectateurs.sh ajouter <nom>     crée un code et affiche UNE FOIS le lien à envoyer
#   ./spectateurs.sh retirer <nom>     refuse toute nouvelle connexion ; ajouter --couper pour arrêter
#                                      aussi une lecture en cours (coupe tout le monde ~5 s)
#   ./spectateurs.sh lister
set -euo pipefail
cd "$(dirname "$0")"; umask 077
act="${1:-}"; nom="${2:-}"; touch spectateurs.txt
[[ "$act" == lister ]] && { awk 'NF>=2{print $1, "(depuis le " $3 ")"}' spectateurs.txt; exit 0; }
[[ "$act" =~ ^(ajouter|retirer)$ && "$nom" =~ ^[A-Za-z0-9_-]{1,32}$ ]] || { sed -n '2,7p' "$0"; exit 1; }
existe() { awk -v n="$nom" '$1==n{f=1} END{exit !f}' spectateurs.txt; }
cp spectateurs.txt .spectateurs.avant
if [[ "$act" == ajouter ]]; then
  existe && { echo "$nom existe déjà : retire-le d'abord." >&2; exit 1; }
  code=""; while (( ${#code} < 24 )); do code+="$(openssl rand -base64 48 | tr -dc 'A-Za-z0-9')"; done; code="${code:0:24}"
  echo "$nom $(printf '%s' "$code" | openssl dgst -sha256 -binary | base64) $(date +%F)" >> spectateurs.txt
else
  existe || { echo "$nom n'existe pas." >&2; exit 1; }
  awk -v n="$nom" '$1!=n' .spectateurs.avant > spectateurs.txt
fi
./generer.sh || { mv .spectateurs.avant spectateurs.txt; echo "Rien n'a été changé." >&2; exit 1; }
rm -f .spectateurs.avant
# MediaMTX relit sa configuration tout seul, sans couper le direct.
if [[ "$act" == ajouter ]]; then
  echo "Lien de $nom (affiché une seule fois, à envoyer en privé) :"
  echo "https://${PLS_SITE:-live.ondewave.fr}/#token=$code"
else
  echo "$nom ne peut plus se connecter."
  [[ "${3:-}" != --couper ]] || docker compose restart mediamtx
fi
