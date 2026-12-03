"""Monitor de bateria em segundo plano (documento de ideia, 8.7).

Lê a tensão a cada BATERIA_INTERVALO_S. Quando o monitor de energia pede o desligamento
(tensão abaixo do corte por tempo prolongado), chama `acao`: suspende a câmera e fecha as
gravações. Desligar o Raspberry é opcional (BATERIA_DESLIGA_SO) e fica desligado por padrão.
"""

import subprocess

from .config import BATERIA_DESLIGA_SO, BATERIA_INTERVALO_S


def monitora(leitor, acao, parar, intervalo_s=BATERIA_INTERVALO_S, log=print):
    """Laço de leitura. Termina quando `parar` (threading.Event) for ligado ou após a ação."""
    while not parar.is_set():
        try:
            v, desliga = leitor.passo()
        except OSError as e:  # falha do barramento I2C: registra e tenta de novo
            log("bateria: leitura falhou:", e, flush=True)
            parar.wait(intervalo_s)
            continue
        if desliga:
            log(f"bateria baixa ({v:.1f} V por tempo prolongado): suspendendo capturas", flush=True)
            acao()
            return v
        parar.wait(intervalo_s)
    return None


def desliga_sistema():
    """Desliga o Raspberry, se a opção estiver ligada. Requer sudo sem senha para shutdown."""
    if BATERIA_DESLIGA_SO:
        subprocess.run(["sudo", "-n", "shutdown", "-h", "now"], check=False)
