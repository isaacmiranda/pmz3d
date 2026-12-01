"""Testes da máquina de estados do ciclo do lote (função pura, sem hardware).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import (  # noqa: E402
    ALVO,
    ECONOMIA,
    FRONTEIRA,
    LEITURA,
    PRONTO,
    Ciclo,
    Evento,
    campos_para_manifesto,
)


def ev(ts, tipo, epc=None):
    return Evento(ts=ts, tipo=tipo, epc=epc)


class CicloTest(unittest.TestCase):
    def test_comeca_em_economia_e_acorda_com_alvo(self):
        c = Ciclo()
        self.assertEqual(c.modo, ECONOMIA)
        acoes = c.processa(ev(0, ALVO))
        self.assertEqual(c.modo, PRONTO)
        self.assertIn(("modo", 0, PRONTO), acoes)
        self.assertEqual(acoes[-1][0], "abre")

    def test_tick_entra_em_economia_apos_inatividade(self):
        c = Ciclo(t_inativo=120)
        c.processa(ev(0, ALVO))
        c.processa(ev(1, FRONTEIRA))
        self.assertEqual(c.tick(100), [])
        self.assertEqual(c.modo, PRONTO)
        self.assertEqual(c.tick(121), [("modo", 121, ECONOMIA)])
        self.assertEqual(c.modo, ECONOMIA)

    def test_nao_entra_em_economia_com_passagem_aberta(self):
        c = Ciclo(t_inativo=10, saida=3)
        c.processa(ev(0, ALVO))
        c.tick(2)  # dentro do tempo de saída: passagem continua aberta
        self.assertEqual(c.modo, PRONTO)
        self.assertIsNotNone(c.aberta)

    def test_saida_fecha_passagem_sem_fronteira_e_sem_rfid(self):
        c = Ciclo(t_inativo=10, saida=3)
        c.processa(ev(0, ALVO))
        acoes = c.tick(3)
        self.assertIn(("fecha", 3, 1), acoes)
        self.assertIsNone(c.aberta)
        self.assertEqual(c.passagens[0].fim_motivo, "saida")
        self.assertEqual(c.tick(12)[-1], ("modo", 12, ECONOMIA))

    def test_sem_rfid_passagem_valida_com_id_unknown(self):
        c = Ciclo(saida=3)
        c.processa(ev(0, ALVO))
        c.processa(ev(1, ALVO))  # animal continua detectado: não fecha
        c.tick(3.5)  # 2,5 s desde o último alvo: ainda aberta
        self.assertIsNone(c.passagens[0].fim)
        c.tick(4.5)  # 3,5 s desde o último alvo: saída
        p = c.passagens[0]
        self.assertEqual((p.inicio, p.fim), (0, 4.5))
        campos = campos_para_manifesto(p)
        self.assertEqual(campos["id_animal"], "UNKNOWN")
        self.assertEqual(campos["identificacao"], "NENHUMA")
        self.assertEqual(campos["fim_motivo"], "saida")
        self.assertEqual(campos["epcs"], [])

    def test_com_rfid_id_vem_do_epc(self):
        c = Ciclo()
        c.processa(ev(0, ALVO))
        c.processa(ev(1, LEITURA, "A"))
        campos = campos_para_manifesto(c.passagens[0])
        self.assertEqual((campos["id_animal"], campos["identificacao"]), ("A", "RFID"))

    def test_leitura_com_passagem_aberta_nao_abre_outra(self):
        c = Ciclo()
        c.processa(ev(0, ALVO))
        acoes = c.processa(ev(1, LEITURA, "A"))
        self.assertEqual(len(c.passagens), 1)
        self.assertEqual(c.passagens[0].epcs, [(1, "A")])
        self.assertEqual(acoes, [("le", 1, 1, "A")])

    def test_leitura_sem_passagem_abre_passagem(self):
        c = Ciclo()
        c.processa(ev(0, ALVO))
        c.processa(ev(1, FRONTEIRA))
        c.processa(ev(10, LEITURA, "A"))
        self.assertEqual(len(c.passagens), 2)
        self.assertEqual(c.passagens[1].motivo, "leitura")

    def test_leitura_acorda_de_economia(self):
        c = Ciclo()
        acoes = c.processa(ev(0, LEITURA, "A"))
        self.assertEqual(c.modo, PRONTO)
        self.assertEqual(acoes[0], ("modo", 0, PRONTO))

    def test_debounce_ignora_mesmo_epc_em_janela(self):
        c = Ciclo(debounce=4)
        c.processa(ev(0, ALVO))
        c.processa(ev(1, FRONTEIRA))
        c.processa(ev(2, LEITURA, "A"))  # abre passagem 2
        c.processa(ev(3, FRONTEIRA))
        acoes = c.processa(ev(5, LEITURA, "A"))  # 3 s depois: dentro da janela
        self.assertEqual(acoes, [])
        self.assertEqual(len(c.passagens), 2)
        c.processa(ev(10, LEITURA, "A"))  # fora da janela: abre de novo
        self.assertEqual(len(c.passagens), 3)

    def test_epc_novo_na_mesma_passagem_marca_fila(self):
        c = Ciclo()
        c.processa(ev(0, ALVO))
        c.processa(ev(1, LEITURA, "A"))
        self.assertFalse(c.passagens[0].fila)
        c.processa(ev(2, LEITURA, "B"))
        self.assertTrue(c.passagens[0].fila)
        self.assertEqual(len(c.passagens), 1)

    def test_fronteira_divide_passagens_e_liga_as_duas(self):
        c = Ciclo()
        c.processa(ev(0, ALVO))
        c.processa(ev(1, LEITURA, "A"))
        acoes = c.processa(ev(2, FRONTEIRA))
        self.assertIn(("fecha", 2, 1), acoes)
        self.assertIsNone(c.aberta)
        c.processa(ev(3, ALVO))
        p1, p2 = c.passagens
        self.assertEqual((p1.fim, p2.inicio), (2, 3))
        self.assertEqual((p2.anterior, p1.seguinte), (1, 2))

    def test_fronteira_sem_passagem_nao_faz_nada(self):
        c = Ciclo()
        self.assertEqual(c.processa(ev(0, FRONTEIRA)), [("modo", 0, PRONTO)])
        self.assertEqual(c.passagens, [])

    def test_tipo_invalido_e_leitura_sem_epc_levantam_erro(self):
        c = Ciclo()
        with self.assertRaises(ValueError):
            c.processa(ev(0, "estranho"))
        with self.assertRaises(ValueError):
            c.processa(ev(0, LEITURA, None))


if __name__ == "__main__":
    unittest.main()
