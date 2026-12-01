#!/bin/bash
# Prepara um Raspberry Pi recém-formatado para o visualizador ToF do PMZ3D.
#
# Uso (no próprio Pi, como usuário com sudo):
#   PMZ3D_REPO=https://github.com/isaacmiranda/pmz3d.git bash provisionar.sh
# Sem PMZ3D_REPO, a pasta ~/pmz3d precisa existir antes (copiada à mão ou por scp).
#
# O script é repetível: rodar de novo não duplica a linha do cron.
set -euo pipefail

PASTA="$HOME/pmz3d"
SAIDA="$HOME/tof_capturas"
REPO="${PMZ3D_REPO:-}"

echo "1/5 pacotes do sistema (python3-opencv, python3-numpy)"
sudo apt-get update
sudo apt-get install -y python3-opencv python3-numpy git

echo "2/5 driver da câmera ArducamDepthCamera"
sudo /usr/bin/python3 -m pip install --no-deps ArducamDepthCamera --break-system-packages

echo "3/5 código do projeto"
if [ ! -d "$PASTA" ]; then
  if [ -n "$REPO" ]; then
    git clone "$REPO" "$PASTA"
  else
    echo "a pasta $PASTA não existe e PMZ3D_REPO não foi informado" >&2
    exit 1
  fi
fi
chmod +x "$PASTA/deploy/iniciar.sh"

echo "4/5 pasta das passagens: $SAIDA"
mkdir -p "$SAIDA"

echo "5/5 inicialização automática (cron @reboot)"
LINHA="@reboot $PASTA/deploy/iniciar.sh"
{
  crontab -l 2>/dev/null | grep -vF "$PASTA/deploy/iniciar.sh" || true
  echo "$LINHA"
} | crontab -

echo
echo "pronto. Confira as dependências com:"
echo "  /usr/bin/python3 -c 'import cv2, numpy, ArducamDepthCamera; print(\"ok\")'"
echo "O servidor sobe no próximo reinício, ou agora com: $PASTA/deploy/iniciar.sh &"
