#!/bin/bash
# Mede cada caso com o motor como o aplicativo usa (hoje.tsv) e com o protótipo (novo.tsv).
# Uso, na pasta de onde os caminhos das frases valem: rodar.sh caminho/trechos caso...
programa=$1; shift
modelo=$(dirname "$(readlink -f "$0")")/../modelos/pt-br.vzf
um() {
  mapfile -t frases < <(python3 -c "import json,sys; print('\n'.join(json.load(open(sys.argv[1], encoding='utf-8'))['frases']))" "$3/caso.json" | grep .)
  "$1" "$2" "$3/amostras.wav" "$3/lista.txt" $5 "$3/montada.wav" "${frases[@]}" > "$3/$4.tsv"
}
export -f um
for caso in "$@"; do
  printf '%s\0' "$caso" hoje "--adaptar" "$caso" novo "--pausa-geral --adaptar-sons"
done | xargs -0 -P"$(nproc)" -n3 bash -c 'um "$0" "$1" "$2" "$3" "$4"' "$programa" "$modelo"
