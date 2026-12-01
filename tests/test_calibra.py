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

    def test_ruido_espalhado_na_faixa_nao_atrapalha(self):
        fx, fy = 190.0, 255.0
        D = cena(159.0, 159.99, 74.36, fx, fy)
        rng = np.random.default_rng(1)
        ys = rng.integers(0, 180, 300)
        xs = rng.integers(0, 240, 300)
        D[ys, xs] = 159.0  # pixels isolados, inclusive na borda
        D[0, 5] = 159.0
        D[-1, 200] = 159.0
        r = C.analisa(D, 159.99, 74.36, 159.0)
        self.assertFalse(r["toca_a_borda"])
        self.assertAlmostEqual(r["fx_com_regua"], fx, delta=fx * 0.03)

    def test_area_selecionada_ignora_o_resto_da_cena(self):
        fx, fy = 190.0, 255.0
        D = cena(159.0, 42.0, 28.0, fx, fy)  # objeto pequeno, bem no centro
        # outra superfície à mesma distância, do lado de fora da área
        D[5:40, 5:40] = 159.0
        r = C.analisa(D, 42.0, 28.0, 159.0, area=(90, 60, 150, 120))
        self.assertAlmostEqual(r["fx_com_regua"], fx, delta=fx * 0.05)
        self.assertAlmostEqual(r["fy_com_regua"], fy, delta=fy * 0.05)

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

    def test_objeto_que_toca_a_borda_e_recusado(self):
        D = cena(159.0, 400.0, 74.36, 190.0, 255.0)  # maior que o campo de visão
        with self.assertRaisesRegex(ValueError, "borda"):
            C.analisa(D, 400.0, 74.36, 159.0)

    def test_regiao_nao_retangular_e_recusada(self):
        # um objeto em forma de L, com parte da área vazia
        E = np.full((180, 240), 2000.0)
        E[60:120, 80:120] = 159.0
        E[60:120, 120:160] = 2000.0
        E[100:120, 120:160] = 159.0
        with self.assertRaisesRegex(ValueError, "retângulo"):
            C.analisa(E, 159.99, 74.36, 159.0)

    def test_escala_incompativel_e_recusada(self):
        D = cena(159.0, 159.99, 74.36, 190.0, 255.0)
        # mesmo objeto, mas a distância informada está muito errada (10x)
        with self.assertRaisesRegex(ValueError, "incompatível|não encontrado|cm"):
            C.analisa(D, 159.99, 74.36, 1590.0)

    def test_objeto_ausente_levanta_erro(self):
        D = np.full((180, 240), 2000.0)
        with self.assertRaises(ValueError):
            C.analisa(D, 159.99, 74.36, 159.0)


if __name__ == "__main__":
    unittest.main()
