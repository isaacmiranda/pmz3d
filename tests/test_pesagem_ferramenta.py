"""Testes ponta a ponta da pesagem: passagens em disco, índice, relatório e conferência.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tools"))

import pesagem as ferramenta  # noqa: E402


def ts(s):
    return datetime.fromisoformat(s).timestamp()


def cria_passagem(raiz, pasta, inicio, id_animal, epcs=None, valida=True):
    d = os.path.join(raiz, pasta)
    os.makedirs(d)
    meta = {
        "evento": {"id_animal": id_animal, "epc": None, "inicio": inicio},
        "validade": {"passagem_valida": valida},
        "ciclo": {"epcs": [{"ts": 0, "id_animal": e} for e in (epcs or [])]} if epcs else None,
    }
    with open(os.path.join(d, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)


class PesagemFerramentaTest(unittest.TestCase):
    def setUp(self):
        # o CSV é horário local do Pi (America/Sao_Paulo); fixa o fuso para o teste
        self._tz_antiga = os.environ.get("TZ")
        os.environ["TZ"] = "America/Sao_Paulo"
        time.tzset()
        self.raiz = tempfile.mkdtemp()
        self.csv = os.path.join(self.raiz, "pesagens.csv")
        with open(self.csv, "w", encoding="utf-8") as f:
            f.write(
                "id_animal,data,hora,peso_kg,responsavel\n"
                "900123,2026-12-01,08:30,31,Ana\n"
                "UNKNOWN,2026-12-01,09:10,28.5,Ana\n"
                "900999,2026-12-09,10:00,40,Ana\n"
            )
        # a passagem pasta é relativa à raiz, como o gravador monta
        cria_passagem(
            self.raiz, "2026-12-01/ID_900123_1", "2026-12-01T08:30:10-03:00", "900123", ["900123"]
        )
        cria_passagem(self.raiz, "2026-12-01/ID_UNKNOWN_2", "2026-12-01T09:12:00-03:00", "UNKNOWN")
        cria_passagem(
            self.raiz,
            "2026-12-01/ID_UNKNOWN_3",
            "2026-12-01T15:00:00-03:00",
            "UNKNOWN",
            valida=False,
        )

    def tearDown(self):
        shutil.rmtree(self.raiz, ignore_errors=True)
        if self._tz_antiga is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self._tz_antiga
        time.tzset()

    def roda(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = ferramenta.main(list(args))
        return cod, buf.getvalue()

    def test_passagens_sao_lidas_do_disco(self):
        ps = ferramenta.passagens(self.raiz)
        self.assertEqual(len(ps), 3)
        self.assertEqual(ps[0]["epcs"], ["900123"])

    def test_indice_associa_por_eid_e_por_horario(self):
        cod, texto = self.roda("indice", self.raiz, self.csv)
        self.assertEqual(cod, 0)
        linhas = texto.strip().splitlines()
        self.assertIn("2026-12-01/ID_900123_1,900123,31.0,Ana,eid", linhas[1])
        self.assertIn("horario", linhas[2])

    def test_relatorio_mostra_pendencias(self):
        _, texto = self.roda("relatorio", self.raiz, self.csv)
        self.assertIn("pesagens sem passagem: 1", texto)  # a de 2026-12-09
        # a das 09:12 recebe a pesagem das 09:10 por horário; a inválida fica de fora
        self.assertIn("passagens sem pesagem: 0", texto)
        self.assertIn("associações por horário a conferir: 1", texto)

    def test_conferir_grava_e_aparece_no_indice(self):
        cod, _ = self.roda("conferir", self.raiz, "2026-12-01/ID_UNKNOWN_2", "--por", "Carlos")
        self.assertEqual(cod, 0)
        with open(os.path.join(self.raiz, "conferencias_pesagem.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["2026-12-01/ID_UNKNOWN_2"]["conferido_por"], "Carlos")
        _, texto = self.roda("relatorio", self.raiz, self.csv)
        self.assertIn("associações por horário a conferir: 0", texto)

    def test_conferir_passagem_inexistente_falha(self):
        cod, _ = self.roda("conferir", self.raiz, "2026-12-31/nada", "--por", "X")
        self.assertEqual(cod, 1)

    def test_csv_da_pesagem_nao_e_alterado(self):
        with open(self.csv, "rb") as f:
            antes = f.read()
        self.roda("conferir", self.raiz, "2026-12-01/ID_UNKNOWN_2", "--por", "Carlos")
        self.roda("indice", self.raiz, self.csv)
        with open(self.csv, "rb") as f:
            self.assertEqual(f.read(), antes)


if __name__ == "__main__":
    unittest.main()
