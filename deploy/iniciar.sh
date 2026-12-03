#!/bin/bash
# Mantém o visualizador ToF no ar: reinicia o servidor se ele sair.
# Usado pelo crontab do usuário (@reboot). Não precisa de root.
#   crontab -e  ->  @reboot /home/pi/pmz3d/deploy/iniciar.sh
PASTA="$HOME/pmz3d"
SAIDA="${PMZ3D_OUT:-auto}"  # auto: SSD USB se montado, senão ~/tof_capturas
LOG="$PASTA/servidor.log"
cd "$PASTA" || exit 1
while true; do
  "$PASTA/deploy/rotaciona_log.sh" "$LOG"
  echo "$(date -Iseconds) iniciando servidor" >> "$LOG"
  /usr/bin/python3 server.py --range 4000 --out "$SAIDA" >> "$LOG" 2>&1
  echo "$(date -Iseconds) servidor saiu (código $?), reiniciando em 5 s" >> "$LOG"
  sleep 5
done
