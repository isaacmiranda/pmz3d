"""Testes da análise de calibração com objeto de tamanho conhecido (sem câmera).

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import calibra_objeto as C  # noqa: E402


def cena(Z, W, H, fx, fy, shape=(180, 240), fundo=2000.0):
    """Renderiza um retângulo plano de W x H mm a Z mm, perpendicular à lente (pinhole)."""
    h, w = shape
    D = np.full((h, w), fundo, np.float64)
    cx, cy = (w - 1) / 2, (h - 1) / 2
    x_mm = W / 2
    y_mm = H / 2
    xs = np.arange(w)
    ys = np.arange(h)
    u_ok = np.abs((xs - cx) * Z / fx) <= x_mm
    v_ok = np.abs((ys - cy) * Z / fy) <= y_mm
    D[np.ix_(v_ok, u_ok)] = Z
    return D


class TestCalibra(unittest.TestCase):
    def test_recupera_focal_e_unidade_em_cena_ideal(self):
        fx, fy = 190.0, 255.0
        D = cena(159.0, 159.99, 74.36, fx, fy)
        r = C.analisa(D, 159.99, 74.36, 159.0)
        self.assertAlmostEqual(r["unidade_relativa"], 1.0, delta=0.01)
        self.assertAlmostEqual(r["fx_com_regua"], fx, delta=fx * 0.03)
        self.assertAlmostEqual(r["fy_com_regua"], fy, delta=fy * 0.03)
        self.assertFalse(r["toca_a_borda"])

    def test_unidade_em_cm_e_apontada(self):
        D = cena(159.0, 159.99, 74.36, 190.0, 255.0) * 0.1  # leitura em cm
        with self.assertRaisesRegex(ValueError, "cm"):
            C.analisa(D, 159.99, 74.36, 159.0)

    def test_razao_fx_fy_independe_da_distancia(self):
        fx, fy = 190.0, 255.0
        for Z in (150.0, 159.0, 170.0):
            D = cena(Z, 159.99, 74.36, fx, fy)
            r = C.analisa(D, 159.99, 74.36, Z)
            self.assertAlmostEqual(r["razao_fx_fy"], fx / fy, delta=0.03)

    def test_objeto_que_toca_a_borda_avisa(self):
        D = cena(159.0, 400.0, 74.36, 190.0, 255.0)  # maior que o campo de visão
        r = C.analisa(D, 400.0, 74.36, 159.0)
        self.assertTrue(r["toca_a_borda"])

    def test_objeto_ausente_levanta_erro(self):
        D = np.full((180, 240), 2000.0)
        with self.assertRaises(ValueError):
            C.analisa(D, 159.99, 74.36, 159.0)


if __name__ == "__main__":
    unittest.main()
