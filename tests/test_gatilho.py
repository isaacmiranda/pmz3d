"""Testes do gatilho, dos modos de captura, do manifesto, da compactação e da codificação.

A câmera não é usada: os quadros são alimentados direto no caminho de recepção
(`TofCamera._processa_quadro`), o mesmo que roda com o hardware.

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import gzip
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest

import numpy as np

# o SDK da câmera não existe fora do Pi: um dublê basta para importar o pacote
sys.modules.setdefault("ArducamDepthCamera", types.ModuleType("ArducamDepthCamera"))
for _nome in ("ArducamCamera", "Connection", "FrameType", "Control", "DepthData"):
    setattr(sys.modules["ArducamDepthCamera"], _nome, type(_nome, (), {}))

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)

from pmz3d import calibracao, imagem  # noqa: E402
from pmz3d.camera import TofCamera  # noqa: E402
from pmz3d.compactacao import compactar_arquivo  # noqa: E402
from pmz3d.config import ARQ_META, ARQ_PROF, PRE_S, SAIDA_S  # noqa: E402
from pmz3d.quadro import HDR, codifica_quadro  # noqa: E402

H, W = 180, 240
FPS = 30


def quadro(objeto, x0=80, largura=80, y0=60, altura=60, ruido=0.0, rng=None):
    """Piso a 2000 mm; com objeto, um bloco fica a 1000 mm. Ruído opcional em mm."""
    d = np.full((H, W), 2000.0, np.float32)
    if ruido and rng is not None:
        d += rng.normal(0, ruido, (H, W)).astype(np.float32)
    if objeto:
        d[y0 : y0 + altura, x0 : x0 + largura] = 1000.0
    return d


class Simulacao:
    """Câmera sem hardware, alimentada com quadros sintéticos a 30 fps virtuais."""

    def __init__(self, pasta, seed=0):
        self.cam = TofCamera(4000, pasta, iniciar_camera=False)
        self.rng = np.random.default_rng(seed)
        self.t = 1_800_000_000.0
        self.k = 0

    def quadro(self, objeto, **kw):
        ts = self.t + self.k / FPS
        self.k += 1
        d = quadro(objeto, rng=self.rng, **kw)
        data = HDR.pack(ts, H, W, 0) + np.clip(d, 0, 65535).astype("<u2").tobytes()
        self.cam._processa_quadro(data)
        return ts

    def roteiro(self, trechos):
        """trechos: lista de (segundos, objeto_presente)."""
        for seg, obj in trechos:
            for _ in range(int(round(seg * FPS))):
                self.quadro(obj)

    def encerra(self):
        self.cam.encerrar_gravacoes()


def _manifestos(pasta):
    saida = []
    for dia in sorted(os.listdir(pasta)):
        for p in sorted(os.listdir(os.path.join(pasta, dia))):
            caminho = os.path.join(pasta, dia, p)
            with open(os.path.join(caminho, ARQ_META), encoding="utf-8") as f:
                saida.append((caminho, json.load(f)))
    return saida


class _ComPasta(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def _sim(self, seed=0):
        sim = Simulacao(self.pasta, seed)
        sim.cam.ref = quadro(False)
        sim.cam.set_gatilho(True)
        return sim


class TestGatilho(_ComPasta):
    def test_abre_com_pre_registro_e_fecha_apos_saida(self):
        sim = self._sim()
        sim.roteiro([(4, False), (3, True), (5, False)])
        sim.encerra()
        ((_, m),) = _manifestos(self.pasta)
        self.assertEqual(m["evento"]["origem_gatilho"], "GATILHO_PRESENCA")
        dur = m["captura"]["quadros_salvos"] / FPS
        self.assertGreaterEqual(dur, PRE_S + 3.0 - 0.4)
        self.assertLessEqual(dur, PRE_S + 3.0 + SAIDA_S + 0.5)
        self.assertEqual(m["captura"]["quadros_perdidos"], 0)

    def test_presenca_curta_nao_abre_passagem(self):
        sim = self._sim()
        sim.roteiro([(3, False)])
        sim.quadro(True)
        sim.roteiro([(3, False)])
        sim.encerra()
        self.assertEqual(_manifestos(self.pasta), [])

    def test_gravacao_manual_bloqueia_automatica(self):
        sim = self._sim()
        sim.cam.start()
        sim.roteiro([(1, False), (3, True)])
        self.assertEqual(sim.cam.gatilho.estado, "OCIOSO")
        sim.cam.stop()
        sim.quadro(False)
        sim.encerra()
        ((_, m),) = _manifestos(self.pasta)
        self.assertEqual(m["evento"]["origem_gatilho"], "MANUAL")

    def test_passagens_separadas_geram_duas_sessoes(self):
        sim = self._sim()
        sim.roteiro([(3, False), (3, True), (6, False), (3, True), (4, False)])
        sim.encerra()
        self.assertEqual(len(_manifestos(self.pasta)), 2)

    def test_desligar_encerra_sessao_automatica(self):
        sim = self._sim()
        sim.roteiro([(2, False), (2, True)])
        self.assertEqual(sim.cam.gatilho.estado, "PASSAGEM")
        sim.cam.set_gatilho(False)
        sim.roteiro([(0.2, False)])
        sim.encerra()
        self.assertEqual(len(_manifestos(self.pasta)), 1)

    def test_ligar_sem_piso_vazio_recusa(self):
        sim = Simulacao(self.pasta)
        with self.assertRaises(RuntimeError):
            sim.cam.set_gatilho(True)

    def test_dados_bin_e_manifesto_batem(self):
        sim = self._sim()
        sim.roteiro([(3, False), (3, True), (4, False)])
        sim.encerra()
        ((p, m),) = _manifestos(self.pasta)
        n = m["captura"]["quadros_salvos"]
        prof = np.fromfile(os.path.join(p, ARQ_PROF), dtype="<u2")
        self.assertEqual(prof.size, n * H * W)
        self.assertEqual(len(m["frames"]), n)
        self.assertEqual(int(prof[: H * W].reshape(H, W)[0, 0]), 2000)


class TestMovimento(_ComPasta):
    def test_animal_parado_entra_em_modo_parado_e_reduz_taxa(self):
        sim = self._sim()
        sim.roteiro([(2, False), (10, True), (3, False)])
        sim.encerra()
        ((_, m),) = _manifestos(self.pasta)
        modos = [x["modo"] for x in m["movimento"]["modos"]]
        self.assertIn("PARADO", modos)
        self.assertGreater(m["captura"]["quadros_descartados_por_taxa"], 0)
        self.assertLess(m["captura"]["quadros_salvos"], 2 * 30 + 3 * 30 + 4 * 30)

    def test_volta_ao_movimento_recupera_o_inicio(self):
        sim = self._sim()
        sim.roteiro([(1, False), (6, True)])
        self.assertEqual(sim.cam.gatilho.modo, "PARADO")
        inicio_mov = sim.k / FPS
        for i in range(60):  # 2 px por quadro numa caixa de 40 px
            sim.quadro(True, x0=20 + 2 * i, largura=40)
        fim_mov = sim.k / FPS
        sim.roteiro([(1, False)])
        sim.encerra()
        ((_, m),) = _manifestos(self.pasta)
        modos = [x["modo"] for x in m["movimento"]["modos"]]
        self.assertEqual(modos[-1], "MOVIMENTO")
        self.assertIn("PARADO", modos)
        base = sim.t
        tempos = [f["t"] for f in m["frames"]]
        dentro = [t for t in tempos if inicio_mov + 0.2 <= (t - base) <= fim_mov]
        self.assertGreaterEqual(len(dentro), 0.9 * (fim_mov - inicio_mov - 0.2) * FPS)

    def test_ruido_nao_cria_movimento_falso(self):
        sim = self._sim()
        sim.roteiro([(1, False)])
        for _ in range(int(12 * FPS)):
            sim.quadro(True, ruido=60.0)
        sim.encerra()
        ((_, m),) = _manifestos(self.pasta)
        modos = [x["modo"] for x in m["movimento"]["modos"]]
        self.assertEqual(modos.count("MOVIMENTO"), 1)  # só o modo inicial
        self.assertIn("PARADO", modos)


class TestValidade(_ComPasta):
    def _passagem(self, **kw):
        sim = self._sim()
        sim.roteiro([(1, False)])
        for _ in range(int(4 * FPS)):
            sim.quadro(True, **kw)
        sim.roteiro([(3, False)])
        sim.encerra()
        ((_, m),) = _manifestos(self.pasta)
        return m

    def test_animal_inteiro_no_quadro_e_valido(self):
        m = self._passagem()
        self.assertTrue(m["validade"]["animal_inteiro_no_quadro"])
        self.assertTrue(m["validade"]["passagem_valida"])
        self.assertEqual(m["validade"]["avaliacoes_tocando_borda"], 0)

    def test_animal_cortado_pela_borda_nao_e_valido(self):
        m = self._passagem(x0=0, largura=80)
        self.assertFalse(m["validade"]["animal_inteiro_no_quadro"])
        self.assertFalse(m["validade"]["passagem_valida"])
        self.assertGreater(m["validade"]["avaliacoes_tocando_borda"], 0)


class TestCodificacao(unittest.TestCase):
    """A codificação de um quadro tem de gerar exatamente os bytes do formato documentado."""

    @staticmethod
    def _referencia(depth, conf, ts):
        h, w = depth.shape
        dep16 = np.clip(np.nan_to_num(depth, nan=0.0, posinf=0.0, neginf=0.0), 0, 65535).astype(
            "<u2"
        )
        corpo = HDR.pack(ts, h, w, 1 if conf is not None else 0) + dep16.tobytes()
        if conf is not None:
            corpo += conf.tobytes()
        return corpo

    def test_mesmos_bytes_com_confianca(self):
        rng = np.random.default_rng(7)
        d = rng.uniform(-50, 5000, (H, W)).astype(np.float32)
        d[3, 4] = np.nan
        d[5, 6] = np.inf
        c = rng.uniform(0, 1700, (H, W)).astype("<f4")
        esperado = self._referencia(d.copy(), c, 1.5)
        self.assertEqual(bytes(codifica_quadro(d.copy(), c, 1.5)), esperado)

    def test_mesmos_bytes_sem_confianca(self):
        d = quadro(True)
        self.assertEqual(
            bytes(codifica_quadro(d.copy(), None, 2.0)), self._referencia(d.copy(), None, 2.0)
        )


class TestCompactacao(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def test_compacta_verifica_e_remove_original(self):
        caminho = os.path.join(self.pasta, "prof.bin")
        dados = np.random.default_rng(3).integers(0, 4000, 2_500_000, dtype=np.uint16).tobytes()
        with open(caminho, "wb") as f:
            f.write(dados)
        self.assertTrue(compactar_arquivo(caminho))
        self.assertFalse(os.path.exists(caminho))
        with gzip.open(caminho + ".gz", "rb") as f:
            self.assertEqual(f.read(), dados)

    def test_espera_enquanto_nao_ocioso(self):
        caminho = os.path.join(self.pasta, "x.bin")
        with open(caminho, "wb") as f:
            f.write(b"abc" * 1000)
        estados = iter([False, False, True] + [True] * 100)
        inicio = time.time()
        self.assertTrue(compactar_arquivo(caminho, ocioso=lambda: next(estados)))
        self.assertGreaterEqual(time.time() - inicio, 0.9)


class TestComparacaoCalibracao(unittest.TestCase):
    @staticmethod
    def _entrada(dist, fx):
        return {
            "distancia_regua_mm": dist,
            "fx_com_regua": fx,
            "fy_com_regua": 240.0,
            "objeto_mm": {"largura": 42.0, "altura": 28.0},
        }

    def test_precisa_de_duas_distancias(self):
        c = calibracao.comparar([self._entrada(180, 200.0)], 42.0, 28.0)
        self.assertIn("pelo menos 2", c["veredito"])

    def test_focal_consistente(self):
        hist = [self._entrada(180, 200.0), self._entrada(280, 205.0)]
        c = calibracao.comparar(hist, 42.0, 28.0)
        self.assertLess(c["dispersao_fx_pct"], 10)
        self.assertIn("consistente", c["veredito"])

    def test_focal_varia_com_a_distancia(self):
        hist = [self._entrada(180, 200.0), self._entrada(280, 130.0)]
        c = calibracao.comparar(hist, 42.0, 28.0)
        self.assertGreater(c["dispersao_fx_pct"], 10)
        self.assertIn("varia", c["veredito"])

    def test_ignora_objetos_de_outro_tamanho(self):
        hist = [self._entrada(180, 200.0), self._entrada(280, 201.0)]
        c = calibracao.comparar(hist, 159.99, 74.36)
        self.assertEqual(len(c["linhas"]), 0)


class TestMapa(unittest.TestCase):
    def test_orientacao_180_inverte_a_imagem(self):
        a = np.arange(6).reshape(2, 3)
        b = imagem.orientar(a, {"rot": 180, "fh": False, "fv": False})
        self.assertTrue(np.array_equal(b, a[::-1, ::-1]))

    def test_orientacao_90_troca_dimensoes(self):
        b = imagem.orientar(np.zeros((2, 3)), {"rot": 90, "fh": False, "fv": False})
        self.assertEqual(b.shape, (3, 2))

    def test_validacao_rejeita_valores_invalidos(self):
        self.assertIsNone(imagem.validar_vista({"rot": 45, "fh": False, "fv": False, "filtro": 1}))
        self.assertIsNone(imagem.validar_vista({"rot": 0, "fh": False, "fv": False, "filtro": 2}))
        self.assertIsNotNone(
            imagem.validar_vista({"rot": 270, "fh": True, "fv": False, "filtro": 9})
        )


if __name__ == "__main__":
    unittest.main()


class TestTamanhos(unittest.TestCase):
    def test_bruto_e_redução_a_partir_do_manifesto(self):
        from pmz3d.manifesto import tamanhos

        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta, True)
        n = 10
        with open(os.path.join(pasta, ARQ_PROF), "wb") as f:
            f.write(b"\x00" * (n * H * W * 2))
        meta = {"captura": {"quadros_salvos": n}, "sensor": {"forma": [H, W], "confianca": None}}
        t = tamanhos(meta, pasta)
        self.assertEqual(t["bytes_brutos"], n * H * W * 2)
        self.assertFalse(t["compactada"])
        self.assertEqual(t["reducao_pct"], 0.0)
        # depois de compactar, o disco guarda menos: a redução aparece
        with open(os.path.join(pasta, ARQ_PROF + ".gz"), "wb") as f:
            f.write(b"\x00" * 1000)
        os.remove(os.path.join(pasta, ARQ_PROF))
        t = tamanhos(meta, pasta)
        self.assertTrue(t["compactada"])
        self.assertGreater(t["reducao_pct"], 90)
