#!/bin/bash
# Publica a versão local no Raspberry e reinicia o servidor. Não interrompe gravação em curso.
#
# Uso (no PC, na raiz do repositório):
#   PMZ3D_PI=pi@192.168.0.16 PMZ3D_KEY=~/.ssh/id_ed25519_pmz3d_pi bash deploy/atualizar.sh
# Opções: --forcar  reinicia mesmo com gravação em curso (perde a passagem atual)
#         PMZ3D_PULA_VERIFICA=1  não roda tools/verifica.sh antes (uso em ensaios)
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
PI="${PMZ3D_PI:?defina PMZ3D_PI=usuario@endereco}"
CHAVE="${PMZ3D_KEY:-}"
SSH="${PMZ3D_SSH:-ssh}"
SCP="${PMZ3D_SCP:-scp}"
FORCAR=0
[ "${1:-}" = "--forcar" ] && FORCAR=1

OPC=(-o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=10)
[ -n "$CHAVE" ] && OPC+=(-i "$CHAVE")

echo "1/5 verificação local"
if [ "${PMZ3D_PULA_VERIFICA:-0}" != "1" ]; then
  bash "$RAIZ/tools/verifica.sh"
fi

echo "2/5 gravação em curso?"
estado="$("$SSH" "${OPC[@]}" "$PI" 'curl -s -m 5 http://127.0.0.1:8000/api/status' || true)"
if printf '%s' "$estado" | grep -q '"gravando": null'; then
  echo "   não há gravação"
elif [ -z "$estado" ]; then
  echo "   servidor não respondeu: segue sem checar gravação"
elif [ "$FORCAR" = "1" ]; then
  echo "   há gravação em curso; --forcar informado"
else
  echo "   há gravação em curso: abortado (use --forcar para reiniciar mesmo assim)" >&2
  exit 3
fi

echo "3/5 parando o servidor"
"$SSH" "${OPC[@]}" "$PI" 'kill $(pgrep -f "^/bin/bash .*deploy/iniciar.sh") 2>/dev/null || true; kill $(pgrep -f "^/usr/bin/python3 server.py") 2>/dev/null || true; sleep 2'

echo "4/5 copiando arquivos"
cd "$RAIZ"
"$SCP" "${OPC[@]}" -r pmz3d server.py index.html static deploy "$PI:pmz3d/"

echo "5/5 reiniciando o supervisor"
timeout 30 "$SSH" -n "${OPC[@]}" "$PI" 'cd ~/pmz3d && chmod +x deploy/*.sh && setsid nohup ./deploy/iniciar.sh </dev/null >/dev/null 2>&1 &' || true
sleep 5
"$SSH" "${OPC[@]}" "$PI" 'curl -s -m 5 http://127.0.0.1:8000/api/status | grep -o "\"camera\": {[^}]*}" || echo "servidor ainda subindo: confira o log ~/pmz3d/servidor.log"'
echo "pronto"
