"""Testes da conferência da pesagem: lógica, rotas HTTP e o que a página recebe.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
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

from pmz3d import conferencia, config  # noqa: E402
from pmz3d.camera import TofCamera  # noqa: E402
from pmz3d.rotas import Handler  # noqa: E402


def passagem(raiz, pasta, inicio, id_animal, epc=None):
    d = os.path.join(raiz, pasta)
    os.makedirs(d)
    meta = {
        "evento": {
            "id_animal": id_animal,
            "epc": epc,
            "origem_gatilho": "GATILHO_PRESENCA",
            "inicio": inicio,
        },
        "captura": {"quadros_salvos": 1, "quadros_perdidos": 0},
        "validade": {"passagem_valida": True},
        "ciclo": {"epcs": [{"ts": 0, "id_animal": epc}]} if epc else None,
    }
    with open(os.path.join(d, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)


class LogicaTest(unittest.TestCase):
    def setUp(self):
        self._tz = os.environ.get("TZ")
        os.environ["TZ"] = "America/Sao_Paulo"
        time.tzset()
        self.raiz = tempfile.mkdtemp()
        self.csv = os.path.join(self.raiz, "pesagens.csv")
        with open(self.csv, "w", encoding="utf-8") as f:
            f.write(
                "id_animal,data,hora,peso_kg,responsavel\n900123,2026-12-01,08:30,31,Ana\n"
                "UNKNOWN,2026-12-01,09:10,28.5,Ana\n"
            )
        passagem(
            self.raiz, "2026-12-01/ID_900123_1", "2026-12-01T08:30:10-03:00", "900123", epc="900123"
        )
        passagem(self.raiz, "2026-12-01/ID_UNKNOWN_2", "2026-12-01T09:12:00-03:00", "UNKNOWN")

    def tearDown(self):
        shutil.rmtree(self.raiz, ignore_errors=True)
        if self._tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self._tz
        time.tzset()

    def test_sem_arquivo_de_pesagens(self):
        r = conferencia.pendentes(self.raiz, os.path.join(self.raiz, "nao_existe.csv"))
        self.assertEqual(r, {"arquivo": False, "pendentes": []})

    def test_so_horario_entra_nas_pendencias(self):
        r = conferencia.pendentes(self.raiz, self.csv)
        self.assertTrue(r["arquivo"])
        self.assertEqual([p["passagem"] for p in r["pendentes"]], ["2026-12-01/ID_UNKNOWN_2"])
        self.assertEqual(r["pendentes"][0]["peso_kg"], 28.5)

    def test_confirmar_tira_da_lista(self):
        conferencia.confirma(self.raiz, "2026-12-01/ID_UNKNOWN_2", "Carlos", self.csv)
        self.assertEqual(conferencia.pendentes(self.raiz, self.csv)["pendentes"], [])

    def test_nome_vazio_e_passagem_desconhecida_recusados(self):
        with self.assertRaisesRegex(ValueError, "nome"):
            conferencia.confirma(self.raiz, "2026-12-01/ID_UNKNOWN_2", "  ", self.csv)
        with self.assertRaisesRegex(ValueError, "não encontrada"):
            conferencia.confirma(self.raiz, "2026-12-31/x", "Carlos", self.csv)

    def test_csv_nao_e_alterado(self):
        with open(self.csv, "rb") as f:
            antes = f.read()
        conferencia.confirma(self.raiz, "2026-12-01/ID_UNKNOWN_2", "Carlos", self.csv)
        with open(self.csv, "rb") as f:
            self.assertEqual(f.read(), antes)


class RotasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls._tz = os.environ.get("TZ")
        os.environ["TZ"] = "America/Sao_Paulo"
        time.tzset()
        cls.csv = os.path.join(cls.tmp, "pesagens.csv")
        with open(cls.csv, "w", encoding="utf-8") as f:
            f.write("id_animal,data,hora,peso_kg,responsavel\nUNKNOWN,2026-12-01,09:10,28.5,Ana\n")
        cls.capturas = os.path.join(cls.tmp, "capturas")
        os.makedirs(cls.capturas)
        passagem(cls.capturas, "2026-12-01/ID_UNKNOWN_2", "2026-12-01T09:12:00-03:00", "UNKNOWN")
        cls._csv_antigo = config.PESAGEM_ARQUIVO
        config.PESAGEM_ARQUIVO = cls.csv
        cls.cam = TofCamera(4000, cls.capturas, iniciar_camera=False)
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
        config.PESAGEM_ARQUIVO = cls._csv_antigo
        shutil.rmtree(cls.tmp, ignore_errors=True)
        if cls._tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = cls._tz
        time.tzset()

    def _pede(self, caminho, metodo="GET"):
        req = urllib.request.Request(self.base + caminho, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def test_lista_pendentes(self):
        codigo, corpo = self._pede("/api/conferencia")
        self.assertEqual(codigo, 200)
        self.assertEqual(len(corpo["pendentes"]), 1)

    def test_confirma_pela_rota(self):
        codigo, corpo = self._pede(
            "/api/conferencia?passagem=2026-12-01/ID_UNKNOWN_2&por=Carlos", "POST"
        )
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["conferido_por"], "Carlos")
        _, depois = self._pede("/api/conferencia")
        self.assertEqual(depois["pendentes"], [])
        # desfaz a confirmação para não afetar os outros testes (a ordem não é garantida)
        os.remove(os.path.join(self.capturas, "conferencias_pesagem.json"))

    def test_nome_vazio_pela_rota_da_400(self):
        codigo, corpo = self._pede("/api/conferencia?passagem=2026-12-01/ID_UNKNOWN_2&por=", "POST")
        self.assertEqual(codigo, 400)
        self.assertIn("nome", corpo["erro"])


if __name__ == "__main__":
    unittest.main()
