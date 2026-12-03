"""Testes do registro de passagem para integração (P-7): esquema JSON e rota /api/passagens.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)

from pmz3d import esquema  # noqa: E402


def passagem(raiz, pasta, meta):
    d = os.path.join(raiz, pasta)
    os.makedirs(d)
    with open(os.path.join(d, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)


META_SEM_BRINCO = {
    "evento": {
        "id_animal": "UNKNOWN",
        "epc": None,
        "origem_gatilho": "GATILHO_PRESENCA",
        "inicio": "2026-12-01T08:30:10.000-03:00",
    },
    "ciclo": {
        "origem_gatilho_ciclo": "CICLO_RADAR_LIDAR",
        "fila": False,
        "id_animal": "UNKNOWN",
        "identificacao": "NENHUMA",
        "epcs": [],
    },
}
META_COM_BRINCO = {
    "evento": {
        "id_animal": "900123",
        "epc": "900123",
        "origem_gatilho": "CICLO_RFID",
        "inicio": "2026-12-01T09:00:00.000-03:00",
    },
    "ciclo": {
        "origem_gatilho_ciclo": "CICLO_RFID",
        "fila": True,
        "id_animal": "900123",
        "identificacao": "RFID",
        "epcs": [{"ts": 1, "id_animal": "900123"}],
    },
    "associacao_peso": {"peso_kg": 31.0, "metodo": "eid"},
}


class EsquemaTest(unittest.TestCase):
    def setUp(self):
        self.schema = esquema.carrega_schema()

    def test_registros_seguem_o_esquema(self):
        for meta in (META_SEM_BRINCO, META_COM_BRINCO):
            with self.subTest(meta=meta["evento"]["id_animal"]):
                reg = esquema.registro_api("x", meta)
                self.assertEqual(esquema.valida(reg, self.schema), [])

    def test_sem_brinco_sai_unknown_e_nenhuma(self):
        reg = esquema.registro_api("x", META_SEM_BRINCO)
        self.assertEqual((reg["id_animal"], reg["identificacao"]), ("UNKNOWN", "NENHUMA"))
        self.assertIsNone(reg["peso_kg"])
        self.assertIsNone(reg["confianca"])

    def test_com_brinco_e_peso_associado(self):
        reg = esquema.registro_api("x", META_COM_BRINCO)
        self.assertEqual((reg["id_animal"], reg["identificacao"]), ("900123", "RFID"))
        self.assertEqual((reg["peso_kg"], reg["associacao"]), (31.0, "eid"))
        self.assertTrue(reg["fila"])

    def test_validador_pega_erros(self):
        bom = esquema.registro_api("x", META_SEM_BRINCO)
        ruim = dict(bom, confianca=1.5, origem_gatilho="ALIEN", extra=1)
        del ruim["inicio"]
        erros = esquema.valida(ruim, self.schema)
        texto = " ".join(erros)
        self.assertIn("faltando: inicio", texto)
        self.assertIn("confianca: acima do máximo", texto)
        self.assertIn("origem_gatilho: valor fora do enum", texto)
        self.assertIn("campo não previsto: extra", texto)

    def test_lista_le_passagens_do_disco_em_ordem(self):
        raiz = tempfile.mkdtemp()
        try:
            passagem(raiz, "2026-12-01/B", META_COM_BRINCO)
            passagem(raiz, "2026-12-01/A", META_SEM_BRINCO)
            regs = esquema.lista(raiz)
            self.assertEqual([r["id"] for r in regs], ["2026-12-01/A", "2026-12-01/B"])
            for r in regs:
                self.assertEqual(esquema.valida(r, self.schema), [])
        finally:
            shutil.rmtree(raiz, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
