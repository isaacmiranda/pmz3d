"""Testes do controlador do lote com o simulador de eventos (sem sensores).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import Ciclo  # noqa: E402
from pmz3d.lote import ControladorLote  # noqa: E402
from pmz3d.simulador import CENARIOS, executa  # noqa: E402


class FakeGravador:
    """Registra as chamadas; `ocupado` simula gravação manual em curso."""

    def __init__(self, ocupado=False):
        self.tmp = tempfile.mkdtemp()
        self.ocupado = ocupado
        self.abertos = []
        self.fechados = []
        self._atual = None

    def abrir(self, origem, **_kw):
        if self.ocupado:
            raise RuntimeError("já existe uma gravação em andamento")
        n = len(self.abertos) + 1
        rec = {"origem": origem, "id": n, "dir": os.path.join(self.tmp, str(n))}
        self.abertos.append(rec)
        self._atual = rec
        return f"dia/{rec['id']}"

    def atual(self):
        return self._atual, False

    def fechar(self, rec):
        # como a thread de escrita: o manifesto aparece no disco depois do fechamento
        os.makedirs(rec["dir"], exist_ok=True)
        with open(os.path.join(rec["dir"], "metadata.json"), "w", encoding="utf-8") as f:
            json.dump({"ciclo": rec.get("ciclo")}, f)
        self.fechados.append(rec)
        self._atual = None


def roda(nome, ocupado=False):
    g = FakeGravador(ocupado)
    ctrl = executa(ControladorLote(g, Ciclo()), CENARIOS[nome])
    return ctrl, g


class LoteTest(unittest.TestCase):
    def test_sem_rfid_gera_passagem_unknown_e_fechada_por_saida(self):
        ctrl, g = roda("sem_rfid")
        self.assertEqual(len(g.fechados), 1)
        ciclo = g.fechados[0]["ciclo"]
        self.assertEqual(ciclo["id_animal"], "UNKNOWN")
        self.assertEqual(ciclo["identificacao"], "NENHUMA")
        self.assertEqual(ciclo["fim_motivo"], "saida")
        self.assertEqual(g.abertos[0]["origem"], "CICLO_RADAR_LIDAR")

    def test_dois_sem_rfid_com_fronteira_viram_duas_passagens_ligadas(self):
        ctrl, g = roda("dois_sem_rfid_com_fronteira")
        self.assertEqual(len(g.fechados), 2)
        primeira, segunda = (f["ciclo"] for f in g.fechados)
        self.assertEqual(primeira["fim_motivo"], "fronteira")
        self.assertEqual(primeira["passagem_seguinte"], 2)
        self.assertEqual(segunda["passagem_anterior"], 1)
        # a correção também vale no arquivo gravado da primeira passagem
        with open(os.path.join(g.fechados[0]["dir"], "metadata.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["ciclo"]["passagem_seguinte"], 2)

    def test_dois_sem_rfid_sem_fronteira_separados_pelo_tempo_de_saida(self):
        ctrl, g = roda("dois_sem_rfid_sem_fronteira")
        self.assertEqual(len(g.fechados), 2)
        self.assertEqual([f["ciclo"]["fim_motivo"] for f in g.fechados], ["saida", "saida"])

    def test_fila_com_rfid_marca_fila_e_guarda_epcs(self):
        ctrl, g = roda("rfid_com_fila")
        self.assertEqual(len(g.fechados), 1)
        ciclo = g.fechados[0]["ciclo"]
        self.assertTrue(ciclo["fila"])
        self.assertEqual(ciclo["id_animal"], "A")
        self.assertEqual([e["id_animal"] for e in ciclo["epcs"]], ["A", "B"])

    def test_so_rfid_abre_passagem_e_ignora_repeticao(self):
        ctrl, g = roda("so_rfid")
        self.assertEqual(len(g.abertos), 1)
        self.assertEqual(g.abertos[0]["origem"], "CICLO_RFID")
        self.assertEqual(g.fechados[0]["ciclo"]["epcs"], [{"ts": 0, "id_animal": "A"}])

    def test_gravacao_manual_em_curso_nao_quebra_o_ciclo(self):
        ctrl, g = roda("sem_rfid", ocupado=True)
        self.assertEqual(g.abertos, [])
        self.assertEqual(len(ctrl.nao_gravadas), 1)
        self.assertIn("já existe", ctrl.nao_gravadas[0][1])

    def test_todos_os_cenarios_fecham_tudo(self):
        for nome in CENARIOS:
            with self.subTest(cenario=nome):
                ctrl, g = roda(nome)
                self.assertEqual(len(g.abertos), len(g.fechados))
                self.assertEqual(ctrl._recs, {})


if __name__ == "__main__":
    unittest.main()
