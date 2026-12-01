"""Testes do botão de energia da câmera: desligada por padrão, ações bloqueadas até ligar.

O processo real da câmera não é iniciado: a ligação é simulada com um dublê, e a
recusa das ações com a câmera desligada é testada pelas rotas HTTP.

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


class LigarPorPadrao(unittest.TestCase):
    """Sem processo real: a câmera nasce desligada quando o servidor a cria assim."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cam = TofCamera(4000, os.path.join(self.tmp, "c"), iniciar_camera=True)

    def tearDown(self):
        self.cam.gravador.encerrar_compactacao()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_inicia_desligada(self):
        self.assertFalse(self.cam.ligada)
        self.assertEqual(self.cam.status()["camera"], {"ligada": False})

    def test_camera_desligada_nao_gera_alerta_de_queda(self):
        alertas = self.cam.status()["operacao"]["alertas"]
        self.assertFalse(any("câmera sem quadros" in a for a in alertas), alertas)

    def test_acoes_bloqueadas_com_camera_desligada(self):
        with self.assertRaisesRegex(RuntimeError, "câmera desligada"):
            self.cam.start()
        with self.assertRaisesRegex(RuntimeError, "câmera desligada"):
            self.cam.referencia()
        with self.assertRaisesRegex(RuntimeError, "câmera desligada"):
            self.cam.set_gatilho(True)
        self.assertFalse(self.cam.gatilho.ativo)

    def test_falha_ao_ligar_deixa_desligada(self):
        def falha(_range):
            raise RuntimeError("falha ao iniciar o stream de profundidade")

        self.cam._iniciar_processo = falha
        with self.assertRaisesRegex(RuntimeError, "falha ao iniciar"):
            self.cam.ligar()
        self.assertFalse(self.cam.ligada)

    def test_desligar_com_camera_ja_desligada_nao_falha(self):
        self.cam.desligar()
        self.assertFalse(self.cam.ligada)

    def test_ligar_e_desligar_com_processo_simulado(self):
        class PipeFechado:
            def recv_bytes(self):
                raise EOFError  # como um processo da câmera que já encerrou

        def sobe(_range):
            self.cam.pipe_recv = PipeFechado()

        self.cam._iniciar_processo = sobe
        self.cam.ligar()
        self.assertTrue(self.cam.ligada)
        self.cam.desligar()
        self.assertFalse(self.cam.ligada)
        self.assertEqual(self.cam.fps, 0.0)


class RotasDeEnergia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls._antigos = (imagem.CONFIG_VISUAL, camera.CALIBRACAO, camera.CALIBRACAO_HIST)
        imagem.CONFIG_VISUAL = os.path.join(cls.tmp, "visual.json")
        camera.CALIBRACAO = os.path.join(cls.tmp, "calibracao.json")
        camera.CALIBRACAO_HIST = os.path.join(cls.tmp, "hist.json")
        cls.cam = TofCamera(4000, os.path.join(cls.tmp, "c"), iniciar_camera=True)
        Handler.cam = cls.cam
        Handler.pagina = b"<!doctype html><title>teste</title>"
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.servidor.server_address[1]}"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.cam.gravador.encerrar_compactacao()
        imagem.CONFIG_VISUAL, camera.CALIBRACAO, camera.CALIBRACAO_HIST = cls._antigos
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _pede(self, caminho, metodo="GET"):
        req = urllib.request.Request(self.base + caminho, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def test_status_informa_camera_desligada(self):
        _, s = self._pede("/api/status")
        self.assertFalse(s["camera"]["ligada"])

    def test_foto_e_gravar_recusados_com_409(self):
        for rota in ("/api/foto", "/api/gravar/iniciar"):
            with self.subTest(rota=rota):
                codigo, corpo = self._pede(rota, "POST")
                self.assertEqual(codigo, 409)
                self.assertIn("câmera desligada", corpo["erro"])

    def test_instantaneo_e_stream_recusados_com_409(self):
        self.assertEqual(self._pede("/api/instantaneo.jpg")[0], 409)

    def test_ligar_com_falha_devolve_409_e_fica_desligada(self):
        def falha(_range):
            raise RuntimeError("câmera ausente")

        self.cam._iniciar_processo = falha
        codigo, corpo = self._pede("/api/camera/ligar", "POST")
        self.assertEqual(codigo, 409)
        self.assertIn("câmera ausente", corpo["erro"])
        self.assertFalse(self.cam.ligada)

    def test_desligar_responde_ok(self):
        codigo, corpo = self._pede("/api/camera/desligar", "POST")
        self.assertEqual((codigo, corpo), (200, {"ligada": False}))


if __name__ == "__main__":
    unittest.main()
