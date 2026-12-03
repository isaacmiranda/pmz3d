"""Testes da visão reduzida da GXIVISION (sem câmera: quadros sintéticos e fonte falsa).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from pmz3d.estereo_visao import FonteTravada, VisaoEstereo  # noqa: E402


def jpeg_par(largura=2560, altura=720):
    """JPEG sintético do par lado a lado (duas lentes de 1280x720)."""
    img = np.zeros((altura, largura, 3), np.uint8)
    img[:, : largura // 2] = (40, 120, 200)
    img[:, largura // 2 :] = (200, 120, 40)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    assert ok
    return jpg.tobytes()


class FonteFalsa:
    def __init__(self, quadros=None):
        self.quadros = list(quadros or [])
        self.leituras = 0
        self.fechamentos = 0

    def __call__(self):
        self.leituras += 1
        return self.quadros.pop(0) if self.quadros else None

    def fecha(self):
        self.fechamentos += 1


class RelogioFalso:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class VisaoEstereoTest(unittest.TestCase):
    def test_sem_quadro_devolve_none(self):
        v = VisaoEstereo(FonteFalsa(), relogio=RelogioFalso(), ocioso_s=0.0)
        self.assertIsNone(v._ultimo)

    def test_quadro_reduzido_para_640x180(self):
        v = VisaoEstereo(FonteFalsa(), relogio=RelogioFalso(), ocioso_s=0.0)
        v.recebe(1.0, jpeg_par())
        img = cv2.imdecode(np.frombuffer(v._ultimo, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(img.shape, (180, 640, 3))

    def test_limita_a_um_quadro_por_intervalo(self):
        relogio = RelogioFalso()
        v = VisaoEstereo(FonteFalsa(), relogio=relogio, intervalo_s=0.2, ocioso_s=0.0)
        v.recebe(1.0, jpeg_par())
        primeiro = v._ultimo
        relogio.t += 0.05  # dentro do intervalo: ignorado
        v.recebe(2.0, b"\xff\xd8 lixo que nao seria decodificado")
        self.assertIs(v._ultimo, primeiro)
        relogio.t += 0.2  # passou do intervalo: decodifica de novo
        v.recebe(3.0, jpeg_par(2560, 720))
        self.assertIsNot(v._ultimo, primeiro)

    def test_jpeg_invalido_nao_derruba_a_visao(self):
        v = VisaoEstereo(FonteFalsa(), relogio=RelogioFalso(), ocioso_s=0.0)
        v.recebe(1.0, b"\x00\x01nao e jpeg")
        self.assertIsNone(v._ultimo)

    def test_ociosa_para_de_ler_e_fecha_a_camera(self):
        fonte = FonteFalsa([(1.0, jpeg_par())] * 3)
        v = VisaoEstereo(fonte, intervalo_s=0.01, ocioso_s=0.3)
        self.assertIsNone(v.jpeg())  # primeiro pedido: ainda sem quadro pronto
        time.sleep(1.0)  # sem novos pedidos: a leitura para e a câmera é fechada
        self.assertGreaterEqual(fonte.fechamentos, 1)
        self.assertIsNotNone(v._ultimo)

    def test_durante_passagem_nao_le_a_camera(self):
        fonte = FonteFalsa([(1.0, jpeg_par())] * 5)
        v = VisaoEstereo(fonte, intervalo_s=0.01, ocioso_s=0.3, passagem_aberta=lambda: True)
        v.jpeg()
        time.sleep(0.5)
        self.assertEqual(fonte.leituras, 0)  # a gravação é quem lê
        self.assertEqual(fonte.fechamentos, 0)  # e não fecha a câmera no meio da passagem


class FonteTravadaTest(unittest.TestCase):
    def test_repassa_leitura_e_fechamento(self):
        base = FonteFalsa([(1.0, b"x")])
        t = FonteTravada(base)
        self.assertEqual(t(), (1.0, b"x"))
        t.fecha()
        self.assertEqual(base.fechamentos, 1)


if __name__ == "__main__":
    unittest.main()
