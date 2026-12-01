#!/bin/bash
# Teste de fumaça Linux (A04): inicia o editor sob Xvfb com OpenGL por software
# (Mesa llvmpipe), aguarda, captura a tela e informa se o processo seguia ativo.
# Não substitui validação em GPU real nem os casos de abrir/salvar/exportar (A06).
#
# Uso: tools/smoke_linux_xvfb.sh BINARIO PREFIXO_SAIDA [SEGUNDOS] [--sem-dbus]
#   Requer: Xvfb, ImageMagick (import), dbus-run-session (exceto com --sem-dbus).
#   Usa um HOME temporário isolado; não lê nem grava configurações do usuário.
set -u
BIN=$(realpath "$1"); OUT=$2; WAIT=${3:-20}; MODE=${4:-}
WORK=$(mktemp -d)
mkdir -p "$WORK/home/.local/state" "$WORK/home/.config"
export HOME="$WORK/home" XDG_CONFIG_HOME="$WORK/home/.config" XDG_STATE_HOME="$WORK/home/.local/state"
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
DISPLAY_NUM=:$((90 + RANDOM % 9))
Xvfb "$DISPLAY_NUM" -screen 0 1600x900x24 >/dev/null 2>&1 & XPID=$!
sleep 2
if [ "$MODE" = "--sem-dbus" ]; then
  DISPLAY=$DISPLAY_NUM DBUS_SESSION_BUS_ADDRESS= timeout $((WAIT + 5)) "$BIN" > "$OUT.stdout.log" 2>&1 & APID=$!
else
  DISPLAY=$DISPLAY_NUM timeout $((WAIT + 5)) dbus-run-session -- "$BIN" > "$OUT.stdout.log" 2>&1 & APID=$!
fi
sleep "$WAIT"
if kill -0 $APID 2>/dev/null; then STATE="running_after_${WAIT}s"; else wait $APID; STATE="exited_code_$?"; fi
DISPLAY=$DISPLAY_NUM import -window root "$OUT.png" 2>/dev/null
kill $APID 2>/dev/null; wait $APID 2>/dev/null
kill $XPID 2>/dev/null; wait $XPID 2>/dev/null
find "$WORK/home/.local/state" -name '*crashdump*' -exec cp {} "$OUT.crashdump.txt" \;
rm -rf "$WORK"
echo "{\"binary_sha256\": \"$(sha256sum "$BIN" | cut -d' ' -f1)\", \"state\": \"$STATE\", \"crashdump\": $([ -f "$OUT.crashdump.txt" ] && echo true || echo false)}"
