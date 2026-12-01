"""Roda o teste de carregamento dos módulos JavaScript da página, se o Node estiver instalado.

Sem Node, o teste é pulado: a verificação do Python continua valendo.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class TestModulosJs(unittest.TestCase):
    def test_modulos_carregam_e_handlers_executam(self):
        r = subprocess.run(
            ["node", str(RAIZ / "tests" / "js" / "teste_modulos.mjs")],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ok:", r.stdout)


if __name__ == "__main__":
    unittest.main()
