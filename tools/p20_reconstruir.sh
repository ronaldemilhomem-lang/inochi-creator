#!/usr/bin/env bash
# Reconstrução local a partir do pacote de fontes da P20.
set -euo pipefail
cd "$(dirname "$0")"
test "${MSYSTEM:-}" = UCRT64 || { echo 'Abra o terminal MSYS2 UCRT64.' >&2; exit 1; }
sha256sum -c entradas.sha256
mkdir reconstruido
tar -xf ffmpeg-7.1.5.tar.xz -C reconstruido
export LC_ALL=C V=1
bash build_ffmpeg.sh reconstruido/ffmpeg-7.1.5 reconstruido/ffmpeg-build \
    > reconstruido/compilacao.log || { tail -50 reconstruido/compilacao.log >&2; exit 1; }
