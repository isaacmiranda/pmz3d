"""Testes da ferramenta de extração estéreo: quadro sintético lado a lado -> imagens por lente.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import shutil
import sys
import tempfile
import unittest

import cv2
import numpy as np

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tools"))

import estereo as ferramenta  # noqa: E402

from pmz3d import estereo_arquivo as ea  # noqa: E402


def quadro_lado_a_lado(valor_esq, valor_dir):
    img = np.zeros((720, 2560, 3), np.uint8)
    img[:, :1280] = valor_esq
    img[:, 1280:] = valor_dir
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 100])
    assert ok
    return jpg.tobytes()


class FerramentaTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.saida = tempfile.mkdtemp()
        w = ea.EscritorEstereo(self.pasta)
        w.escreve(1.0, quadro_lado_a_lado(40, 220))
        w.escreve(1.033, quadro_lado_a_lado(60, 200))
        w.fecha()

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)
        shutil.rmtree(self.saida, ignore_errors=True)

    def test_listar(self):
        self.assertEqual(ferramenta.main(["listar", self.pasta]), 0)

    def test_extrai_as_duas_lentes_em_png(self):
        destino = os.path.join(self.saida, "x")
        self.assertEqual(ferramenta.main(["extrair", self.pasta, destino]), 0)
        esq = sorted(os.listdir(os.path.join(destino, "esq")))
        dir_ = sorted(os.listdir(os.path.join(destino, "dir")))
        self.assertEqual(len(esq), 2)
        self.assertEqual(len(dir_), 2)
        self.assertTrue(esq[0].endswith(".png"))
        img = cv2.imread(os.path.join(destino, "esq", esq[0]))
        self.assertEqual(img.shape, (720, 1280, 3))
        # a lente esquerda ficou escura (40) e a direita clara (220)
        self.assertLess(img.mean(), 100)
        img_dir = cv2.imread(os.path.join(destino, "dir", dir_[0]))
        self.assertGreater(img_dir.mean(), 180)

    def test_uma_lente_so(self):
        destino = os.path.join(self.saida, "y")
        ferramenta.main(["extrair", self.pasta, destino, "--lente", "dir", "--formato", "jpg"])
        self.assertFalse(os.path.exists(os.path.join(destino, "esq")))
        self.assertTrue(os.listdir(os.path.join(destino, "dir"))[0].endswith(".jpg"))

    def test_video_sem_ffmpeg_sai_com_erro(self):
        import shutil as sh

        original = sh.which
        sh.which = lambda _nome: None
        try:
            self.assertEqual(
                ferramenta.main(["video", self.pasta, os.path.join(self.saida, "v.mp4")]), 2
            )
        finally:
            sh.which = original


if __name__ == "__main__":
    unittest.main()
