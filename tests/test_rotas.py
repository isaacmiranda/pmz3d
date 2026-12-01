"""Testes das rotas HTTP, com o servidor real numa porta livre e câmera simulada.

Os arquivos de configuração (visual.json, calibração) são redirecionados para uma
pasta temporária, para que os testes não alterem a raiz do repositório.

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.modules.setdefault("ArducamDepthCamera", types.ModuleType("ArducamDepthCamera"))
for _nome in ("ArducamCamera", "Connection", "FrameType", "Control", "DepthData"):
    setattr(sys.modules["ArducamDepthCamera"], _nome, type(_nome, (), {}))

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)

from pmz3d import camera, imagem  # noqa: E402
from pmz3d.camera import TofCamera  # noqa: E402
from pmz3d.rotas import Handler  # noqa: E402


class TestRotas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls._antigos = (imagem.CONFIG_VISUAL, camera.CALIBRACAO, camera.CALIBRACAO_HIST)
        imagem.CONFIG_VISUAL = os.path.join(cls.tmp, "visual.json")
        camera.CALIBRACAO = os.path.join(cls.tmp, "calibracao.json")
        camera.CALIBRACAO_HIST = os.path.join(cls.tmp, "hist.json")
        cls.cam = TofCamera(4000, os.path.join(cls.tmp, "capturas"), iniciar_camera=False)
        Handler.cam = cls.cam
        Handler.pagina = b"<!doctype html><title>teste</title>"
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.servidor.server_address[1]}"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.cam.encerrar_gravacoes()
        imagem.CONFIG_VISUAL, camera.CALIBRACAO, camera.CALIBRACAO_HIST = cls._antigos
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _pede(self, caminho, metodo="GET"):
        req = urllib.request.Request(self.base + caminho, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.headers.get("Content-Type"), r.read()
        except urllib.error.HTTPError as e:
            with e:  # fecha a resposta de erro
                return e.code, e.headers.get("Content-Type"), e.read()

    # ---------- página e arquivos estáticos ----------

    def test_pagina_inicial(self):
        status, tipo, corpo = self._pede("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", tipo)
        self.assertIn(b"<title>teste</title>", corpo)

    def test_arquivos_estaticos_com_tipo_correto(self):
        status, tipo, _ = self._pede("/static/app.css")
        self.assertEqual((status, tipo), (200, "text/css; charset=utf-8"))
        status, tipo, _ = self._pede("/static/js/main.js")
        self.assertEqual((status, tipo), (200, "application/javascript; charset=utf-8"))

    def test_estatico_nao_sai_da_pasta(self):
        status, _, _ = self._pede("/static/../server.py")
        self.assertEqual(status, 404)
        status, _, _ = self._pede("/static/js/../../README.md")
        self.assertEqual(status, 404)

    def test_caminho_desconhecido_da_404(self):
        status, _, _ = self._pede("/nao-existe")
        self.assertEqual(status, 404)

    # ---------- consultas ----------

    def test_status_tem_os_campos_da_pagina(self):
        status, _, corpo = self._pede("/api/status")
        self.assertEqual(status, 200)
        dados = json.loads(corpo)
        for campo in ("fps", "gravando", "config", "gatilho", "presenca", "referencia"):
            self.assertIn(campo, dados)
        self.assertFalse(dados["gatilho"]["automatico"])

    def test_sessoes_vazias(self):
        status, _, corpo = self._pede("/api/sessoes")
        self.assertEqual((status, json.loads(corpo)), (200, []))

    def test_legenda_e_png(self):
        status, tipo, corpo = self._pede("/api/legenda.png")
        self.assertEqual((status, tipo), (200, "image/png"))
        self.assertEqual(corpo[:4], b"\x89PNG")

    def test_ponto_com_coordenadas_invalidas(self):
        status, _, _ = self._pede("/api/ponto?fx=abc")
        self.assertEqual(status, 400)

    def test_nuvem_sem_quadro_da_503(self):
        status, _, _ = self._pede("/api/nuvem?passo=2")
        self.assertEqual(status, 503)

    def test_calibracao_sem_resultado_e_null(self):
        status, _, corpo = self._pede("/api/calibracao")
        self.assertEqual((status, json.loads(corpo)), (200, None))

    # ---------- comandos ----------

    def test_config_valida_e_persiste(self):
        status, _, corpo = self._pede("/api/config?rot=0&filtro=3", "POST")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(corpo)["filtro"], 3)
        with open(imagem.CONFIG_VISUAL, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["rot"], 0)

    def test_config_invalida_da_400(self):
        status, _, _ = self._pede("/api/config?rot=45", "POST")
        self.assertEqual(status, 400)

    def test_gatilho_sem_piso_vazio_da_409(self):
        status, _, corpo = self._pede("/api/gatilho?ativo=1", "POST")
        self.assertEqual(status, 409)
        self.assertIn("piso vazio", json.loads(corpo)["erro"])

    def test_referencia_sem_quadro_da_409(self):
        status, _, _ = self._pede("/api/referencia", "POST")
        self.assertEqual(status, 409)

    def test_calibracao_com_valores_fora_do_intervalo_da_400(self):
        status, _, _ = self._pede("/api/calibracao?largura=0&altura=28&distancia=159", "POST")
        self.assertEqual(status, 400)

    def test_calibracao_com_area_fora_da_imagem_da_400(self):
        status, _, _ = self._pede(
            "/api/calibracao?largura=42&altura=28&distancia=159&x0=0.9&y0=0&x1=0.1&y1=1", "POST"
        )
        self.assertEqual(status, 400)

    def test_rota_post_desconhecida_da_404(self):
        status, _, _ = self._pede("/api/nao-existe", "POST")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
