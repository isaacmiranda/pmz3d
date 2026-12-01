"""Testes da retenção: a ferramenta nunca apaga passagem não marcada como transferida,
não apaga nada sem --confirmar e respeita a idade mínima. Apagar dados de treino é irreversível.

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tools"))

import retencao  # noqa: E402


def passagem(raiz, pasta, marcada=False, idade_dias=0):
    d = os.path.join(raiz, pasta)
    os.makedirs(d)
    with open(os.path.join(d, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump({"evento": {}}, f)
    with open(os.path.join(d, "profundidade_uint16.bin"), "wb") as f:
        f.write(b"x" * 1000)
    if marcada:
        with open(os.path.join(d, "transferida.txt"), "w") as f:
            f.write("ok\n")
    if idade_dias:
        t = time.time() - idade_dias * 86400
        os.utime(d, (t, t))
    return d


class RetencaoTest(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.antiga = passagem(self.raiz, "2026-11-01/ID_1", marcada=True, idade_dias=60)
        self.nova_marcada = passagem(self.raiz, "2026-12-01/ID_2", marcada=True, idade_dias=1)
        self.nao_marcada = passagem(self.raiz, "2026-11-01/ID_3", marcada=False, idade_dias=90)

    def tearDown(self):
        shutil.rmtree(self.raiz, ignore_errors=True)

    def roda(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            retencao.main(list(args))
        return buf.getvalue()

    def test_situacao_conta_marcadas(self):
        saida = self.roda("situacao", self.raiz)
        self.assertIn("passagens: 3 (2 marcadas como transferidas)", saida)

    def test_sem_confirmar_nada_e_apagado(self):
        saida = self.roda("apagar", self.raiz)
        self.assertIn("nada foi apagado", saida)
        self.assertTrue(os.path.isdir(self.antiga))
        self.assertTrue(os.path.isdir(self.nova_marcada))

    def test_nunca_apaga_o_que_nao_foi_marcado(self):
        self.roda("apagar", self.raiz, "--confirmar")
        self.assertTrue(os.path.isdir(self.nao_marcada), "passagem não marcada foi apagada")

    def test_confirmar_apaga_as_marcadas(self):
        self.roda("apagar", self.raiz, "--confirmar")
        self.assertFalse(os.path.isdir(self.antiga))
        self.assertFalse(os.path.isdir(self.nova_marcada))

    def test_idade_minima_preserva_as_recentes(self):
        self.roda("apagar", self.raiz, "--mais-antigas-que", "30", "--confirmar")
        self.assertFalse(os.path.isdir(self.antiga))
        self.assertTrue(os.path.isdir(self.nova_marcada), "passagem recente foi apagada")

    def test_marcar_cria_a_marca(self):
        alvo = passagem(self.raiz, "2026-12-02/ID_4")
        self.roda("marcar", alvo)
        self.assertTrue(os.path.exists(os.path.join(alvo, "transferida.txt")))


if __name__ == "__main__":
    unittest.main()
