"""Testes da rotação do log do servidor (deploy/rotaciona_log.sh).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPT = os.path.join(RAIZ, "deploy", "rotaciona_log.sh")


class RotacionaLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "servidor.log")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def roda(self, *args):
        return subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True)

    def test_gira_quando_passa_do_limite(self):
        with open(self.log, "wb") as f:
            f.write(b"x" * 2000)
        r = self.roda(self.log, "1000")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.log))
        self.assertEqual(os.path.getsize(self.log + ".1"), 2000)

    def test_nao_mexe_abaixo_do_limite(self):
        with open(self.log, "wb") as f:
            f.write(b"x" * 10)
        self.assertEqual(self.roda(self.log, "1000").returncode, 0)
        self.assertEqual(os.path.getsize(self.log), 10)
        self.assertFalse(os.path.exists(self.log + ".1"))

    def test_substitui_o_giro_anterior(self):
        with open(self.log + ".1", "wb") as f:
            f.write(b"antigo")
        with open(self.log, "wb") as f:
            f.write(b"x" * 2000)
        self.roda(self.log, "1000")
        with open(self.log + ".1", "rb") as f:
            self.assertEqual(len(f.read()), 2000)

    def test_arquivo_inexistente_nao_falha(self):
        self.assertEqual(self.roda(self.log).returncode, 0)

    def test_sem_argumento_falha_com_uso(self):
        r = self.roda()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("uso", r.stderr)


if __name__ == "__main__":
    unittest.main()
