#!/bin/bash
# Roda tudo que deve passar antes de um commit: testes Python, teste dos módulos JS e lint.
# Uso (na raiz do repositório):  bash tools/verifica.sh
set -u
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ" || exit 1
falhou=0
rodar() {
  local nome="$1"; shift
  echo "== $nome"
  if "$@"; then echo "   ok"; else echo "   FALHOU"; falhou=1; fi
}
PY="${PYTHON:-/usr/bin/python3}"
RUFF="${RUFF:-$HOME/.local/bin/ruff}"
rodar "testes Python" "$PY" -m unittest discover -s tests
if command -v node >/dev/null 2>&1; then
  rodar "módulos JS" node tests/js/teste_modulos.mjs
else
  echo "== módulos JS: node ausente, pulado"; falhou=1
fi
if [ -x "$RUFF" ]; then
  rodar "lint" "$RUFF" check .
  rodar "formatação" "$RUFF" format --check .
else
  echo "== lint: ruff não encontrado em $RUFF"; falhou=1
fi
exit $falhou
