"""Testes da calibração estéreo: detecção de cantos e calibração num tabuleiro sintético.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

import cv2
import numpy as np

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tools"))

import calibra_estereo as cal  # noqa: E402

from pmz3d.config import TABULEIRO_CANTOS  # noqa: E402


def tabuleiro(w=1280, h=720, cols=TABULEIRO_CANTOS[0] + 1, lins=TABULEIRO_CANTOS[1] + 1, quad=60):
    """Tabuleiro de quadrados pretos e brancos centralizado, em escala de cinza."""
    img = np.full((h, w), 255, np.uint8)
    x0 = (w - cols * quad) // 2
    y0 = (h - lins * quad) // 2
    for i in range(cols):
        for j in range(lins):
            if (i + j) % 2 == 0:
                img[y0 + j * quad : y0 + (j + 1) * quad, x0 + i * quad : x0 + (i + 1) * quad] = 0
    return img


def inclinado(img, fator, desloc):
    h, w = img.shape
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[desloc, 0], [w - desloc, fator * 30], [w, h], [0, h - fator * 20]])
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), (w, h))


class CalibraTest(unittest.TestCase):
    def test_encontra_cantos_no_tabuleiro_sintetico(self):
        cantos = cal.encontra_cantos(tabuleiro())
        self.assertIsNotNone(cantos)
        self.assertEqual(len(cantos), TABULEIRO_CANTOS[0] * TABULEIRO_CANTOS[1])

    def test_nao_encontra_cantos_em_imagem_lisa(self):
        self.assertIsNone(cal.encontra_cantos(np.full((720, 1280), 128, np.uint8)))

    def test_calibra_com_poucos_pares_recusa(self):
        with self.assertRaises(ValueError):
            cal.calibra([(tabuleiro(), tabuleiro())], (1280, 720))

    def test_calibra_par_sintetico_com_linha_de_base_finita(self):
        base = tabuleiro()
        pares = []
        for k, (fator, desloc) in enumerate([(0, 0), (1, 20), (2, 40), (-1, 10), (1, 60)]):
            e = inclinado(base, fator, desloc)
            d = np.roll(e, 12 + k, axis=1)  # deslocamento horizontal fixo entre as lentes
            pares.append((e, d))
        res = cal.calibra(pares, (1280, 720), quadrado_mm=25.0)
        self.assertGreater(res["pares_usados"], 2)
        self.assertTrue(np.isfinite(res["linha_base"]))
        self.assertEqual(len(res["M1"]), 3)
        self.assertEqual(len(res["R"]), 3)


if __name__ == "__main__":
    unittest.main()
