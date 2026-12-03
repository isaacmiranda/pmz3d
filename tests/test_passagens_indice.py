"""Testes do índice de passagens (tools/passagens.py) com a associação de pesagem por brinco e horário.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tools"))

import passagens as ferramenta  # noqa: E402


def passagem(raiz, pasta, inicio, id_animal, epc=None, valida=True):
    d = os.path.join(raiz, pasta)
    os.makedirs(d)
    meta = {
        "evento": {
            "id_animal": id_animal,
            "epc": epc,
            "origem_gatilho": "GATILHO_PRESENCA",
            "inicio": inicio,
        },
        "captura": {"quadros_salvos": 10, "quadros_perdidos": 0},
        "validade": {"passagem_valida": valida},
        "ciclo": {"epcs": [{"ts": 0, "id_animal": epc}] if epc else [], "fila": False}
        if epc
        else None,
    }
    with open(os.path.join(d, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)


class IndiceTest(unittest.TestCase):
    def setUp(self):
        self._tz = os.environ.get("TZ")
        os.environ["TZ"] = "America/Sao_Paulo"
        import time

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
        import time

        time.tzset()

    def linhas(self, extra=()):
        saida = os.path.join(self.raiz, "indice.csv")
        ferramenta.main(["indice", self.raiz, "-o", saida, "-p", self.csv, *extra])
        with open(saida, encoding="utf-8", newline="") as f:
            return {r["pasta"]: r for r in csv.DictReader(f)}

    def test_brinco_e_horario(self):
        por_pasta = self.linhas()
        a = por_pasta["2026-12-01/ID_900123_1"]
        self.assertEqual((a["associacao"], a["peso_kg"]), ("eid", "31.0"))
        b = por_pasta["2026-12-01/ID_UNKNOWN_2"]
        self.assertEqual((b["associacao"], b["peso_kg"]), ("horario", "28.5"))
        self.assertEqual(b["conferido_por"], "")

    def test_conferencia_aparece_no_indice(self):
        with open(os.path.join(self.raiz, "conferencias_pesagem.json"), "w", encoding="utf-8") as f:
            json.dump({"2026-12-01/ID_UNKNOWN_2": {"conferido_por": "Carlos", "quando": "x"}}, f)
        self.assertEqual(self.linhas()["2026-12-01/ID_UNKNOWN_2"]["conferido_por"], "Carlos")

    def test_sem_pesagem_fica_em_branco(self):
        saida = os.path.join(self.raiz, "sem.csv")
        ferramenta.main(["indice", self.raiz, "-o", saida])
        with open(saida, encoding="utf-8", newline="") as f:
            linhas = list(csv.DictReader(f))
        self.assertTrue(all(r["peso_kg"] == "" and r["associacao"] == "" for r in linhas))


if __name__ == "__main__":
    unittest.main()
