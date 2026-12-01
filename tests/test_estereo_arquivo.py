"""Testes do formato de gravação estéreo (registros com cabeçalho, índice e queda de energia).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d import estereo_arquivo as ea  # noqa: E402
from pmz3d.config import ESTEREO_ARQ  # noqa: E402


class FormatoTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)

    def grava(self, quadros):
        w = ea.EscritorEstereo(self.pasta)
        for ts, jpg in quadros:
            w.escreve(ts, jpg)
        return w.fecha()

    def test_bytes_do_quadro_sao_preservados(self):
        jpgs = [
            (1.0, b"\xff\xd8abc\xff\xd9"),
            (1.033, b"\xff\xd8" + bytes(range(200)) + b"\xff\xd9"),
        ]
        self.assertEqual(self.grava(jpgs), 2)
        idx = ea.indice(self.pasta)
        self.assertEqual([i["ts"] for i in idx], [1.0, 1.033])
        for (ts, jpg), item in zip(jpgs, idx):
            self.assertEqual(ea.le_quadro(self.pasta, item["pos"], item["bytes"]), jpg)

    def test_indice_pode_ser_refeito_do_arquivo(self):
        self.grava([(0.0, b"\xff\xd8" + b"x" * 50 + b"\xff\xd9")] * 3)
        gravado = ea.indice(self.pasta)
        os.remove(os.path.join(self.pasta, "estereo_indice.json"))
        self.assertEqual(ea.indice(self.pasta), gravado)

    def test_registro_cortado_pela_queda_de_energia_e_ignorado(self):
        self.grava(
            [
                (0.0, b"\xff\xd8" + b"a" * 100 + b"\xff\xd9"),
                (0.033, b"\xff\xd8" + b"b" * 100 + b"\xff\xd9"),
            ]
        )
        os.remove(os.path.join(self.pasta, "estereo_indice.json"))
        caminho = os.path.join(self.pasta, ESTEREO_ARQ)
        with open(caminho, "r+b") as f:
            f.truncate(os.path.getsize(caminho) - 40)  # corta o fim do segundo quadro
        idx = ea.indice(self.pasta)
        self.assertEqual(len(idx), 1)

    def test_magia_errada_para_a_varredura(self):
        self.grava([(0.0, b"\xff\xd8zz\xff\xd9")])
        caminho = os.path.join(self.pasta, ESTEREO_ARQ)
        with open(caminho, "r+b") as f:
            f.write(b"XXXX")
        self.assertEqual(ea.varre(caminho), [])

    def test_escrever_depois_de_fechar_falha(self):
        w = ea.EscritorEstereo(self.pasta)
        w.fecha()
        with self.assertRaises(RuntimeError):
            w.escreve(0.0, b"\xff\xd8\xff\xd9")

    def test_indice_gravado_tem_quadros(self):
        self.grava([(0.0, b"\xff\xd8\xff\xd9")])
        with open(os.path.join(self.pasta, "estereo_indice.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["quadros"][0]["bytes"], 4)


if __name__ == "__main__":
    unittest.main()
