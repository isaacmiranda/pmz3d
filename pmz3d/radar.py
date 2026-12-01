"""Radar HLK-LD2450: decodificação do relatório de alvos e comandos de configuração.

Relatório (modo básico), 30 bytes, a 256000 baud:
    bytes 0-3    cabeçalho AA FF 03 00
    bytes 4-27   três alvos de 8 bytes cada: x, y, velocidade, resolução de distância
    bytes 28-29  fim 55 CC

Cada coordenada e velocidade é int16 little-endian em magnitude com sinal: o bit 15 ligado
significa positivo, desligado significa negativo; os 15 bits de baixo são o módulo.
Um alvo sem detecção vem com zeros.

Nota: a biblioteca csRon/HLK-LD2450 converte o bit de sinal ao contrário. Esta implementação
segue a convenção descrita pelos guias de protocolo (bit 15 = positivo). Confirmar com um
alvo conhecido à frente do sensor antes de usar em campo.

Comandos: quadro FD FC FB FA, comprimento (2 bytes), palavra de comando (2), valor,
fim 04 03 02 01.
"""

from .ciclo import ALVO, Evento
from .config import RADAR_ALCANCE_MM, RADAR_CORREDOR_MEIA_LARGURA_MM

CABECALHO = bytes.fromhex("AA FF 03 00")
FIM = bytes.fromhex("55 CC")
TAM_RELATORIO = 30
CMD_INICIO = bytes.fromhex("FD FC FB FA")
CMD_FIM = bytes.fromhex("04 03 02 01")


def _magnitude_com_sinal(bruto):
    modulo = bruto & 0x7FFF
    return modulo if bruto & 0x8000 else -modulo


def decodifica_relatorio(quadro):
    """Lista de alvos (dict) de um relatório de 30 bytes. Alvos vazios saem como ativo=False."""
    if len(quadro) != TAM_RELATORIO or quadro[:4] != CABECALHO or quadro[28:30] != FIM:
        raise ValueError("relatório inválido")
    alvos = []
    for i in range(3):
        b = quadro[4 + 8 * i : 12 + 8 * i]
        x = _magnitude_com_sinal(int.from_bytes(b[0:2], "little"))
        y = _magnitude_com_sinal(int.from_bytes(b[2:4], "little"))
        v = _magnitude_com_sinal(int.from_bytes(b[4:6], "little"))
        res = int.from_bytes(b[6:8], "little")
        ativo = not (x == 0 and y == 0 and res == 0)
        alvos.append(
            {"x_mm": x, "y_mm": y, "velocidade_cm_s": v, "resolucao_mm": res, "ativo": ativo}
        )
    return alvos


class DecodificadorRadar:
    """Separa relatórios de 30 bytes num fluxo, ressincronizando pelo cabeçalho."""

    def __init__(self):
        self._buf = bytearray()
        self.descartados = 0

    def alimenta(self, dados):
        self._buf.extend(dados)
        saida = []
        while True:
            i = self._buf.find(CABECALHO)
            if i < 0:
                self._buf = self._buf[-3:] if len(self._buf) >= 3 else self._buf
                break
            if len(self._buf) - i < TAM_RELATORIO:
                del self._buf[:i]
                break
            quadro = bytes(self._buf[i : i + TAM_RELATORIO])
            del self._buf[: i + TAM_RELATORIO]
            try:
                saida.append(decodifica_relatorio(quadro))
            except ValueError:
                self.descartados += 1
        return saida


def no_corredor(alvo, meia_largura_mm=RADAR_CORREDOR_MEIA_LARGURA_MM, alcance_mm=RADAR_ALCANCE_MM):
    """Alvo ativo dentro da faixa do corredor e do alcance do sensor (y positivo, à frente)."""
    return alvo["ativo"] and abs(alvo["x_mm"]) <= meia_largura_mm and 0 < alvo["y_mm"] <= alcance_mm


class MapeadorRadar:
    """Um evento ALVO por relatório que tem algum alvo no corredor."""

    def processa(self, ts, alvos):
        if any(no_corredor(a) for a in alvos):
            return [Evento(ts=ts, tipo=ALVO)]
        return []


# ---------- comandos de configuração ----------


def monta_comando(palavra, valor=b""):
    comprimento = (len(palavra) + len(valor)).to_bytes(
        2, "little"
    )  # não conta os 2 bytes do próprio campo
    return CMD_INICIO + comprimento + palavra + valor + CMD_FIM


COMANDO_ENTRA_CONFIG = monta_comando(bytes.fromhex("FF 00"), bytes.fromhex("01 00"))
COMANDO_SAI_CONFIG = monta_comando(bytes.fromhex("FE 00"))
COMANDO_MULTI_ALVO = monta_comando(bytes.fromhex("90 00"))
COMANDO_VERSAO = monta_comando(bytes.fromhex("A0 00"))
BAUDS = [9600, 19200, 38400, 57600, 115200, 230400, 256000, 460800]


def comando_baud(baud):
    if baud not in BAUDS:
        raise ValueError(f"baud inválido: {baud}")
    return monta_comando(bytes.fromhex("A1 00"), BAUDS.index(baud).to_bytes(2, "little"))


class RadarLD2450:
    """Leitura do radar por porta serial injetável (pyserial no Pi, dublê nos testes)."""

    def __init__(self, porta, decodificador=None):
        self.porta = porta
        self.dec = decodificador or DecodificadorRadar()

    def le_relatorios(self, tamanho=256):
        return self.dec.alimenta(self.porta.read(tamanho))

    def envia(self, comando):
        self.porta.write(comando)
