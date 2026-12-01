"""Eventos simulados do campo (radar, LiDAR e RFID), para testar o ciclo sem sensores.

Cada cenário é uma lista de (instante em s, Evento). `executa` alimenta um ControladorLote
com os eventos e os ticks de tempo, como o servidor faria com os sensores reais.
"""

from .ciclo import ALVO, FRONTEIRA, LEITURA, Evento

CENARIOS = {
    # animal sem brinco RFID, uma passagem, fecha pelo tempo de saída
    "sem_rfid": [(0, Evento(0, ALVO)), (1, Evento(1, ALVO)), (2, Evento(2, ALVO))],
    # dois animais sem brinco, separados pelo piso visível entre eles
    "dois_sem_rfid_com_fronteira": [
        (0, Evento(0, ALVO)),
        (2, Evento(2, ALVO)),
        (4, Evento(4, FRONTEIRA)),
        (6, Evento(6, ALVO)),
        (8, Evento(8, ALVO)),
        (9, Evento(9, FRONTEIRA)),
    ],
    # dois animais sem brinco sem piso visível: o tempo de saída separa as passagens
    "dois_sem_rfid_sem_fronteira": [
        (0, Evento(0, ALVO)),
        (2, Evento(2, ALVO)),
        (10, Evento(10, ALVO)),
        (12, Evento(12, ALVO)),
    ],
    # animal com brinco: leitura dentro da passagem e um segundo EPC na fila
    "rfid_com_fila": [
        (0, Evento(0, ALVO)),
        (1, Evento(1, LEITURA, "A")),
        (2, Evento(2, LEITURA, "B")),
        (3, Evento(3, FRONTEIRA)),
    ],
    # leitura sem radar nem LiDAR: abre a passagem; a repetição logo depois é ignorada
    "so_rfid": [(0, Evento(0, LEITURA, "A")), (2, Evento(2, LEITURA, "A"))],
}


def executa(controlador, cenario, fim_s=None):
    """Roda os eventos em ordem, com os ticks de tempo entre eles, e fecha no fim."""
    eventos = sorted(cenario, key=lambda t: t[0])
    for instante, ev in eventos:
        controlador.tick(instante)
        controlador.processa(ev)
    fim = fim_s if fim_s is not None else (eventos[-1][0] if eventos else 0) + 60
    controlador.tick(fim)
    controlador.encerra()
    return controlador
