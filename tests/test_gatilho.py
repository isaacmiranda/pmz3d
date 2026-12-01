"""Testes da máquina de estados do gatilho, dos modos de movimento e dos manifestos.

A câmera (ArducamDepthCamera) e o OpenCV são substituídos por dublês, então
nada aqui toca hardware. Rode com:

    /usr/bin/python3 -m unittest discover -s tests -v
"""

import json
import os
import queue
import shutil
import sys
import tempfile
import threading
import types
import unittest

import numpy as np

# ---------- dublês de cv2 e da câmera (antes de importar o servidor) ----------

cv2_falso = types.ModuleType("cv2")
cv2_falso.setNumThreads = lambda n: None
cv2_falso.IMWRITE_JPEG_QUALITY = 1
cv2_falso.COLORMAP_RAINBOW = 2
cv2_falso.INTER_NEAREST = 0
sys.modules.setdefault("cv2", cv2_falso)

ac_falso = types.ModuleType("ArducamDepthCamera")
for nome in ("ArducamCamera", "Connection", "FrameType", "Control", "DepthData"):
    setattr(ac_falso, nome, type(nome, (), {}))
sys.modules.setdefault("ArducamDepthCamera", ac_falso)

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
import server as S  # noqa: E402

H, W = 180, 240
FPS = 30


def quadro(objeto, x0=80, largura=80, y0=60, altura=60, ruido=0.0, rng=None):
    """Piso a 2000 mm; com objeto, um bloco fica a 1000 mm. Ruído opcional em mm."""
    d = np.full((H, W), 2000.0, np.float32)
    if ruido and rng is not None:
        d += rng.normal(0, ruido, (H, W)).astype(np.float32)
    if objeto:
        d[y0:y0 + altura, x0:x0 + largura] = 1000.0
    return d


class Simulacao:
    """Câmera sem hardware. Passa cada quadro pelo mesmo caminho da thread de recepção."""

    def __init__(self, pasta, seed=0):
        cam = S.TofCamera.__new__(S.TofCamera)
        cam.out_dir = pasta
        cam.save_png = False
        cam.range = 4000
        cam.lock = threading.Lock()
        cam.cond = threading.Condition(cam.lock)
        cam.view = dict(S.VISTA_PADRAO)
        cam.hist = S.deque(maxlen=S.HIST_MAX)
        cam.ref = None
        cam._cache = None
        cam.depth_last = None
        cam.frames_total = 0
        cam.fps = float(FPS)
        cam.rec = None
        cam.stop_flag = False
        cam.write_q = queue.Queue(maxsize=100000)
        cam.gatilho_auto = False
        cam.estado = "OCIOSO"
        cam.modo = "MOVIMENTO"
        cam.auto_rec = None
        cam.pre = S.deque(maxlen=int(S.PRE_S * S.FPS_PRE))
        cam.recente = S.deque(maxlen=int(S.PRE_MOV_S * S.FPS_PRE))
        cam._contador = 0
        cam._presente = False
        cam._presente_seq = 0
        cam._ult_presente = 0.0
        cam._inicio_passagem = 0.0
        cam._mascara_ant = None
        cam._mov_seq = 0
        cam._est_seq = 0
        cam._flush_pendente = False
        cam.compactar_q = queue.Queue()
        cam.viewer_seen = 0.0
        cam.preview_jpg = None
        cam.preview_seq = 0
        cam.last_ts = 0.0
        cam.running = True
        cam.writer = threading.Thread(target=cam._writer, daemon=True)
        cam.writer.start()
        self.cam = cam
        self.rng = np.random.default_rng(seed)
        self.t = 1_800_000_000.0  # instante virtual inicial
        self.k = 0

    def quadro(self, objeto, **kw):
        ts = self.t + self.k / FPS
        self.k += 1
        d = quadro(objeto, rng=self.rng, **kw)
        data = S.HDR.pack(ts, H, W, 0) + np.clip(d, 0, 65535).astype("<u2").tobytes()
        cam = self.cam
        cam.depth_last = d
        cam.hist.append(d)
        cam.frames_total += 1
        cam._gatilho(ts, data, H, W, 0)
        cam._gravar_quadro(ts, data, H, W, 0)
        return ts

    def roteiro(self, trechos):
        """trechos: lista de (segundos, objeto_presente)."""
        for seg, obj in trechos:
            for _ in range(int(round(seg * FPS))):
                self.quadro(obj)

    def encerra(self):
        self.cam._fecha_auto()
        self.cam.write_q.put(("sair",))
        self.cam.writer.join(timeout=60)


def _manifestos(pasta):
    out = []
    for dia in sorted(os.listdir(pasta)):
        for p in sorted(os.listdir(os.path.join(pasta, dia))):
            caminho = os.path.join(pasta, dia, p)
            with open(os.path.join(caminho, S.ARQ_META), encoding="utf-8") as f:
                out.append((caminho, json.load(f)))
    return out


class TestGatilho(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def _sim(self, seed=0):
        sim = Simulacao(self.pasta, seed)
        sim.cam.ref = quadro(False)
        sim.cam.set_gatilho(True)
        return sim

    def _uma_passagem(self):
        (item,) = _manifestos(self.pasta)
        return item

    def test_abre_com_pre_registro_e_fecha_apos_saida(self):
        sim = self._sim()
        sim.roteiro([(4, False), (3, True), (5, False)])
        sim.encerra()
        _, m = self._uma_passagem()
        self.assertEqual(m["evento"]["origem_gatilho"], "GATILHO_PRESENCA")
        dur = m["captura"]["quadros_salvos"] / FPS
        self.assertGreaterEqual(dur, S.PRE_S + 3.0 - 0.4)
        self.assertLessEqual(dur, S.PRE_S + 3.0 + S.SAIDA_S + 0.5)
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
        sim.cam.start()  # gravação manual em curso
        sim.roteiro([(1, False), (3, True)])
        self.assertEqual(sim.cam.estado, "OCIOSO")
        sim.cam.stop()          # o "Parar" da página
        sim.quadro(False)       # a parada é processada no próximo quadro
        sim.encerra()
        _, m = self._uma_passagem()
        self.assertEqual(m["evento"]["origem_gatilho"], "MANUAL")

    def test_passagens_separadas_geram_duas_sessoes(self):
        sim = self._sim()
        sim.roteiro([(3, False), (3, True), (6, False), (3, True), (4, False)])
        sim.encerra()
        self.assertEqual(len(_manifestos(self.pasta)), 2)

    def test_desligar_encerra_sessao_automatica(self):
        sim = self._sim()
        sim.roteiro([(2, False), (2, True)])
        self.assertEqual(sim.cam.estado, "PASSAGEM")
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
        p, m = self._uma_passagem()
        n = m["captura"]["quadros_salvos"]
        prof = np.fromfile(os.path.join(p, S.ARQ_PROF), dtype="<u2")
        self.assertEqual(prof.size, n * H * W)
        self.assertEqual(len(m["frames"]), n)
        self.assertEqual(int(prof[:H * W].reshape(H, W)[0, 0]), 2000)


class TestMovimento(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def _sim(self, seed=0):
        sim = Simulacao(self.pasta, seed)
        sim.cam.ref = quadro(False)
        sim.cam.set_gatilho(True)
        return sim

    def test_animal_parado_entra_em_modo_parado_e_reduz_taxa(self):
        sim = self._sim()
        sim.roteiro([(2, False)])
        sim.roteiro([(10, True)])      # entra e fica parado
        sim.roteiro([(3, False)])
        sim.encerra()
        (_, m), = _manifestos(self.pasta)
        modos = [x["modo"] for x in m["movimento"]["modos"]]
        self.assertIn("PARADO", modos)
        self.assertGreater(m["captura"]["quadros_descartados_por_taxa"], 0)
        # com 10 s parado a 1 fps, quase tudo fica de fora
        self.assertLess(m["captura"]["quadros_salvos"], 2 * 30 + 3 * 30 + 4 * 30)

    def test_volta_ao_movimento_recupera_o_inicio(self):
        sim = self._sim()
        sim.roteiro([(1, False)])
        sim.roteiro([(6, True)])       # parado: modo PARADO
        self.assertEqual(sim.cam.modo, "PARADO")
        # volta a se mover: 2 px por quadro numa caixa de 40 px
        inicio_mov = sim.k / FPS
        for i in range(60):
            sim.quadro(True, x0=20 + 2 * i, largura=40)
        fim_mov = sim.k / FPS
        sim.roteiro([(1, False)])
        sim.encerra()
        (_, m), = _manifestos(self.pasta)
        modos = [x["modo"] for x in m["movimento"]["modos"]]
        self.assertEqual(modos[-1], "MOVIMENTO")
        self.assertIn("PARADO", modos)
        tempos = [f["t"] for f in m["frames"]]
        base = sim.t
        dentro = [t for t in tempos if inicio_mov + 0.2 <= (t - base) <= fim_mov]
        # no trecho em movimento quase todos os quadros foram gravados
        self.assertGreaterEqual(len(dentro), 0.9 * (fim_mov - inicio_mov - 0.2) * FPS)

    def test_ruido_nao_cria_movimento_falso(self):
        sim = self._sim()
        sim.roteiro([(1, False)])
        # animal parado com ruído forte (60 mm por pixel)
        for _ in range(int(12 * FPS)):
            sim.quadro(True, ruido=60.0)
        sim.encerra()
        (_, m), = _manifestos(self.pasta)
        modos = [x["modo"] for x in m["movimento"]["modos"]]
        self.assertEqual(modos.count("MOVIMENTO"), 1)  # só o modo inicial
        self.assertIn("PARADO", modos)


class TestValidade(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def _passagem(self, **kw):
        sim = Simulacao(self.pasta)
        sim.cam.ref = quadro(False)
        sim.cam.set_gatilho(True)
        sim.roteiro([(1, False)])
        for _ in range(int(4 * FPS)):
            sim.quadro(True, **kw)
        sim.roteiro([(3, False)])
        sim.encerra()
        (_, m), = _manifestos(self.pasta)
        return m

    def test_animal_inteiro_no_quadro_e_valido(self):
        m = self._passagem()  # caixa 80x60 no centro, longe das bordas
        self.assertTrue(m["validade"]["animal_inteiro_no_quadro"])
        self.assertTrue(m["validade"]["passagem_valida"])
        self.assertEqual(m["validade"]["avaliacoes_tocando_borda"], 0)

    def test_animal_cortado_pela_borda_nao_e_valido(self):
        m = self._passagem(x0=0, largura=80)  # encostando na borda esquerda
        self.assertFalse(m["validade"]["animal_inteiro_no_quadro"])
        self.assertFalse(m["validade"]["passagem_valida"])
        self.assertGreater(m["validade"]["avaliacoes_tocando_borda"], 0)


class TestCompactacao(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def test_compacta_verifica_e_remove_original(self):
        import gzip
        caminho = os.path.join(self.pasta, "prof.bin")
        dados = np.random.default_rng(3).integers(0, 4000, 2_500_000, dtype=np.uint16).tobytes()
        with open(caminho, "wb") as f:
            f.write(dados)
        self.assertTrue(S.compactar_arquivo(caminho))
        self.assertFalse(os.path.exists(caminho))
        with gzip.open(caminho + ".gz", "rb") as f:
            self.assertEqual(f.read(), dados)

    def test_espera_enquanto_nao_ocioso(self):
        import time as _t
        caminho = os.path.join(self.pasta, "x.bin")
        with open(caminho, "wb") as f:
            f.write(b"abc" * 1000)
        estados = iter([False, False, True] + [True] * 100)
        inicio = _t.time()
        self.assertTrue(S.compactar_arquivo(caminho, ocioso=lambda: next(estados)))
        self.assertGreaterEqual(_t.time() - inicio, 0.9)


class TestCodificacao(unittest.TestCase):
    """A codificação otimizada tem de gerar exatamente os mesmos bytes da versão anterior."""

    def _antiga(self, depth, conf, ts):
        h, w = depth.shape
        dep16 = np.clip(np.nan_to_num(depth, nan=0.0, posinf=0.0, neginf=0.0),
                        0, 65535).astype("<u2")
        corpo = S.HDR.pack(ts, h, w, 1 if conf is not None else 0) + dep16.tobytes()
        if conf is not None:
            corpo += conf.tobytes()
        return corpo

    def test_mesmos_bytes_com_confianca(self):
        rng = np.random.default_rng(7)
        d = rng.uniform(-50, 5000, (H, W)).astype(np.float32)
        d[3, 4] = np.nan
        d[5, 6] = np.inf
        c = rng.uniform(0, 1700, (H, W)).astype("<f4")
        esperado = self._antiga(d.copy(), c, 1.5)
        self.assertEqual(bytes(S._codifica_quadro(d.copy(), c, 1.5)), esperado)

    def test_mesmos_bytes_sem_confianca(self):
        d = quadro(True)
        self.assertEqual(bytes(S._codifica_quadro(d.copy(), None, 2.0)),
                         self._antiga(d.copy(), None, 2.0))


class TestComparacaoCalibracao(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, True)
        self._antigo = S.CALIBRACAO_HIST
        S.CALIBRACAO_HIST = os.path.join(self.pasta, "hist.json")
        self.addCleanup(setattr, S, "CALIBRACAO_HIST", self._antigo)
        self.cam = S.TofCamera.__new__(S.TofCamera)

    def _grava(self, dist, fx):
        h = self.cam.historico_calibracao()
        h.append({"distancia_regua_mm": dist, "fx_com_regua": fx, "fy_com_regua": 240.0,
                  "objeto_mm": {"largura": 42.0, "altura": 28.0}})
        with open(S.CALIBRACAO_HIST, "w", encoding="utf-8") as f:
            json.dump(h, f)

    def test_precisa_de_duas_distancias(self):
        self._grava(180, 200.0)
        c = self.cam.comparar_calibracoes(42.0, 28.0)
        self.assertIn("pelo menos 2", c["veredito"])

    def test_focal_consistente(self):
        self._grava(180, 200.0)
        self._grava(280, 205.0)
        c = self.cam.comparar_calibracoes(42.0, 28.0)
        self.assertLess(c["dispersao_fx_pct"], 10)
        self.assertIn("consistente", c["veredito"])

    def test_focal_varia_com_a_distancia(self):
        self._grava(180, 200.0)
        self._grava(280, 130.0)
        c = self.cam.comparar_calibracoes(42.0, 28.0)
        self.assertGreater(c["dispersao_fx_pct"], 10)
        self.assertIn("varia", c["veredito"])

    def test_ignora_objetos_de_outro_tamanho(self):
        self._grava(180, 200.0)
        self._grava(280, 201.0)
        c = self.cam.comparar_calibracoes(159.99, 74.36)
        self.assertEqual(len(c["linhas"]), 0)


class TestMapa(unittest.TestCase):
    def test_orientacao_180_inverte_a_imagem(self):
        a = np.arange(6).reshape(2, 3)
        b = S.orientar(a, {"rot": 180, "fh": False, "fv": False})
        self.assertTrue(np.array_equal(b, a[::-1, ::-1]))

    def test_orientacao_90_troca_dimensoes(self):
        a = np.zeros((2, 3))
        b = S.orientar(a, {"rot": 90, "fh": False, "fv": False})
        self.assertEqual(b.shape, (3, 2))

    def test_validacao_rejeita_valores_invalidos(self):
        self.assertIsNone(S.validar_vista({"rot": 45, "fh": False, "fv": False, "filtro": 1}))
        self.assertIsNone(S.validar_vista({"rot": 0, "fh": False, "fv": False, "filtro": 2}))
        self.assertIsNotNone(S.validar_vista({"rot": 270, "fh": True, "fv": False, "filtro": 9}))


if __name__ == "__main__":
    unittest.main()
