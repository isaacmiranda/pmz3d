"""Testes da integração sensores -> ciclo do lote (parte pura e serviço com threads).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import Ciclo  # noqa: E402
from pmz3d.lidar import decodifica  # noqa: E402
from pmz3d.lote import ControladorLote  # noqa: E402
from pmz3d.radar import decodifica_relatorio  # noqa: E402
from pmz3d.sensores import Sensores, ServicoSensores  # noqa: E402


def quadro_lidar(distancia):
    """Quadro de 16 bytes do LiDAR (cabeçalho 0x57, soma no último byte), válido."""
    q = bytearray(16)
    q[0], q[1], q[2] = 0x57, 0x00, 1
    q[7:10] = distancia.to_bytes(3, "little")
    q[10] = 1
    q[15] = sum(q[:15]) & 0xFF
    return bytes(q)


def codifica(valor):
    return (0x8000 | valor) if valor >= 0 else (-valor & 0x7FFF)


def relatorio(x, y):
    """Relatório de 30 bytes do radar: um alvo (x, y) e dois vazios."""
    alvo = codifica(x).to_bytes(2, "little") + codifica(y).to_bytes(2, "little")
    alvo += (0).to_bytes(2, "little") + (100).to_bytes(2, "little")
    return bytes.fromhex("AA FF 03 00") + alvo + bytes(16) + bytes.fromhex("55 CC")


class FakeGravador:
    def __init__(self):
        self.tmp = tempfile.mkdtemp()
        self.abertos, self.fechados = [], []
        self._atual = None

    def abrir(self, origem, **_kw):
        n = len(self.abertos) + 1
        rec = {"origem": origem, "id": n, "dir": os.path.join(self.tmp, str(n))}
        self.abertos.append(rec)
        self._atual = rec
        return f"dia/{n}"

    def atual(self):
        return self._atual, False

    def fechar(self, rec):
        os.makedirs(rec["dir"], exist_ok=True)
        with open(os.path.join(rec["dir"], "metadata.json"), "w", encoding="utf-8") as f:
            json.dump({"ciclo": rec.get("ciclo")}, f)
        self.fechados.append(rec)
        self._atual = None

    def limpa(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def monta():
    g = FakeGravador()
    return Sensores(ControladorLote(g, Ciclo())), g


class SensoresPuroTest(unittest.TestCase):
    def setUp(self):
        self.s, self.g = monta()

    def tearDown(self):
        self.g.limpa()

    def test_radar_com_alvo_no_corredor_abre_passagem(self):
        alvos = decodifica_relatorio(relatorio(200, 3000))
        self.assertEqual(len(self.s.aplica(1.0, "radar", alvos)), 1)
        self.assertEqual(len(self.g.abertos), 1)
        self.assertEqual(self.g.abertos[0]["origem"], "CICLO_RADAR_LIDAR")

    def test_lidar_animal_depois_piso_fecha_com_fronteira(self):
        self.s.aplica(1.0, "lidar", decodifica(quadro_lidar(1200)))
        self.s.aplica(2.0, "lidar", decodifica(quadro_lidar(3300)))
        self.assertEqual(len(self.g.fechados), 1)
        self.assertEqual(self.g.fechados[0]["ciclo"]["fim_motivo"], "fronteira")

    def test_rfid_abre_passagem_com_epc(self):
        self.s.aplica(1.0, "rfid", ["E280ABCD"])
        self.s.controlador.tick(60.0)
        self.assertEqual(self.g.fechados[0]["ciclo"]["id_animal"], "E280ABCD")

    def test_origem_desconhecida_levanta_erro(self):
        with self.assertRaises(ValueError):
            self.s.aplica(1.0, "gps", [])


class ServicoTest(unittest.TestCase):
    def test_threads_processam_leituras_e_param_limpo(self):
        s, g = monta()
        entregue = {"lidar": False, "rfid": False}

        def lidar_uma_vez():
            if entregue["lidar"]:
                return []
            entregue["lidar"] = True
            return [(time.time(), decodifica(quadro_lidar(1200)))]

        def rfid_uma_vez():
            if entregue["rfid"]:
                return []
            entregue["rfid"] = True
            return [(time.time(), ["E280AAAA"])]

        servico = ServicoSensores(s, {"lidar": lidar_uma_vez, "rfid": rfid_uma_vez})
        servico.inicia()
        try:
            prazo = time.time() + 3
            while time.time() < prazo and not g.abertos:
                time.sleep(0.02)
            self.assertTrue(g.abertos, "a leitura não chegou ao ciclo")
        finally:
            servico.para()
            g.limpa()


if __name__ == "__main__":
    unittest.main()
