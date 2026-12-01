"""Testes do monitor de bateria em segundo plano (laço de leitura e ação de corte).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.bateria import monitora  # noqa: E402
from pmz3d.energia import MonitorBateria  # noqa: E402


class LeitorFalso:
    """Devolve as tensões da lista, repetindo a última. None simula falha do barramento."""

    def __init__(self, tensoes, relogio):
        self.tensoes = list(tensoes)
        self.relogio = relogio
        self.monitor = MonitorBateria(corte_v=10.8, corte_s=60)

    def passo(self):
        v = self.tensoes.pop(0) if len(self.tensoes) > 1 else self.tensoes[0]
        if v is None:
            raise OSError("barramento ocupado")
        return v, self.monitor.leitura(self.relogio(), v)


class Relogio:
    """Evento de parada que avança o tempo a cada espera, em vez de dormir."""

    def __init__(self, passo_s=0.0, ao_esperar=None):
        self.evento = threading.Event()
        self.t = 0.0
        self.passo_s = passo_s
        self.ao_esperar = ao_esperar

    def is_set(self):
        return self.evento.is_set()

    def set(self):
        self.evento.set()

    def wait(self, timeout=None):
        self.t += self.passo_s
        if self.ao_esperar:
            self.ao_esperar(self)
        return self.evento.is_set()


def semlog(*_a, **_k):
    pass


class MonitoraTest(unittest.TestCase):
    def test_bateria_boa_roda_ate_a_parada_sem_acionar(self):
        chamadas = []
        parar = Relogio(ao_esperar=lambda r: r.set() if r.t >= 0 else None)
        out = monitora(
            LeitorFalso([12.0], lambda: parar.t),
            lambda: chamadas.append(1),
            parar,
            intervalo_s=0,
            log=semlog,
        )
        self.assertIsNone(out)
        self.assertEqual(chamadas, [])

    def test_subtensao_prolongada_aciona_a_acao_uma_vez(self):
        chamadas = []
        parar = Relogio(passo_s=30.0)
        out = monitora(
            LeitorFalso([10.5], lambda: parar.t),
            lambda: chamadas.append(1),
            parar,
            intervalo_s=0,
            log=semlog,
        )
        self.assertAlmostEqual(out, 10.5)
        self.assertEqual(chamadas, [1])

    def test_falha_de_leitura_nao_derruba_o_laco(self):
        registros = []
        parar = Relogio(ao_esperar=lambda r: r.set() if registros else None)
        monitora(
            LeitorFalso([None, 12.0], lambda: parar.t),
            lambda: None,
            parar,
            intervalo_s=0,
            log=lambda *a, **k: registros.append(a),
        )
        self.assertTrue(registros, "a falha deve ser registrada")


if __name__ == "__main__":
    unittest.main()
