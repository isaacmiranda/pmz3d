"""Testes da ferramenta de sondagem (tools/sondagem.py) com porta falsa, sem sensor.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import os
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tools"))

import sondagem  # noqa: E402


def quadro_lidar(distancia):
    q = bytearray(16)
    q[0], q[1], q[2] = 0x57, 0x00, 1
    q[7:10] = distancia.to_bytes(3, "little")
    q[10] = 1
    q[15] = sum(q[:15]) & 0xFF
    return bytes(q)


def codifica(v):
    return (0x8000 | v) if v >= 0 else (-v & 0x7FFF)


def relatorio(x, y):
    alvo = codifica(x).to_bytes(2, "little") + codifica(y).to_bytes(2, "little")
    alvo += (0).to_bytes(2, "little") + (100).to_bytes(2, "little")
    return bytes.fromhex("AA FF 03 00") + alvo + bytes(16) + bytes.fromhex("55 CC")


class PortaFalsa:
    def __init__(self, dados):
        self.dados = bytearray(dados)

    def read(self, n):
        pedaco, self.dados = bytes(self.dados[:n]), self.dados[n:]
        return pedaco


class SondagemTest(unittest.TestCase):
    def roda(self, fn, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn(*args)
        return buf.getvalue()

    def test_lidar_mostra_piso_e_animal(self):
        porta = PortaFalsa(quadro_lidar(3300) + quadro_lidar(1200))
        saida = self.roda(sondagem.sonda_lidar, porta, 0.2)
        self.assertIn("3300 mm  valido=True  piso", saida)
        self.assertIn("1200 mm  valido=True  animal", saida)
        self.assertIn("2 leituras", saida)

    def test_radar_mostra_alvo_no_corredor(self):
        porta = PortaFalsa(relatorio(200, 3000))
        saida = self.roda(sondagem.sonda_radar, porta, 0.2)
        self.assertIn("(200, 3000, v=0)", saida)
        self.assertIn("[no corredor]", saida)

    def test_radar_sem_alvo(self):
        vazio = bytes.fromhex("AA FF 03 00") + bytes(24) + bytes.fromhex("55 CC")  # alvos zerados
        porta = PortaFalsa(vazio)
        saida = self.roda(sondagem.sonda_radar, porta, 0.2)
        self.assertIn("sem alvo", saida)

    def test_porta_vazia_termina(self):
        saida = self.roda(sondagem.sonda_lidar, PortaFalsa(b""), 0.05)
        self.assertIn("0 leituras", saida)


if __name__ == "__main__":
    unittest.main()
