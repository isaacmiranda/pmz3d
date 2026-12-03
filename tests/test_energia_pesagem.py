"""Testes dos cálculos de energia (8.7) e da importação/associação de pesagens (8.4).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import io
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.energia import MonitorBateria, autonomia_h, balanco_diario_wh, consumo_diario_wh  # noqa: E402
from pmz3d.pesagem import associa, le_csv  # noqa: E402


def ts(s):
    return datetime.fromisoformat(s).timestamp()


class EnergiaTest(unittest.TestCase):
    def test_bateria_so_desliga_apos_tempo_abaixo_do_corte(self):
        m = MonitorBateria(corte_v=10.8, corte_s=60)
        self.assertFalse(m.leitura(0, 10.5))
        self.assertFalse(m.leitura(59, 10.5))
        self.assertTrue(m.leitura(60, 10.5))
        self.assertTrue(m.leitura(61, 12.0))  # desligar é trava: não volta sozinho

    def test_pico_curto_nao_desliga(self):
        m = MonitorBateria(corte_v=10.8, corte_s=60)
        m.leitura(0, 10.5)
        m.leitura(30, 12.0)  # recuperou: zera
        self.assertFalse(m.leitura(100, 10.5))
        self.assertFalse(m.leitura(150, 10.5))

    def test_balanco_do_documento(self):
        # 8.7: VRLA 84 Wh a 50% e ~3,6 W em repouso -> ~10 h (com folga para 11,7)
        self.assertAlmostEqual(autonomia_h(84, 3.6), 11.67, places=2)
        self.assertAlmostEqual(balanco_diario_wh(10, 3.8), 38.0)
        self.assertAlmostEqual(
            consumo_diario_wh(3.6), 86.4
        )  # o documento cita ~100 Wh/dia: diferença a conferir

    def test_autonomia_rejeita_consumo_zero(self):
        with self.assertRaises(ValueError):
            autonomia_h(84, 0)


class PesagemTest(unittest.TestCase):
    CSV = (
        "id_animal,data,hora,peso_kg,responsavel\n"
        "900123,2026-12-01,08:30,31,2\n"
        ",2026-12-01,09:10,28.5,Ana\n"
        "900999,2026-12-03,10:00:00,40,Ana\n"
    )

    def test_le_csv_com_virgula_decimal_e_eid_vazio(self):
        p = le_csv(io.StringIO(self.CSV))
        self.assertEqual(len(p), 3)
        self.assertEqual(p[0].peso_kg, 31.0)
        self.assertEqual(p[1].id_animal, "")
        self.assertEqual(p[1].peso_kg, 28.5)

    def test_linha_invalida_aponta_o_numero(self):
        with self.assertRaises(ValueError) as ctx:
            le_csv(io.StringIO("id_animal,data,hora,peso_kg,responsavel\nX,nao-e-data,08:00,1,A\n"))
        self.assertIn("linha 2", str(ctx.exception))

    def test_associa_por_eid_depois_por_horario_e_sem_passagem(self):
        pesagens = le_csv(io.StringIO(self.CSV))
        passagens = [
            {"id": 1, "inicio": ts("2026-12-01T08:30:10"), "epcs": ["900123"]},
            {"id": 2, "inicio": ts("2026-12-01T09:12:00"), "epcs": []},
        ]
        r = associa(pesagens, passagens)
        self.assertEqual((r[0]["passagem"], r[0]["metodo"]), (1, "eid"))
        self.assertEqual((r[1]["passagem"], r[1]["metodo"]), (2, "horario"))
        self.assertIsNone(r[1]["conferido_por"])

    def test_sem_passagem_proxima_fica_marcada(self):
        pesagens = le_csv(io.StringIO(self.CSV))
        passagens = [{"id": 1, "inicio": ts("2026-12-01T08:30:00"), "epcs": []}]
        r = associa(pesagens, passagens)
        self.assertEqual(r[2]["metodo"], "sem_passagem")
        self.assertIsNone(r[2]["passagem"])

    def test_aceita_formato_iso_e_coluna_eid(self):
        p = le_csv(
            io.StringIO("eid,data_hora,peso_kg,responsavel\n900123,2026-12-01T08:30:00,31,2\n")
        )
        self.assertEqual((p[0].id_animal, p[0].peso_kg), ("900123", 31.0))

    def test_aceita_objetos_com_atributos(self):
        class P:
            def __init__(self, id, inicio, epcs):
                self.id, self.inicio, self.epcs = id, inicio, epcs

        pesagens = le_csv(io.StringIO(self.CSV))
        r = associa(pesagens, [P(7, ts("2026-12-01T08:30:00"), ["900123"])])
        self.assertEqual((r[0]["passagem"], r[0]["metodo"]), (7, "eid"))


if __name__ == "__main__":
    unittest.main()
