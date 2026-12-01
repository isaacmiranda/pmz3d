"""Testes do radar HLK-LD2450: relatório, sinal, ressincronização, comandos e corredor.

Os quadros são montados com a convenção de sinal do fabricante (bit 15 = positivo).

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import ALVO  # noqa: E402
from pmz3d.radar import (  # noqa: E402
    COMANDO_ENTRA_CONFIG,
    COMANDO_MULTI_ALVO,
    COMANDO_SAI_CONFIG,
    DecodificadorRadar,
    MapeadorRadar,
    RadarLD2450,
    comando_baud,
    decodifica_relatorio,
    no_corredor,
)


def codifica(valor):
    """int com sinal -> 16 bits na convenção do fabricante (bit 15 = positivo)."""
    if valor >= 0:
        return 0x8000 | valor
    return -valor & 0x7FFF


def alvo_bytes(x, y, v=0, res=0):
    out = bytearray()
    for campo in (codifica(x), codifica(y), codifica(v)):
        out += campo.to_bytes(2, "little")
    out += res.to_bytes(2, "little")
    return bytes(out)


def relatorio(alvos):
    """alvos: lista de até três tuplas (x, y, v, res) ou None para vazio."""
    corpo = bytearray()
    for i in range(3):
        a = alvos[i] if i < len(alvos) else None
        corpo += alvo_bytes(*a) if a else bytes(8)
    return bytes.fromhex("AA FF 03 00") + bytes(corpo) + bytes.fromhex("55 CC")


class FakePorta:
    def __init__(self, dados=b""):
        self.dados = bytearray(dados)
        self.escrito = []

    def read(self, n):
        pedaco, self.dados = bytes(self.dados[:n]), self.dados[n:]
        return pedaco

    def write(self, b):
        self.escrito.append(bytes(b))


class RelatorioTest(unittest.TestCase):
    def test_sinal_do_fabricante(self):
        alvos = decodifica_relatorio(relatorio([(782, 1713, -30, 100)]))
        self.assertEqual((alvos[0]["x_mm"], alvos[0]["y_mm"]), (782, 1713))
        self.assertEqual(alvos[0]["velocidade_cm_s"], -30)
        self.assertEqual(alvos[0]["resolucao_mm"], 100)
        self.assertTrue(alvos[0]["ativo"])

    def test_negativo_com_bit_de_sinal_desligado(self):
        self.assertEqual(decodifica_relatorio(relatorio([(-500, 2000)]))[0]["x_mm"], -500)

    def test_alvos_vazios_nao_ativos(self):
        alvos = decodifica_relatorio(relatorio([(100, 3000, 0, 50)]))
        self.assertTrue(alvos[0]["ativo"])
        self.assertFalse(alvos[1]["ativo"])
        self.assertFalse(alvos[2]["ativo"])

    def test_cauda_errada_recusada(self):
        r = bytearray(relatorio([]))
        r[28] = 0
        with self.assertRaises(ValueError):
            decodifica_relatorio(bytes(r))


class DecodificadorRadarTest(unittest.TestCase):
    def test_relatorios_em_pedacos_e_com_lixo(self):
        dados = b"\x00\x12" + relatorio([(100, 2000)]) + relatorio([(-200, 3000)])
        dec = DecodificadorRadar()
        out = []
        for i in range(0, len(dados), 7):
            out += dec.alimenta(dados[i : i + 7])
        self.assertEqual([r[0]["x_mm"] for r in out], [100, -200])

    def test_relatorio_truncado_espera_mais_bytes(self):
        dec = DecodificadorRadar()
        r = relatorio([(100, 2000)])
        self.assertEqual(dec.alimenta(r[:20]), [])
        self.assertEqual(len(dec.alimenta(r[20:])), 1)


class CorredorTest(unittest.TestCase):
    def test_alvo_dentro_do_corredor_gera_alvo(self):
        m = MapeadorRadar()
        ev = m.processa(1.0, decodifica_relatorio(relatorio([(200, 3000)])))
        self.assertEqual([e.tipo for e in ev], [ALVO])

    def test_alvo_fora_da_faixa_ou_alcance_nao_conta(self):
        self.assertFalse(no_corredor(decodifica_relatorio(relatorio([(1500, 3000)]))[0]))
        self.assertFalse(no_corredor(decodifica_relatorio(relatorio([(0, 9000)]))[0]))
        self.assertFalse(no_corredor(decodifica_relatorio(relatorio([(0, -500)]))[0]))
        self.assertEqual(
            MapeadorRadar().processa(1.0, decodifica_relatorio(relatorio([(1500, 3000)]))), []
        )


class ComandosTest(unittest.TestCase):
    def test_comandos_conferem_com_o_protocolo(self):
        self.assertEqual(
            COMANDO_ENTRA_CONFIG.hex(" ").upper(),
            "FD FC FB FA 04 00 FF 00 01 00 04 03 02 01",
        )
        self.assertEqual(COMANDO_SAI_CONFIG.hex(" ").upper(), "FD FC FB FA 02 00 FE 00 04 03 02 01")
        self.assertEqual(COMANDO_MULTI_ALVO.hex(" ").upper(), "FD FC FB FA 02 00 90 00 04 03 02 01")

    def test_baud_usa_indice_da_tabela(self):
        self.assertEqual(comando_baud(256000)[8:10], bytes([6, 0]))  # índice 6 da tabela
        with self.assertRaises(ValueError):
            comando_baud(300000)

    def test_envia_pela_porta(self):
        porta = FakePorta()
        RadarLD2450(porta).envia(COMANDO_ENTRA_CONFIG)
        self.assertEqual(porta.escrito, [COMANDO_ENTRA_CONFIG])

    def test_le_relatorios_da_porta(self):
        radar = RadarLD2450(FakePorta(relatorio([(100, 2000)])))
        self.assertEqual(radar.le_relatorios()[0][0]["y_mm"], 2000)


if __name__ == "__main__":
    unittest.main()
