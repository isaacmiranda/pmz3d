"""LiDAR TOFSense: decodificação do quadro UART e classificação para o ciclo do lote.

Protocolo (do exemplo Raspberry Pi/UART do pacote TOF_Laser_Range_Sensor_demo):
quadro de 16 bytes, a 921600 baud
    byte 0      0x57 (cabeçalho)
    byte 1      0x00 (função)
    byte 2      ID do módulo
    bytes 3-6   tempo desde o power-on, ms, little-endian (uint32)
    bytes 7-9   distância, mm, little-endian (24 bits)
    byte 10     status: 1 válido, 0 inválido
    bytes 11-12 intensidade do sinal, little-endian (uint16)
    byte 13     precisão de repetibilidade, cm (sem efeito nos modelos C, D e Mini)
    byte 14     reservado
    byte 15     soma de verificação: soma dos bytes 0 a 14, módulo 256

A numeração dos bytes acima segue o exemplo em C e em Python do pacote; o decodificador
confere cabeçalho, função e soma antes de aceitar um quadro.

Este módulo não depende do hardware: `Decodificador` recebe bytes; `LidarTOFSense` usa
uma porta serial injetável (pyserial no Pi, dublê nos testes).
"""

from .ciclo import ALVO, FRONTEIRA, Evento
from .config import LIDAR_BAUD, LIDAR_PISO_MM, LIDAR_TOLERANCIA_MM

CABECALHO = 0x57
FUNCAO = 0x00
TAM_QUADRO = 16
PISO, ANIMAL, INVALIDO = "piso", "animal", "invalido"


class QuadroInvalido(ValueError):
    pass


def soma_verificacao(quadro):
    return sum(quadro[:15]) & 0xFF


def decodifica(quadro):
    """Converte 16 bytes em dict. Levanta QuadroInvalido se cabeçalho, função ou soma falharem."""
    if len(quadro) != TAM_QUADRO:
        raise QuadroInvalido(f"tamanho {len(quadro)}, esperado {TAM_QUADRO}")
    if quadro[0] != CABECALHO or quadro[1] != FUNCAO:
        raise QuadroInvalido("cabeçalho ou função inesperados")
    if soma_verificacao(quadro) != quadro[15]:
        raise QuadroInvalido("soma de verificação não confere")
    return {
        "id": quadro[2],
        "tempo_ms": int.from_bytes(quadro[3:7], "little"),
        "distancia_mm": int.from_bytes(quadro[7:10], "little"),
        "valido": quadro[10] == 1,
        "intensidade": int.from_bytes(quadro[11:13], "little"),
        "precisao_cm": quadro[13],
    }


class Decodificador:
    """Separa quadros num fluxo de bytes, ressincronizando depois de lixo na linha."""

    def __init__(self):
        self._buf = bytearray()
        self.descartados = 0  # quadros com cabeçalho certo mas soma errada

    def alimenta(self, dados):
        """Devolve a lista de quadros decodificados contidos em `dados` (com o que sobrou antes)."""
        self._buf.extend(dados)
        saida = []
        while True:
            i = self._buf.find(bytes([CABECALHO, FUNCAO]))
            if i < 0:
                # guarda só o último byte: ele pode ser o início de um cabeçalho
                self._buf = self._buf[-1:] if self._buf[-1:] == bytes([CABECALHO]) else bytearray()
                break
            if len(self._buf) - i < TAM_QUADRO:
                del self._buf[:i]
                break
            quadro = bytes(self._buf[i : i + TAM_QUADRO])
            del self._buf[: i + TAM_QUADRO]
            try:
                saida.append(decodifica(quadro))
            except QuadroInvalido:
                self.descartados += 1
        return saida


def classifica(quadro, piso_mm=LIDAR_PISO_MM, tolerancia_mm=LIDAR_TOLERANCIA_MM):
    """'piso' se o feixe bate no piso; 'animal' se algo está entre o sensor e o piso; senão 'invalido'."""
    if not quadro["valido"]:
        return INVALIDO
    d = quadro["distancia_mm"]
    if abs(d - piso_mm) <= tolerancia_mm:
        return PISO
    if 0 < d < piso_mm - tolerancia_mm:
        return ANIMAL
    return INVALIDO


class MapeadorLidar:
    """Converte a sequência de leituras em eventos do ciclo do lote.

    - leitura 'animal': ALVO (mantém a passagem aberta e a atividade recente);
    - transição de 'animal' para 'piso': FRONTEIRA (o piso voltou a aparecer entre animais);
    - leituras inválidas não mudam nada (podem ser só falha momentânea).
    """

    def __init__(self):
        self._anterior = None

    def processa(self, ts, quadro):
        c = classifica(quadro)
        eventos = []
        if c == ANIMAL:
            eventos.append(Evento(ts=ts, tipo=ALVO))
        elif c == PISO and self._anterior == ANIMAL:
            eventos.append(Evento(ts=ts, tipo=FRONTEIRA))
        if c != INVALIDO:
            self._anterior = c
        return eventos


class LidarTOFSense:
    """Lê quadros de uma porta serial já aberta (objeto com .read(n))."""

    def __init__(self, porta, decodificador=None):
        self.porta = porta
        self.dec = decodificador or Decodificador()

    @classmethod
    def abre(cls, dispositivo="/dev/ttyS0", baud=LIDAR_BAUD):
        import serial  # só no Pi

        return cls(serial.Serial(dispositivo, baud, timeout=0.05))

    def le_quadros(self, tamanho=64):
        return self.dec.alimenta(self.porta.read(tamanho))
