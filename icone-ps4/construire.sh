#!/usr/bin/env bash
# Construit le PKG, sous Linux/WSL : construire.sh <version, ex. 01.00> <dossier de sortie>
# OO_PS4_TOOLCHAIN : OpenOrbis v0.5.4 ; PS4_PAYLOAD_SDK : SDK des payloads. Les images viennent de images.py (dossier img/).
# AVEC_REPRISE=1 : met la copie modifiée de PBS (voir pbs-reprise/) à la place de l'original.
# APP_ID, APP_NOM et APP_FICHIER : autre identité, avec exactement les mêmes programmes (voir libre/).
# Aucun réglage ni secret n'entre dans le PKG : config.ini reste dans /data/ps4-live-share sur la console.
set -euo pipefail; export DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1
V=$1; mkdir -p "$2"; OUT=$(realpath "$2"); H=$(cd "$(dirname "$0")" && pwd); R=$(dirname "$H"); T=${OO_PS4_TOOLCHAIN:?}; S=${PS4_PAYLOAD_SDK:?}; B=$T/bin/linux
[[ $V =~ ^[0-9]{2}\.[0-9]{2}$ ]]; ID=${APP_ID:-LIVS00001}; NOM=${APP_NOM:-Live Share}; FICHIER=${APP_FICHIER:-LiveShare}; CID=IV0000-${ID}_00-PS4LIVESHARE0000
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; cd "$W"; mkdir -p assets sce_sys/about sce_module o
cp "$OUT"/img/assets/ecran*.img assets/; cp "$OUT/img/icon0.png" sce_sys/; cp "$T/samples/graphics/sce_sys/about/right.sprx" sce_sys/about/; cp "$T"/samples/graphics/sce_module/*.prx sce_module/
PBS=emitter/build/ps4-test-kit/2-pbs-remote-stream.elf; SOMME=c877e0199ba5f9d56be5c660b9b7d9de925ad64f254d6801352b283307850bb2
if [[ ${AVEC_REPRISE:-0} == 1 ]]; then PBS=emitter/build/pbs-reprise/pbs-remote-stream-reprise.elf; SOMME=7908b2c5554d2e0541528cb62aae07c211029ec62776342cf7776e3b2526bb34; fi
cp "$R/$PBS" assets/pbs.elf; cp "$R/emitter/build/v0.3/ps4/ps4-live-share-c3.elf" assets/emetteur.elf
sha256sum -c - <<< "$SOMME  assets/pbs.elf
9eb58fa75fe623dafad4f948e06f0974c4c9d6489c4d4daa84b99e9e6dcb8808  assets/emetteur.elf"
"$S/bin/orbis-clang" -O2 -Wall -Wextra -Werror "$H/src/arret.c" -o assets/arret.elf
F=(--target=x86_64-pc-freebsd12-elf -fPIC -funwind-tables -O2 -Wall -isysroot "$T" -isystem "$T/include" -I"$H/src" -I"$T/samples/_common")
clang -std=gnu11 "${F[@]}" -c "$H/src/lancement.c" -o o/lancement.o
X=(-isystem "$T/include/c++/v1"); clang++ "${X[@]}" "${F[@]}" -c "$H/src/main.cpp" -o o/main.o
cp "$T/samples/_common/graphics.cpp" o/graphics.cpp; clang++ "${X[@]}" "${F[@]}" -c o/graphics.cpp -o o/graphics.o
ld.lld -m elf_x86_64 -pie --script "$T/link.x" --eh-frame-hdr -L"$T/lib" -lc -lkernel -lc++ -lSceVideoOut -lSceSysmodule -lScePad -lSceUserService -lSceSystemService "$T/lib/crt1.o" o/*.o -o o/app.elf
"$B/create-fself" -in=o/app.elf -out=o/app.oelf --eboot eboot.bin --paid 0x3800000000000011
sfo() { "$B/PkgTool.Core" sfo_setentry sce_sys/param.sfo "$@" > /dev/null; }; "$B/PkgTool.Core" sfo_new sce_sys/param.sfo
for e in APP_TYPE:1 ATTRIBUTE:0 DOWNLOAD_DATA_SIZE:0 SYSTEM_VER:0; do sfo "${e%%:*}" --type Integer --maxsize 4 --value "${e#*:}"; done
sfo APP_VER --type Utf8 --maxsize 8 --value "$V"; sfo VERSION --type Utf8 --maxsize 8 --value "$V"; sfo CATEGORY --type Utf8 --maxsize 4 --value gd
sfo CONTENT_ID --type Utf8 --maxsize 48 --value "$CID"; sfo TITLE --type Utf8 --maxsize 128 --value "$NOM"; sfo TITLE_ID --type Utf8 --maxsize 12 --value "$ID"
L=$(echo eboot.bin sce_sys/about/right.sprx sce_sys/param.sfo sce_sys/icon0.png sce_module/* assets/*)
"$B/create-gp4" -out pkg.gp4 --content-id="$CID" --files "$L"; 
# pkg_build demande OpenSSL 1.1, absent d'Ubuntu récent : cette étape passe par PkgTool.Core sous Windows.
D="/mnt/c/Program Files/dotnet/dotnet.exe"; N=$(wslpath -w "$R/emitter/build/icone/pkgtool/PkgTool.Core.dll")
rm -rf "$OUT/paquet"; mkdir "$OUT/paquet"; cp -r pkg.gp4 eboot.bin sce_sys sce_module assets "$OUT/paquet/"; cd "$OUT/paquet"
"$D" --roll-forward Major "$N" pkg_build pkg.gp4 .; mv "$CID.pkg" "$OUT/$FICHIER-$V.pkg"; cd "$W"
cp o/app.elf assets/arret.elf "$OUT/"; echo "construit : $FICHIER-$V.pkg"; sha256sum "$OUT/$FICHIER-$V.pkg" | cut -c1-64
