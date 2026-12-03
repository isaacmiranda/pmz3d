"""Testes da escolha de destino (SSD USB com cartão SD de reserva) e da antena do RFID.

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d.armazenamento import escolhe_destino, montagens_usb  # noqa: E402
from pmz3d.config import RFID_ANTENA_GANHO_DBI  # noqa: E402
from pmz3d.rfid import LeitorRFID, exige_antena  # noqa: E402

SO_SD = """\
/dev/root / ext4 rw,noatime 0 0
/dev/mmcblk0p1 /boot/firmware vfat rw 0 0
"""
COM_SSD = SO_SD + "/dev/sda1 /media/pi/SSD ext4 rw,nosuid 0 0\n"
SSD_SOMENTE_LEITURA = SO_SD + "/dev/sda1 /media/pi/SSD ext4 ro 0 0\n"
PENDRIVE_NTFS_COM_ESPACO = SO_SD + "/dev/sdb1 /media/pi/Meu\\040Disco ntfs rw 0 0\n"
PADRAO = "/home/pi/tof_capturas"


def tudo_gravavel(_caminho, _modo):
    return True


def nada_gravavel(_caminho, _modo):
    return False


class DestinoTest(unittest.TestCase):
    def test_sem_ssd_usa_cartao(self):
        self.assertEqual(escolhe_destino(PADRAO, SO_SD, tudo_gravavel), (PADRAO, "SD"))

    def test_com_ssd_gravavel_usa_ssd(self):
        pasta, tipo = escolhe_destino(PADRAO, COM_SSD, tudo_gravavel)
        self.assertEqual((pasta, tipo), ("/media/pi/SSD/tof_capturas", "SSD"))

    def test_ssd_somente_leitura_cai_para_cartao(self):
        self.assertEqual(
            escolhe_destino(PADRAO, SSD_SOMENTE_LEITURA, nada_gravavel), (PADRAO, "SD")
        )

    def test_cartao_sd_nunca_e_tratado_como_usb(self):
        self.assertEqual(montagens_usb(SO_SD), [])

    def test_espaco_escapado_no_caminho(self):
        self.assertEqual(montagens_usb(PENDRIVE_NTFS_COM_ESPACO), ["/media/pi/Meu Disco"])

    def test_sistema_de_arquivos_nao_suportado_e_ignorado(self):
        texto = SO_SD + "/dev/sda1 /media/pi/X iso9660 ro 0 0\n"
        self.assertEqual(montagens_usb(texto), [])

    def test_texto_vazio_e_linhas_curtas(self):
        self.assertEqual(montagens_usb(""), [])
        self.assertEqual(montagens_usb("lixo\n"), [])


class AntenaTest(unittest.TestCase):
    def test_antena_padrao_do_projeto_e_valida(self):
        self.assertEqual(RFID_ANTENA_GANHO_DBI, 5.0)
        leitor = LeitorRFID("/dev/ttyUSB0", antena={"ganho_dbi": RFID_ANTENA_GANHO_DBI})
        self.assertEqual(leitor.ganho_dbi, 5.0)
        self.assertEqual(exige_antena({"ganho_dbi": RFID_ANTENA_GANHO_DBI}), 5.0)


if __name__ == "__main__":
    unittest.main()
