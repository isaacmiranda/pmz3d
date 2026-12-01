"""Testes do LiDAR TOFSense: quadro, ressincronização, classificação e eventos do ciclo.

Os quadros são montados a partir do formato do exemplo do fabricante (ver pmz3d/lidar.py).

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.ciclo import ALVO, FRONTEIRA  # noqa: E402
from pmz3d.lidar import (  # noqa: E402
    ANIMAL,
    INVALIDO,
    PISO,
    Decodificador,
    LidarTOFSense,
    MapeadorLidar,
    QuadroInvalido,
    classifica,
    decodifica,
)


def quadro(distancia, valido=True, tempo=0, intensidade=500, id_=1, precisao=0):
    q = bytearray(16)
    q[0], q[1], q[2] = 0x57, 0x00, id_
    q[3:7] = tempo.to_bytes(4, "little")
    q[7:10] = distancia.to_bytes(3, "little")
    q[10] = 1 if valido else 0
    q[11:13] = intensidade.to_bytes(2, "little")
    q[13] = precisao
    q[15] = sum(q[:15]) & 0xFF
    return bytes(q)


class FakePorta:
    def __init__(self, dados):
        self.dados = bytearray(dados)

    def read(self, n):
        pedaco, self.dados = bytes(self.dados[:n]), self.dados[n:]
        return pedaco


class DecodificaTest(unittest.TestCase):
    def test_campos(self):
        r = decodifica(quadro(3300, tempo=123456, intensidade=900, id_=7, precisao=2))
        self.assertEqual(r["distancia_mm"], 3300)
        self.assertEqual(r["tempo_ms"], 123456)
        self.assertEqual(r["intensidade"], 900)
        self.assertEqual(r["id"], 7)
        self.assertEqual(r["precisao_cm"], 2)
        self.assertTrue(r["valido"])

    def test_distancia_de_24_bits(self):
        self.assertEqual(decodifica(quadro(0xABCDE))["distancia_mm"], 0xABCDE)

    def test_soma_errada_recusada(self):
        q = bytearray(quadro(3300))
        q[15] ^= 0x01
        with self.assertRaises(QuadroInvalido):
            decodifica(bytes(q))

    def test_cabecalho_errado_recusado(self):
        q = bytearray(quadro(3300))
        q[0] = 0x58
        with self.assertRaises(QuadroInvalido):
            decodifica(bytes(q))

    def test_tamanho_errado_recusado(self):
        with self.assertRaises(QuadroInvalido):
            decodifica(quadro(3300)[:15])


class DecodificadorTest(unittest.TestCase):
    def test_quadros_em_pedacos(self):
        dec = Decodificador()
        dados = quadro(3300) + quadro(3290)
        out = []
        for i in range(0, len(dados), 5):
            out += dec.alimenta(dados[i : i + 5])
        self.assertEqual([r["distancia_mm"] for r in out], [3300, 3290])

    def test_ressincroniza_depois_de_lixo(self):
        dec = Decodificador()
        out = dec.alimenta(b"\x12\x34\x57" + b"\x99" * 4 + quadro(1500))
        self.assertEqual([r["distancia_mm"] for r in out], [1500])

    def test_descarta_quadro_com_soma_errada_e_segue(self):
        ruim = bytearray(quadro(3300))
        ruim[8] ^= 0xFF
        dec = Decodificador()
        out = dec.alimenta(bytes(ruim) + quadro(3000))
        self.assertEqual([r["distancia_mm"] for r in out], [3000])
        self.assertEqual(dec.descartados, 1)

    def test_cabecalho_partido_entre_chamadas(self):
        dec = Decodificador()
        q = quadro(2000)
        self.assertEqual(dec.alimenta(q[:1]), [])
        self.assertEqual([r["distancia_mm"] for r in dec.alimenta(q[1:])], [2000])


class ClassificaTest(unittest.TestCase):
    def test_piso_animal_invalido(self):
        self.assertEqual(classifica(decodifica(quadro(3300))), PISO)
        self.assertEqual(classifica(decodifica(quadro(3200))), PISO)
        self.assertEqual(classifica(decodifica(quadro(1200))), ANIMAL)
        self.assertEqual(classifica(decodifica(quadro(3300, valido=False))), INVALIDO)
        self.assertEqual(classifica(decodifica(quadro(0))), INVALIDO)


class MapeadorTest(unittest.TestCase):
    def test_animal_gera_alvo_e_piso_depois_gera_fronteira(self):
        m = MapeadorLidar()
        tipos = []
        for ts, d in [(0, 3300), (1, 1200), (1.1, 1100), (2, 3300), (2.1, 3300)]:
            tipos += [e.tipo for e in m.processa(ts, decodifica(quadro(d)))]
        self.assertEqual(tipos, [ALVO, ALVO, FRONTEIRA])

    def test_leitura_invalida_nao_gera_fronteira(self):
        m = MapeadorLidar()
        m.processa(0, decodifica(quadro(1200)))
        self.assertEqual(m.processa(1, decodifica(quadro(0))), [])
        self.assertEqual(m.processa(2, decodifica(quadro(3300)))[0].tipo, FRONTEIRA)


class PortaTest(unittest.TestCase):
    def test_le_quadros_da_porta(self):
        lidar = LidarTOFSense(FakePorta(quadro(1000) + quadro(1001)))
        out = lidar.le_quadros(64)
        self.assertEqual([r["distancia_mm"] for r in out], [1000, 1001])
        self.assertEqual(lidar.le_quadros(64), [])


if __name__ == "__main__":
    unittest.main()
