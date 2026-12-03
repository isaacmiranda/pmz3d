"""Testes da gravação estéreo ligada às passagens (com gravador e fonte falsos).

/usr/bin/python3 -m unittest discover -s tests -v
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d import estereo_arquivo as ea  # noqa: E402
from pmz3d.estereo_gravacao import FonteJpegBruto, GravacaoEstereo  # noqa: E402


class FakeGravador:
    def __init__(self, pasta):
        self.pasta = pasta
        self.rec = None

    def atual(self):
        return self.rec, False

    def abre(self, nome):
        self.rec = {"dir": os.path.join(self.pasta, nome)}
        os.makedirs(self.rec["dir"])

    def fecha(self):
        self.rec = None


class FonteFake:
    def __init__(self, quadros):
        self.quadros = list(quadros)

    def __call__(self):
        return self.quadros.pop(0) if self.quadros else None


class GravacaoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_grava_so_durante_a_passagem_e_fecha_o_arquivo(self):
        g = FakeGravador(self.tmp)
        fonte = FonteFake(
            [
                (0.0, b"\xff\xd8a\xff\xd9"),
                (0.033, b"\xff\xd8b\xff\xd9"),
                (0.066, b"\xff\xd8c\xff\xd9"),
            ]
        )
        gr = GravacaoEstereo(fonte, g)
        gr.passo()  # sem passagem: o quadro é descartado
        self.assertEqual(gr.quadros, 0)
        g.abre("p1")
        gr.passo()
        gr.passo()
        self.assertEqual(gr.quadros, 2)
        g.fecha()
        gr.passo()  # passagem terminou: fecha o arquivo
        idx = ea.indice(os.path.join(self.tmp, "p1"))
        self.assertEqual(len(idx), 2)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "p1", "estereo_indice.json")))

    def test_duas_passagens_geram_dois_arquivos(self):
        g = FakeGravador(self.tmp)
        fonte = FonteFake([(0.0, b"\xff\xd8a\xff\xd9"), (1.0, b"\xff\xd8b\xff\xd9")])
        gr = GravacaoEstereo(fonte, g)
        g.abre("p1")
        gr.passo()
        g.fecha()
        g.abre("p2")
        gr.passo()
        gr.fecha()
        self.assertEqual(len(ea.indice(os.path.join(self.tmp, "p1"))), 1)
        self.assertEqual(len(ea.indice(os.path.join(self.tmp, "p2"))), 1)

    def test_fonte_sem_quadro_nao_quebra(self):
        g = FakeGravador(self.tmp)
        gr = GravacaoEstereo(FonteFake([]), g)
        g.abre("p1")
        gr.passo()
        self.assertEqual(gr.quadros, 0)
        gr.fecha()


class FonteBrutaTest(unittest.TestCase):
    class CapFalsa:
        def __init__(self, dados):
            self.dados = dados

        def read(self):
            return (True, self.dados) if self.dados is not None else (False, None)

    def test_devolve_bytes_e_instante(self):
        import numpy as np

        f = FonteJpegBruto(
            self.CapFalsa(np.frombuffer(b"\xff\xd8x\xff\xd9", np.uint8)), lambda: 7.5
        )
        self.assertEqual(f(), (7.5, b"\xff\xd8x\xff\xd9"))

    def test_sem_quadro_devolve_none(self):
        self.assertIsNone(FonteJpegBruto(self.CapFalsa(None), lambda: 0)())


if __name__ == "__main__":
    unittest.main()


class ManifestoEstereoTest(unittest.TestCase):
    def test_manifesto_registra_contagem_estereo(self):
        import tempfile as tf

        from pmz3d import manifesto

        pasta = tf.mkdtemp()
        try:
            g = FakeGravador(pasta)
            gr = GravacaoEstereo(
                FonteFake([(0.0, b"\xff\xd8a\xff\xd9"), (0.033, b"\xff\xd8b\xff\xd9")]), g
            )
            g.abre("p1")
            gr.passo()
            gr.passo()
            from pmz3d.gravador import _novo_registro

            rec = _novo_registro(
                g.rec["dir"], "2026-12-01", "GATILHO_PRESENCA", True, None, 0.0, {}, False
            )
            rec["estereo_quadros"] = gr.quadros
            m = manifesto.montar(rec, 0, None, 1.0, 4000)
            self.assertEqual(m["estereo"]["quadros"], 2)
            self.assertEqual(m["estereo"]["arquivo"], "estereo.bin")
            gr.fecha()
        finally:
            shutil.rmtree(pasta, ignore_errors=True)


class FonteRecusaTest(unittest.TestCase):
    class CapFalsa:
        def __init__(self, quadros):
            self.quadros = list(quadros)

        def read(self):
            if not self.quadros:
                return False, None
            return True, self.quadros.pop(0)

    def test_recusa_quadro_que_nao_e_jpeg(self):
        import numpy as np

        cru = np.frombuffer(b"\x00\x01\x02\x03", np.uint8)
        f = FonteJpegBruto(self.CapFalsa([cru]), lambda: 1.0)
        self.assertIsNone(f())
        self.assertEqual(f.rejeitados, 1)

    def test_recusa_jpeg_truncado(self):
        import numpy as np

        f = FonteJpegBruto(self.CapFalsa([np.frombuffer(b"\xff\xd8abc", np.uint8)]), lambda: 1.0)
        self.assertIsNone(f())
        self.assertEqual(f.rejeitados, 1)


class LacoTest(unittest.TestCase):
    def test_laco_para_no_evento_e_conta_erros(self):
        import threading

        from pmz3d.estereo_gravacao import laco

        class Grav:
            def __init__(self):
                self.n = 0

            def passo(self):
                self.n += 1
                if self.n == 2:
                    raise RuntimeError("quadro ruim")
                if self.n == 4:
                    parar.set()

        parar = threading.Event()
        g = Grav()
        erros = laco(g, parar, 0.001)
        self.assertEqual(erros, 1)
        self.assertEqual(g.n, 4)


class InicioEstereoTest(unittest.TestCase):
    def test_desligado_nao_abre_a_camera(self):
        import server
        from pmz3d import config as cfg

        antigo = cfg.ESTEREO_HABILITADO
        cfg.ESTEREO_HABILITADO = False
        try:
            self.assertIsNone(server.inicia_estereo(object(), None, None))
        finally:
            cfg.ESTEREO_HABILITADO = antigo

    def test_padrao_e_desligado(self):
        from pmz3d import config as cfg

        self.assertFalse(cfg.ESTEREO_HABILITADO)


class GravacaoLimiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_limite_por_passagem_corta_quadros_sem_fechar_a_passagem(self):
        g = FakeGravador(self.tmp)
        jpg = b"\xff\xd8" + b"x" * 100 + b"\xff\xd9"  # 104 bytes
        tamanho_registro = ea.TAM_CABECALHO + len(jpg)
        # cabe exatamente dois registros
        fonte = FonteFake([(0.0, jpg), (0.1, jpg), (0.2, jpg), (0.3, jpg)])
        gr = GravacaoEstereo(fonte, g, limite_bytes=2 * tamanho_registro)
        gr.passo()  # sem passagem
        g.abre("p1")
        for _ in range(4):
            gr.passo()
        self.assertEqual(gr.quadros, 2)
        self.assertEqual(gr.cortados, 2)
        self.assertEqual(g.rec["estereo_cortados"], 2)
        gr.passo()  # passagem continua aberta; sem quadro, nada muda
        self.assertEqual(gr.cortados, 2)

    def test_limite_reinicia_em_nova_passagem(self):
        g = FakeGravador(self.tmp)
        jpg = b"\xff\xd8" + b"x" * 100 + b"\xff\xd9"
        tamanho_registro = ea.TAM_CABECALHO + len(jpg)
        fonte = FonteFake([(0.0, jpg)] * 4)
        gr = GravacaoEstereo(fonte, g, limite_bytes=tamanho_registro)
        g.abre("p1")
        gr.passo()  # grava 1 quadro (cabe no limite)
        gr.passo()  # estoura: corta
        self.assertEqual(gr.cortados, 1)
        g.fecha()
        gr.passo()  # fecha p1
        g.abre("p2")
        gr.passo()  # nova passagem: contagem zera e grava de novo
        self.assertEqual(gr.quadros, 1)
        self.assertEqual(gr.cortados, 0)


class FonteReconectavelTest(unittest.TestCase):
    """Reconexão da câmera GXIVISION (sem câmera real: aberturas e leituras falsas)."""

    class Relogio:
        def __init__(self):
            self.t = 0.0

        def __call__(self):
            return self.t

    class Cap:
        def __init__(self, quadros, log):
            self.quadros = list(quadros)
            self.log = log
            self.liberada = False

        def read(self):
            self.log.append("read")
            if not self.quadros:
                return False, None
            return True, self.quadros.pop(0)

        def release(self):
            self.liberada = True

    def _jpeg(self, nome=b"a"):
        import numpy as np

        return np.frombuffer(b"\xff\xd8" + nome + b"\xff\xd9", np.uint8)

    def test_reabre_depois_de_falhas_seguidas_e_conta_reconexao(self):
        from pmz3d.estereo_gravacao import FonteReconectavel

        relogio = self.Relogio()
        caps = []
        log = []

        def abre(dispositivo):
            # 1ª captura cai (só falha); a 2ª entrega quadros
            cap = self.Cap([] if not caps else [self._jpeg(b"x")], log)
            caps.append(cap)
            return cap

        f = FonteReconectavel(
            "dev", relogio, abre=abre, falhas_ate_reabrir=3, espera_s=2, log=lambda m: None
        )
        self.assertIsNone(f())  # abre a 1ª (sem quadros): falha 1
        self.assertIsNone(f())  # falha 2
        self.assertIsNone(f())  # falha 3: fecha
        self.assertTrue(caps[0].liberada)
        self.assertIsNone(f())  # ainda dentro da espera de 2 s
        relogio.t = 2.0
        item = f()  # reabre e lê o quadro
        self.assertIsNotNone(item)
        self.assertEqual(len(caps), 2)
        self.assertEqual(f.reconexoes, 1)

    def test_falha_de_abertura_espera_e_tenta_de_novo(self):
        from pmz3d.estereo_gravacao import FonteReconectavel

        relogio = self.Relogio()
        tentativas = []

        def abre(dispositivo):
            tentativas.append(relogio.t)
            if len(tentativas) < 3:
                raise OSError("sem câmera")
            return self.Cap([self._jpeg()], [])

        f = FonteReconectavel("dev", relogio, abre=abre, espera_s=5, log=lambda m: None)
        self.assertIsNone(f())  # 1ª tentativa falha
        self.assertIsNone(f())  # ainda na espera: nem tenta
        self.assertEqual(len(tentativas), 1)
        relogio.t = 5.0
        self.assertIsNone(f())  # 2ª tentativa falha
        relogio.t = 10.0
        self.assertIsNotNone(f())  # 3ª tentativa abre e lê
        self.assertEqual(tentativas, [0.0, 5.0, 10.0])
        self.assertEqual(f.reconexoes, 0)  # a primeira abertura bem-sucedida não conta

    def test_quadro_que_nao_e_jpeg_nao_reabre_a_camera(self):
        import numpy as np

        from pmz3d.estereo_gravacao import FonteReconectavel

        aberturas = []
        cru = np.frombuffer(b"\x00\x01", np.uint8)

        def abre(dispositivo):
            aberturas.append(1)
            return self.Cap([cru, cru, self._jpeg()], [])

        f = FonteReconectavel(
            "dev", self.Relogio(), abre=abre, falhas_ate_reabrir=1, log=lambda m: None
        )
        self.assertIsNone(f())
        self.assertIsNone(f())
        self.assertIsNotNone(f())
        self.assertEqual(f.rejeitados, 2)
        self.assertEqual(len(aberturas), 1)
