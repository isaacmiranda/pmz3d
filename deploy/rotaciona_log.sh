#!/bin/bash
# Gira um arquivo de log: se passar do limite, vira ARQUIVO.1 (substitui o anterior).
# Uso: rotaciona_log.sh ARQUIVO [LIMITE_EM_BYTES]   (padrão: 5 MiB)
set -euo pipefail
LOG="${1:?uso: rotaciona_log.sh ARQUIVO [LIMITE_EM_BYTES]}"
LIMITE="${2:-5242880}"
[ -f "$LOG" ] || exit 0
tamanho=$(stat -c %s "$LOG")
if [ "$tamanho" -gt "$LIMITE" ]; then
  mv -f "$LOG" "$LOG.1"
fi
