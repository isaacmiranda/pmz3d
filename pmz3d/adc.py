"""Leitura da tensão da bateria pelo ADS1115 (I2C) e ligação com o monitor de energia.

Registrador de configuração montado para: conversão única, AIN0 contra GND, ±4,096 V,
128 amostras/s, comparador desligado. Valor 0xC383. Conversão lida no registrador 0x00
(16 bits com sinal, big-endian). A tensão da bateria = tensão no ADC × BATERIA_DIVISOR.

O barramento é injetável (smbus2.SMBus no Pi; um dublê nos testes).
"""

import time

from .config import ADS1115_ENDERECO, BATERIA_DIVISOR
from .energia import MonitorBateria

REG_CONVERSAO = 0x00
REG_CONFIG = 0x01
CONFIG_AIN0_4V096_128SPS = 0xC383
FSR_V = 4.096  # faixa de ±4,096 V
ESPERA_CONVERSAO_S = 0.01  # 1/128 s ≈ 7,8 ms; folga de 10 ms


class ADS1115:
    def __init__(self, bus, endereco=ADS1115_ENDERECO, espera=time.sleep):
        self.bus = bus
        self.endereco = endereco
        self._espera = espera

    def tensao_adc(self):
        hi, lo = CONFIG_AIN0_4V096_128SPS >> 8, CONFIG_AIN0_4V096_128SPS & 0xFF
        self.bus.write_i2c_block_data(self.endereco, REG_CONFIG, [hi, lo])
        self._espera(ESPERA_CONVERSAO_S)
        dados = self.bus.read_i2c_block_data(self.endereco, REG_CONVERSAO, 2)
        bruto = int.from_bytes(bytes(dados), "big", signed=True)
        return bruto * FSR_V / 32768


def tensao_bateria(adc, divisor=BATERIA_DIVISOR):
    return adc.tensao_adc() * divisor


class LeitorBateria:
    """Lê a tensão, alimenta o MonitorBateria e diz se as capturas devem ser suspensas."""

    def __init__(self, adc, monitor=None, divisor=BATERIA_DIVISOR, relogio=time.monotonic):
        self.adc = adc
        self.monitor = monitor or MonitorBateria()
        self.divisor = divisor
        self.relogio = relogio
        self.ultima_v = None

    def passo(self):
        """Uma leitura. Devolve (tensão, deve_desligar)."""
        v = tensao_bateria(self.adc, self.divisor)
        self.ultima_v = v
        return v, self.monitor.leitura(self.relogio(), v)
