#!/usr/bin/env bash
# Rodar apenas na árvore descartável da CI, após guardar os artefatos originais.
set -euo pipefail
export LC_ALL=C V=1
cd build/p20-fontes/reconstruido
out="$PWD/../../p20-religacao"
mkdir "$out"
cd ffmpeg-build
files=(libavutil/libavutil.a ffmpeg.exe ffprobe.exe)
sha256sum "${files[@]}" > "$out/antes.sha256"
for prog in ffmpeg ffprobe; do
    cp "${prog}_g.exe.map" "$out/$prog.map"
    "./$prog.exe" -version > "$out/$prog-antes.txt" 2>&1
    if grep -q P20_LIBAVUTIL "$out/$prog-antes.txt"; then exit 1; fi
done
for lib in libgcc.a libgcc_eh.a libatomic.a libatomic.dll.a; do
    path=$(gcc -print-file-name="$lib")
    if [[ "$path" == "$lib" ]]; then continue; fi
    path=$(realpath "$(cygpath -u "$path")")
    pacman -Qo "$path" | tee -a "$out/origem.txt"
    sha256sum "$path" >> "$out/suporte.sha256"
done
src=../ffmpeg-7.1.5/libavutil/version.c
test "$(grep -c 'return LIBAVUTIL_VERSION_INT;' "$src")" = 1
sed -i '/^#include <assert.h>/a #include <stdio.h>
/return LIBAVUTIL_VERSION_INT;/i\    fputs("P20_LIBAVUTIL\\n", stderr);
' "$src"
make -j3 ffmpeg.exe ffprobe.exe > "$out/religacao.log" || { tail -30 "$out/religacao.log"; exit 1; }
sha256sum "${files[@]}" > "$out/depois.sha256"
for prog in ffmpeg ffprobe; do
    "./$prog.exe" -version > "$out/$prog-depois.txt" 2>&1
    grep -F P20_LIBAVUTIL "$out/$prog-depois.txt"
done
# Decodifica e recodifica o MP4 original. Confere a contagem com o novo FFprobe.
./ffmpeg.exe -v error -i teste.mp4 -an -c:v mpeg4 religado.mp4
frames=$(./ffprobe.exe -v error -count_frames -select_streams v:0 \
    -show_entries stream=nb_read_frames -of csv=p=0 religado.mp4 | tr -d '\r')
test "$frames" = 10
echo "P20 religação OK: $frames quadros"
