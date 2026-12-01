"""Cálculos de energia (documento de ideia, 8.7). Funções puras, sem hardware.

Os valores vêm de pmz3d.config; o balanço de 8.7 é reproduzido para conferência.
"""

from .config import BATERIA_CORTE_S, BATERIA_CORTE_V


class MonitorBateria:
    """Decide quando suspender as capturas por tensão baixa prolongada.

    Alimente com (ts, tensao_v) a cada leitura do ADC. `deve_desligar` vira True
    depois de BATERIA_CORTE_S seguidos abaixo de BATERIA_CORTE_V; uma leitura acima
    zera a contagem.
    """

    def __init__(self, corte_v=BATERIA_CORTE_V, corte_s=BATERIA_CORTE_S):
        self.corte_v = corte_v
        self.corte_s = corte_s
        self._abaixo_desde = None
        self.deve_desligar = False

    def leitura(self, ts, tensao_v):
        if tensao_v >= self.corte_v:
            self._abaixo_desde = None
            return self.deve_desligar
        if self._abaixo_desde is None:
            self._abaixo_desde = ts
        if ts - self._abaixo_desde >= self.corte_s:
            self.deve_desligar = True
        return self.deve_desligar


def autonomia_h(capacidade_wh, consumo_w, profundidade_descarga=0.5):
    """Horas até a descarga útil. Ex.: VRLA 84 Wh a 50% e 3,6 W -> ~11,7 h (8.7: ~10 h)."""
    if consumo_w <= 0:
        raise ValueError("consumo deve ser positivo")
    return capacidade_wh * profundidade_descarga / consumo_w


def balanco_diario_wh(potencia_painel_w, horas_sol_equivalentes=3.8):
    """Energia média por dia (Wh) do painel. 10 W a ~3,8 h equivale a ~38 Wh (8.7)."""
    return potencia_painel_w * horas_sol_equivalentes


def consumo_diario_wh(consumo_w, horas=24.0):
    return consumo_w * horas
