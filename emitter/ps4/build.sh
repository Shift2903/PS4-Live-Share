#!/usr/bin/env bash
# PS4 Live Share — compile l'émetteur en payload ELF pour la console (Orbis).
#
# Prérequis : le SDK ps4-payload-dev/sdk compilé et installé (README de l'émetteur), et
#   PS4_PAYLOAD_SDK=<dossier d'installation du SDK>
# Marche sous Linux/WSL et sous MSYS2 (bash de MSYS2, LLVM de MSYS2). L'édition de liens
# appelle orbis-ld directement avec les arguments qu'orbis-clang lui passerait : sous
# Windows, clang ne sait pas lancer ce script bash lui-même.
#
# Sortie : emitter/build/ps4/ps4-live-share.elf (ou $PS4_OUT/ps4-live-share.elf)
set -euo pipefail
SDK=${PS4_PAYLOAD_SDK:?indique le dossier du SDK dans PS4_PAYLOAD_SDK}
export PS4_PAYLOAD_SDK=$SDK
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
EMITTER=$(dirname "$HERE")
OUT=${PS4_OUT:-$EMITTER/build/ps4}          # dossier de sortie (facultatif)
mkdir -p "$OUT/obj"

CFLAGS=(-std=c11 -O2 -Wall -Wextra -Wpedantic -Wshadow -Werror)
objs=()
for src in "$EMITTER"/src/*.c; do
  obj=$OUT/obj/$(basename "${src%.c}").o
  "$SDK/bin/orbis-clang" "${CFLAGS[@]}" -c "$src" -o "$obj"
  objs+=("$obj")
done

bash "$SDK/bin/orbis-ld" --sysroot="$SDK" -o "$OUT/ps4-live-share.elf" \
  -L"$SDK/target/lib" -L"$SDK/target/user/homebrew/lib" \
  -lc "${objs[@]}" "$SDK/target/lib/crt1.o" -lkernel_web -lSceLibcInternal -lSceNet

echo "construit : $OUT/ps4-live-share.elf"
