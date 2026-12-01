"""Ensaio do deploy/provisionar.sh com comandos falsos (sudo, apt-get, pip, crontab, git).

Nada é instalado: o script roda com HOME temporário e PATH com os falsos na frente.
Valida a sequência, a repetibilidade (não duplica a linha do cron) e a falha sem pasta.

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPT = os.path.join(RAIZ, "deploy", "provisionar.sh")

FALSO_SUDO = '#!/bin/bash\necho "sudo $*" >> "$LOG_FALSO"\n'
FALSO_GENERICO = '#!/bin/bash\necho "$(basename "$0") $*" >> "$LOG_FALSO"\n'
FALSO_CRONTAB = """#!/bin/bash
echo "crontab $*" >> "$LOG_FALSO"
if [ "$1" = "-l" ]; then
  [ -f "$CRON_FALSO" ] && cat "$CRON_FALSO"
  exit 0
fi
cat > "$CRON_FALSO"
"""


class ProvisionarTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.home)
        os.makedirs(self.bin)
        self.log = os.path.join(self.tmp, "log")
        self.cron = os.path.join(self.tmp, "cron")
        for nome, corpo in {
            "sudo": FALSO_SUDO,
            "apt-get": FALSO_GENERICO,
            "git": FALSO_GENERICO,
            "crontab": FALSO_CRONTAB,
        }.items():
            caminho = os.path.join(self.bin, nome)
            with open(caminho, "w") as f:
                f.write(corpo)
            os.chmod(caminho, 0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def roda(self, com_pasta=True):
        pasta = os.path.join(self.home, "pmz3d", "deploy")
        if com_pasta and not os.path.isdir(pasta):
            os.makedirs(pasta)
            shutil.copy(os.path.join(RAIZ, "deploy", "iniciar.sh"), pasta)
        env = {
            "HOME": self.home,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "LOG_FALSO": self.log,
            "CRON_FALSO": self.cron,
        }
        return subprocess.run(["bash", SCRIPT], env=env, capture_output=True, text=True, timeout=30)

    def linhas_log(self):
        with open(self.log) as f:
            return f.read().splitlines()

    def test_sequencia_de_comandos(self):
        r = self.roda()
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.linhas_log()
        self.assertIn("sudo apt-get update", log)
        self.assertTrue(any("ArducamDepthCamera" in linha for linha in log))
        self.assertTrue(os.path.isdir(os.path.join(self.home, "tof_capturas")))
        self.assertTrue(
            os.access(os.path.join(self.home, "pmz3d", "deploy", "iniciar.sh"), os.X_OK)
        )

    def test_cron_repetivel_nao_duplica(self):
        self.roda()
        self.roda()
        with open(self.cron) as f:
            linhas = [linha for linha in f.read().splitlines() if "iniciar.sh" in linha]
        self.assertEqual(linhas, [f"@reboot {self.home}/pmz3d/deploy/iniciar.sh"])

    def test_sem_pasta_e_sem_repo_falha_com_mensagem(self):
        r = self.roda(com_pasta=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("PMZ3D_REPO", r.stderr)


if __name__ == "__main__":
    unittest.main()
