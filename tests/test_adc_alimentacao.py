"""Testes do ADS1115 (bateria), do diagnóstico de alimentação e das quedas da câmera.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.adc import ADS1115, LeitorBateria  # noqa: E402
from pmz3d.operacao import (  # noqa: E402
    alerta_alimentacao,
    alertas,
    decodifica_throttled,
)


class FakeBus:
    def __init__(self, bruto):
        self.bruto = bruto
        self.escritas = []

    def write_i2c_block_data(self, end, reg, dados):
        self.escritas.append((end, reg, list(dados)))

    def read_i2c_block_data(self, end, reg, n):
        v = self.bruto & 0xFFFF
        return [v >> 8, v & 0xFF]


def adc_com(volts_no_adc):
    """Monta o valor bruto do ADS1115 para uma tensão de entrada (4,096 V de fundo de escala)."""
    bruto = round(volts_no_adc * 32768 / 4.096)
    return ADS1115(FakeBus(bruto), espera=lambda s: None)


class ADS1115Test(unittest.TestCase):
    def test_configuracao_escrita_no_registrador_1(self):
        adc = adc_com(1.0)
        adc.tensao_adc()
        self.assertEqual(adc.bus.escritas[0], (0x48, 0x01, [0xC3, 0x83]))

    def test_converte_tensao(self):
        self.assertAlmostEqual(adc_com(3.0).tensao_adc(), 3.0, places=3)

    def test_valor_negativo_com_sinal(self):
        adc = ADS1115(FakeBus(-1000 & 0xFFFF), espera=lambda s: None)
        self.assertLess(adc.tensao_adc(), 0)


class LeitorBateriaTest(unittest.TestCase):
    def test_bateria_12v_com_divisor_4(self):
        # 12 V na bateria -> 3,0 V no ADC com divisor 4
        leitor = LeitorBateria(adc_com(3.0), divisor=4.0, relogio=lambda: 0.0)
        v, desliga = leitor.passo()
        self.assertAlmostEqual(v, 12.0, places=2)
        self.assertFalse(desliga)

    def test_subtensao_prolongada_pede_desligar(self):
        t = [0.0]
        leitor = LeitorBateria(adc_com(2.6), divisor=4.0, relogio=lambda: t[0])  # 10,4 V
        leitor.passo()
        t[0] = 61.0
        v, desliga = leitor.passo()
        self.assertTrue(desliga)
        self.assertAlmostEqual(v, 10.4, places=2)


class DiagnosticoTest(unittest.TestCase):
    def test_decodifica_bits_do_vcgencmd(self):
        e = decodifica_throttled(0x50005)
        self.assertTrue(e["subtensao_agora"])
        self.assertTrue(e["limitado_agora"])
        self.assertTrue(e["subtensao_ja_ocorreu"])
        self.assertTrue(e["limitado_ja_ocorreu"])
        self.assertEqual(e["bruto"], "0x50005")

    def test_sem_problema(self):
        e = decodifica_throttled(0)
        self.assertIsNone(alerta_alimentacao(e))
        self.assertIsNone(alerta_alimentacao(None))

    def test_alerta_de_subtensao_agora_e_historico(self):
        self.assertIn("agora", alerta_alimentacao(decodifica_throttled(0x1)))
        self.assertIn("desde o último boot", alerta_alimentacao(decodifica_throttled(0x10000)))

    def test_queda_aparece_nos_alertas(self):
        disco = {"livre_pct": 50, "livre_gb": 10}
        avisos = alertas(
            disco,
            {"temperatura_c": 40},
            queda={"hora": "18:01:02", "codigo": -9},
            alimentacao=decodifica_throttled(0x10000),
        )
        texto = " ".join(avisos)
        self.assertIn("câmera caiu às 18:01:02", texto)
        self.assertIn("subtensão recente", texto)


if __name__ == "__main__":
    unittest.main()
