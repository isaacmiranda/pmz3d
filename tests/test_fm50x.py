"""Testes do leitor FM-50x: CRC, EPC, comandos, respostas, trava de antena e eventos.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import LEITURA  # noqa: E402
from pmz3d.fm50x import (  # noqa: E402
    ErroLeitor,
    FM50x,
    MapeadorRFID,
    crc16_genibus,
    interpreta_epc,
    monta_comando,
)
from pmz3d.rfid import AntenaNaoConfigurada  # noqa: E402

ANTENA = {"ganho_dbi": 5.0}


def com_crc(pc_epc_hex):
    crc = format(crc16_genibus(bytes.fromhex(pc_epc_hex)), "04X")
    return pc_epc_hex + crc


class FakePorta:
    """Devolve a resposta preparada para cada comando enviado (uma por escrita)."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.escritas = []
        self._buf = bytearray()

    def write(self, b):
        self.escritas.append(bytes(b))
        self._buf += self.respostas.pop(0) if self.respostas else b"\n?\r\n"

    def read(self, n):
        pedaco, self._buf = bytes(self._buf[:n]), self._buf[n:]
        return pedaco


def resposta(texto):
    return b"\n" + texto.encode("ascii") + b"\r\n"


class CrcTest(unittest.TestCase):
    def test_vetor_de_verificacao(self):
        self.assertEqual(crc16_genibus(b"123456789"), 0xD64E)

    def test_epc_com_crc_correto(self):
        epc_completo = com_crc("3000E28068940000402C6FE0A11E")
        self.assertEqual(interpreta_epc(epc_completo), "E28068940000402C6FE0A11E")

    def test_crc_errado_recusado(self):
        epc = com_crc("3000E28068940000402C6FE0A11E")
        ruim = epc[:-1] + ("0" if epc[-1] != "0" else "1")
        with self.assertRaises(ErroLeitor):
            interpreta_epc(ruim)

    def test_tamanho_nao_confere_com_pc(self):
        with self.assertRaises(ErroLeitor):
            interpreta_epc(com_crc("3000E28068")[:-4])  # faltou metade do EPC


class ComandoTest(unittest.TestCase):
    def test_formato_do_comando(self):
        self.assertEqual(monta_comando("N5,01"), b"\nN5,01\r")

    def test_identificacao(self):
        porta = FakePorta([resposta("S01234567")])
        self.assertEqual(FM50x(porta, ANTENA).id_leitor(), "01234567")
        self.assertEqual(porta.escritas, [b"\nS\r"])

    def test_resposta_com_x_e_erro(self):
        porta = FakePorta([resposta("X")])
        with self.assertRaisesRegex(ErroLeitor, "não reconhecido"):
            FM50x(porta, ANTENA).id_leitor()

    def test_sem_resposta_levanta_erro(self):
        porta = FakePorta([b""])
        with self.assertRaises(ErroLeitor):
            FM50x(porta, ANTENA).id_leitor()

    def test_configura_regiao_us_e_potencia(self):
        porta = FakePorta([resposta("N501"), resposta("N1" + "19")])
        FM50x(porta, ANTENA, regiao="US", potencia_dbm=25).configura()
        self.assertEqual(porta.escritas, [b"\nN5,01\r", b"\nN1,19\r"])

    def test_potencia_fora_da_faixa(self):
        with self.assertRaises(ValueError):
            FM50x(FakePorta([]), ANTENA).define_potencia(30)

    def test_baud_fora_da_tabela(self):
        with self.assertRaises(ValueError):
            FM50x(FakePorta([]), ANTENA).define_baud(9999)


class LeituraTest(unittest.TestCase):
    def test_sem_tag_devolve_none(self):
        porta = FakePorta([resposta("Q")])
        self.assertIsNone(FM50x(porta, ANTENA).le_epc())

    def test_com_tag_devolve_epc(self):
        epc = com_crc("3000E28068940000402C6FE0A11E")
        porta = FakePorta([resposta("Q" + epc)])
        self.assertEqual(FM50x(porta, ANTENA).le_epc(), "E28068940000402C6FE0A11E")

    def test_leitura_multipla(self):
        a = com_crc("3000E28068940000402C6FE0A11E")
        b = com_crc("3000E2806894000040000001ABCD")
        porta = FakePorta([resposta("U" + a + "") + resposta("U" + b) + resposta("U")])
        epcs = FM50x(porta, ANTENA).le_varios()
        self.assertEqual(epcs, ["E28068940000402C6FE0A11E", "E2806894000040000001ABCD"])

    def test_mapeador_gera_leitura_do_ciclo(self):
        ev = MapeadorRFID().processa(5.0, ["ABC"])
        self.assertEqual((ev[0].tipo, ev[0].epc, ev[0].ts), (LEITURA, "ABC", 5.0))


class AntenaTest(unittest.TestCase):
    def test_sem_antena_nao_constroi_o_leitor(self):
        with self.assertRaises(AntenaNaoConfigurada):
            FM50x(FakePorta([]), None)

    def test_antena_de_5_dbi_constroi(self):
        self.assertEqual(FM50x(FakePorta([]), ANTENA).antena["ganho_dbi"], 5.0)


if __name__ == "__main__":
    unittest.main()
