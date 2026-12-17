#!/usr/bin/env bash
# Construit le PKG de Live Share Libre, sous Linux/WSL : construire.sh <version, ex. 01.01> <dossier de sortie>
# Mêmes programmes que l'icône d'origine (icone-ps4/), à l'octet près : seuls l'identifiant, le nom et les images changent.
# Avant : python icone-ps4/images.py <sortie>/img/assets <sortie>/img/icon0.png <sortie>/apercus <version>
set -euo pipefail; H=$(cd "$(dirname "$0")" && pwd)
AVEC_REPRISE=1 APP_ID=LIVS00002 APP_NOM="Live Share Libre" APP_FICHIER=LiveShareLibre bash "$H/../icone-ps4/construire.sh" "$1" "$2"
python3 "$H/../tests/libre/test_paquet.py" "$2/paquet"      # refuse tout programme qui n'a pas déjà tourné sur la console
