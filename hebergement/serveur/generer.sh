#!/usr/bin/env bash
# Fabrique conf/mediamtx.yml (modèle + secrets.env + spectateurs.txt). Appelé par les autres scripts.
set -euo pipefail
cd "$(dirname "$0")"; umask 077
# shellcheck disable=SC1091
. ./secrets.env
: "${PUBLIC_IP:?}" "${PUBLISH_HASH:?}" "${SRT_PASSPHRASE:?}" "${SRT_READ_PASSPHRASE:?}"
touch spectateurs.txt; mkdir -p conf; chmod 755 conf
bloc=""
while IFS=' ' read -r nom hash _; do
  [[ -n "$nom" && "$nom" != \#* ]] || continue
  [[ "$hash" =~ ^[A-Za-z0-9+/]{43}=$ ]] || { echo "spectateurs.txt : empreinte invalide pour $nom" >&2; exit 1; }
  bloc+=$'\n'"  - user: viewer        # $nom"$'\n'"    pass: 'sha256:$hash'"$'\n'"    ips: []"$'\n'"    permissions:"$'\n'"      - action: read"$'\n'"        path: live"
done < spectateurs.txt
t="$(<mediamtx.template.yml)"
t="${t//__PUBLISH_HASH__/$PUBLISH_HASH}"; t="${t//__SRT_PASSPHRASE__/$SRT_PASSPHRASE}"
t="${t//__SRT_READ_PASSPHRASE__/$SRT_READ_PASSPHRASE}"; t="${t//__PUBLIC_IP__/$PUBLIC_IP}"
t="${t//__SPECTATEURS__/$bloc}"
[[ ! "$t" =~ __[A-Z_]+__ ]] || { echo "Un marqueur n'a pas été remplacé : conf/mediamtx.yml inchangé." >&2; exit 1; }
# MediaMTX ignore une modification qui suit la précédente de moins d'une seconde (constaté en test) :
# on attend, sinon un code tout juste créé resterait refusé.
if [[ -f conf/mediamtx.yml ]] && (( $(date +%s) - $(stat -c %Y conf/mediamtx.yml) < 3 )); then sleep 3; fi
# Écriture à côté puis remplacement : MediaMTX ne lit jamais un fichier à moitié écrit.
printf '%s\n' "$t" > conf/.nouveau.yml
chmod 644 conf/.nouveau.yml      # lisible par le conteneur sans droit spécial ; le dossier parent est en 700
mv conf/.nouveau.yml conf/mediamtx.yml
