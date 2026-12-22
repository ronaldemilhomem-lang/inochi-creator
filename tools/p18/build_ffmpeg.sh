#!/bin/bash
# Build the FFmpeg 7.1.5 pilot profile from an extracted upstream source archive.
set -euo pipefail
if [[ "$#" != 2 ]]; then
    echo "Usage: bash tools/p18/build_ffmpeg.sh /path/to/ffmpeg-7.1.5 /path/to/build-dir" >&2
    exit 2
fi
source_dir="$(cd "$1" && pwd)"
mkdir -p "$2"
cd "$2"
"$source_dir/configure" \
    --disable-autodetect --disable-everything --disable-gpl --disable-nonfree \
    --disable-version3 --disable-doc --disable-debug --disable-ffplay \
    --enable-protocol=file,pipe \
    --enable-demuxer=rawvideo,wav,mov,gif,image2,png_pipe \
    --enable-muxer=mp4,gif,image2,rawvideo,null \
    --enable-decoder=rawvideo,pcm_s16le,aac,mpeg4,gif,png \
    --enable-encoder=mpeg4,aac,gif,png,rawvideo,wrapped_avframe \
    --enable-parser=aac,mpeg4video,gif \
    --enable-filter=scale,format,aformat,aresample,palettegen,paletteuse,null,anull,trim,atrim \
    --enable-swscale --enable-swresample --enable-zlib
case "$(uname -s)" in
    MINGW*|MSYS*|UCRT*) make -j"${P18_BUILD_JOBS:-3}" ffmpeg.exe ffprobe.exe ;;
    *) make -j"${P18_BUILD_JOBS:-3}" ffmpeg ffprobe ;;
esac
