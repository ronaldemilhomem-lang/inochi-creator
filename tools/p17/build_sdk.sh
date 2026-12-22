#!/bin/bash
# Build the Linux fixture reader with the SDK pinned in the P17 report.
set -euo pipefail
if [[ "$#" != 2 ]]; then
    echo "Usage: bash tools/p17/build_sdk.sh /path/to/psd_sdk /path/to/sdk_adapter" >&2
    exit 2
fi
sdk_src="$1/src/Psd"
sources=()
for source in "$sdk_src"/*.cpp; do
    case "${source##*/}" in
        PsdNativeFile.cpp) ;;
        *) sources+=("$source") ;;
    esac
done
c++ -std=c++14 -O2 -DNDEBUG -pthread -I"$sdk_src" \
    "$(dirname "$0")/sdk_adapter.cpp" "${sources[@]}" -lrt -o "$2"
