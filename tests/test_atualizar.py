"""Ensaio do deploy/atualizar.sh com ssh e scp falsos: ordem, aborto e opções.

Nada é enviado ao Raspberry. PMZ3D_PULA_VERIFICA=1 evita rodar a suíte de novo.

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPT = os.path.join(RAIZ, "deploy", "atualizar.sh")

FALSO_SSH = """#!/bin/bash
echo "ssh $*" >> "$LOG_FALSO"
case "$*" in
  *api/status*) [ -n "$FAKE_GRAVANDO" ] && printf '%s' "$FAKE_GRAVANDO" ;;
esac
exit 0
"""
FALSO_SCP = """#!/bin/bash
echo "scp $*" >> "$LOG_FALSO"
"""


class AtualizarTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.log = os.path.join(self.tmp, "log")
        for nome, corpo in {"ssh": FALSO_SSH, "scp": FALSO_SCP}.items():
            caminho = os.path.join(self.bin, nome)
            with open(caminho, "w") as f:
                f.write(corpo)
            os.chmod(caminho, 0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def roda(self, gravando=None, extra=(), pi=True):
        env = {
            "PATH": os.environ["PATH"],
            "LOG_FALSO": self.log,
            "PMZ3D_SSH": os.path.join(self.bin, "ssh"),
            "PMZ3D_SCP": os.path.join(self.bin, "scp"),
            "PMZ3D_PULA_VERIFICA": "1",
            "FAKE_GRAVANDO": gravando or "",
        }
        if pi:
            env["PMZ3D_PI"] = "pi@192.168.0.16"
        return subprocess.run(
            ["bash", SCRIPT, *extra], env=env, capture_output=True, text=True, timeout=60
        )

    def linhas(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def test_sequencia_quando_nao_ha_gravacao(self):
        r = self.roda(gravando='{"gravando": null}')
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.linhas()
        self.assertTrue(any(linha.startswith("ssh ") and "api/status" in linha for linha in log))
        self.assertTrue(any(linha.startswith("scp ") and "server.py" in linha for linha in log))
        self.assertTrue(any("iniciar.sh" in linha and "setsid" in linha for linha in log))
        self.assertLess(
            next(i for i, linha in enumerate(log) if linha.startswith("scp ")),
            next(i for i, linha in enumerate(log) if "setsid" in linha),
        )

    def test_aborta_com_gravacao_em_curso(self):
        r = self.roda(gravando='{"gravando": {"salvos": 10}}')
        self.assertEqual(r.returncode, 3)
        self.assertIn("gravação em curso", r.stderr)
        self.assertFalse(any(linha.startswith("scp ") for linha in self.linhas()))

    def test_forcar_segue_com_gravacao_em_curso(self):
        r = self.roda(gravando='{"gravando": {"salvos": 10}}', extra=("--forcar",))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(any(linha.startswith("scp ") for linha in self.linhas()))

    def test_exige_endereco_do_pi(self):
        r = self.roda(pi=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("PMZ3D_PI", r.stderr)


if __name__ == "__main__":
    unittest.main()
