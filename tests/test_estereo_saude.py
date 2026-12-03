"""Testes da captura estéreo GXIVISION (separação e defasagem) e da saúde dos sensores.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.estereo import CapturaEstereo, defasagem_ok, separa_lentes  # noqa: E402
from pmz3d.saude import Saude  # noqa: E402


class FakeCaptura:
    def __init__(self, quadros):
        self.quadros = list(quadros)
        self.liberada = False

    def read(self):
        if not self.quadros:
            return False, None
        return True, self.quadros.pop(0)

    def release(self):
        self.liberada = True


class EstereoTest(unittest.TestCase):
    def test_separa_as_duas_metades(self):
        quadro = np.zeros((720, 2560, 3), dtype=np.uint8)
        quadro[:, :1280] = 10
        quadro[:, 1280:] = 200
        esq, dir_ = separa_lentes(quadro)
        self.assertEqual(esq.shape, (720, 1280, 3))
        self.assertEqual((esq.max(), dir_.min()), (10, 200))

    def test_recusa_tamanho_errado(self):
        with self.assertRaises(ValueError):
            separa_lentes(np.zeros((480, 640, 3), dtype=np.uint8))

    def test_defasagem_dentro_e_fora_do_limite(self):
        self.assertTrue(defasagem_ok(1.000, 1.015))  # 15 ms
        self.assertFalse(defasagem_ok(1.000, 1.030))  # 30 ms > 20 ms (A-7)

    def test_le_par_com_instante(self):
        quadro = np.zeros((720, 2560, 3), dtype=np.uint8)
        cap = CapturaEstereo(FakeCaptura([quadro]), relogio=lambda: 42.0)
        ts, esq, dir_ = cap.le()
        self.assertEqual(ts, 42.0)
        self.assertEqual(esq.shape[1], 1280)
        self.assertIsNone(cap.le())

    def test_fecha_libera_a_captura(self):
        fake = FakeCaptura([])
        CapturaEstereo(fake, relogio=lambda: 0).fecha()
        self.assertTrue(fake.liberada)


class SaudeTest(unittest.TestCase):
    def test_sensor_que_nunca_respondeu_alerta_apos_o_prazo(self):
        s = Saude(["lidar", "radar"], inicio=0.0, limite_s=10)
        self.assertEqual(s.avisos(5), [])
        self.assertEqual(
            s.avisos(11),
            [
                "sensor lidar não enviou dados desde a ligação",
                "sensor radar não enviou dados desde a ligação",
            ],
        )

    def test_sensor_que_parou_alerta_com_o_tempo_sem_dados(self):
        s = Saude(["lidar"], inicio=0.0, limite_s=10)
        s.marca("lidar", 1.0)
        self.assertEqual(s.avisos(5), [])
        self.assertEqual(s.avisos(20), ["sensor lidar sem dados há 19 s"])

    def test_sensor_que_responde_some_do_alerta(self):
        s = Saude(["rfid"], inicio=0.0, limite_s=10)
        s.marca("rfid", 15.0)
        self.assertEqual(s.avisos(20), [])


if __name__ == "__main__":
    unittest.main()
