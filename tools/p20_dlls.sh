# Executado em build/ pelo MSYS2 UCRT64.
set -euo pipefail
export LC_ALL=C
mkdir p20-media
collect() {
    local dll="/ucrt64/bin/$1" pkg="mingw-w64-ucrt-x86_64-$2"
    local notice="/ucrt64/share/licenses/$2/$3"
    for file in "$dll" "$notice"; do
        test -s "$file"
        test "$(pacman -Qqo "$file")" = "$pkg"
    done
    pacman -Qi "$pkg" > "p20-media/$2-pacman.txt"
    cp "$notice" "p20-media/$2-$3.txt"
    printf '%s\t%s\t%s\t%s\n' "$1" "$(pacman -Q "$pkg")" \
        "$(sha256sum "$dll" | cut -d' ' -f1)" "$(sha256sum "$notice" | cut -d' ' -f1)"
}
{
    collect libwinpthread-1.dll libwinpthread COPYING
    collect libz-1.dll zlib LICENSE
} > p20-dlls.tsv
cat p20-dlls.tsv
