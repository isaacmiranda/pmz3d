"""Testes da trava do RFID, do desligamento seguro, dos campos do ciclo no manifesto e do schema.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import ALVO, LEITURA, Ciclo, Evento, campos_para_manifesto  # noqa: E402
from pmz3d.desligamento import encerra_com_seguranca  # noqa: E402
from pmz3d.rfid import AntenaNaoConfigurada, LeitorRFID, exige_antena  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class RfidTest(unittest.TestCase):
    def test_sem_antena_nao_liga(self):
        with self.assertRaises(AntenaNaoConfigurada):
            LeitorRFID("/dev/ttyUSB0", antena=None)

    def test_ganho_invalido_recusado(self):
        for ruim in (
            {},
            {"ganho_dbi": 0},
            {"ganho_dbi": -3},
            {"ganho_dbi": "3"},
            {"ganho_dbi": True},
        ):
            with self.subTest(antena=ruim), self.assertRaises(AntenaNaoConfigurada):
                exige_antena(ruim)

    def test_com_antena_liga_e_desliga(self):
        leitor = LeitorRFID("/dev/ttyUSB0", antena={"ganho_dbi": 5.5}).iniciar()
        self.assertTrue(leitor.ligado)
        self.assertEqual(leitor.ganho_dbi, 5.5)
        leitor.parar()
        self.assertFalse(leitor.ligado)


class FakeRec(dict):
    pass


class FakeGravador:
    def __init__(self, rec=None, com_escrita=True):
        self.rec = rec
        self.chamadas = []
        if com_escrita:
            self._writer = object()

    def atual(self):
        return self.rec, False

    def pedir_parada(self):
        self.chamadas.append("pedir_parada")

    def fechar(self, rec):
        self.chamadas.append("fechar")
        self.rec = None

    def esperar_escrita(self):
        self.chamadas.append("esperar_escrita")

    def encerrar_compactacao(self):
        self.chamadas.append("encerrar_compactacao")


class DesligamentoTest(unittest.TestCase):
    def test_ordem_com_passagem_em_curso(self):
        g = FakeGravador(rec=FakeRec(name="2026-12-01/A"))
        etapas = encerra_com_seguranca(g)
        self.assertEqual(
            g.chamadas, ["pedir_parada", "fechar", "esperar_escrita", "encerrar_compactacao"]
        )
        self.assertIn("passagem encerrada: 2026-12-01/A", etapas)

    def test_sem_passagem_nao_espera_escrita_que_nao_existe(self):
        g = FakeGravador(rec=None, com_escrita=False)
        encerra_com_seguranca(g)
        self.assertEqual(g.chamadas, ["encerrar_compactacao"])


class CamposCicloTest(unittest.TestCase):
    def test_campos_para_manifesto(self):
        c = Ciclo()
        c.processa(Evento(0, ALVO))
        c.processa(Evento(1, LEITURA, "A"))
        c.processa(Evento(2, LEITURA, "B"))
        campos = campos_para_manifesto(c.passagens[0])
        self.assertEqual(campos["origem_gatilho_ciclo"], "RADAR_OU_LIDAR")
        self.assertTrue(campos["fila"])
        self.assertIsNone(campos["passagem_anterior"])
        self.assertEqual(campos["epcs"], [{"ts": 1, "id_animal": "A"}, {"ts": 2, "id_animal": "B"}])

    def test_origem_rfid_quando_abre_por_leitura(self):
        c = Ciclo()
        c.processa(Evento(0, LEITURA, "A"))
        self.assertEqual(campos_para_manifesto(c.passagens[0])["origem_gatilho_ciclo"], "RFID")


class SchemaTest(unittest.TestCase):
    def test_schema_e_json_valido_com_campos_do_p7(self):
        with open(os.path.join(RAIZ, "docs", "api_passagem.schema.json"), encoding="utf-8") as f:
            schema = json.load(f)
        for campo in ("id", "id_animal", "peso_kg", "confianca"):
            self.assertIn(campo, schema["required"])
        self.assertEqual(schema["properties"]["confianca"]["maximum"], 1)


if __name__ == "__main__":
    unittest.main()
