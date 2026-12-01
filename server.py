#!/usr/bin/env python3
"""Visualizador e gravador para a câmera ToF Arducam (Raspberry Pi).

Sobe um servidor HTTP na rede local. No navegador:
  - pré-visualização ao vivo da profundidade (colorida), com medição por toque;
  - nuvem de pontos 3D;
  - orientação da visualização (girar, espelhar) e média temporal de quadros;
  - indicador de presença comparado com o piso vazio;
  - gatilho automático: grava uma passagem quando um animal entra na cena;
  - "Foto": grava 1 quadro;
  - "Gravar" / "Parar": grava uma sequência de quadros numa pasta por passagem;
  - lista das passagens gravadas, com links para baixar os arquivos.

Arquitetura (pensada para o Raspberry Pi 3 B):
  - um processo só para a câmera: o SDK segura o GIL do Python enquanto espera
    cada quadro, o que travava a gravação quando tudo rodava no mesmo processo.
    Esse processo só captura e envia os quadros por um pipe;
  - no processo principal, uma thread lê os quadros e atende a visualização; outra
    thread grava em disco, numa fila. Se o disco não acompanhar, quadros são
    descartados e contados, sem travar a captura;
  - a pré-visualização JPEG só é gerada enquanto há um navegador vendo o stream,
    e no máximo PREVIEW_FPS vezes por segundo;
  - gravações guardam sempre o quadro bruto do sensor (uint16 mm e confiança
    float32), em arquivos sequenciais por passagem. Orientação e média afetam
    só a visualização.

Gravação automática: a passagem usa dois modos. Enquanto o animal se move,
grava-se em taxa cheia. Quando a máscara do animal fica estável por um tempo,
passa-se ao modo PARADO (taxa reduzida). Ao voltar o movimento, os quadros
descartados no modo PARADO recentes são gravados, para não perder o início.
Os limiares são provisórios, até haver gravações reais para calibrá-los.

Depende só de ArducamDepthCamera, numpy e opencv (instalados pelo
Install_dependencies.sh do repositório ArduCAM/Arducam_tof_camera).
"""

import argparse
import gzip
import html
import json
import zlib
import math
import multiprocessing as mp
import os
import queue
import shutil
import struct
import threading
import time
import warnings
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlparse, parse_qs

import cv2
import numpy as np
import ArducamDepthCamera as ac

from tools.calibra_objeto import analisa as analisa_calibracao

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_VISUAL = os.path.join(HERE, "visual.json")  # orientação e filtro escolhidos na página
ARQ_PROF = "profundidade_uint16.bin"   # quadros sequenciais, cada um h x w uint16 (mm)
ARQ_CONF = "confianca_float32.bin"     # quadros sequenciais, cada um h x w float32
ARQ_META = "metadata.json"             # manifesto da passagem (formato do documento de ideia, 8.5)
CALIBRACAO = os.path.join(HERE, "calibracao.json")  # último resultado de calibração
CALIBRACAO_HIST = os.path.join(HERE, "calibracao_historico.json")  # resultados por distância
CAL_QUADROS = 30                    # quadros brutos usados na calibração (~1 s a 30 fps)
CAL_TOLERANCIA_MM = 20.0            # faixa de distância aceita para o objeto
M_BORDA = 4                         # margem (px) para dizer que o animal toca a borda da imagem
COMPACT_BLOCO = 1 << 20             # bloco de leitura/escrita da compactação (1 MB)
VERSAO_SOFTWARE = "pmz3d-0.4"
MIN_FREE_BYTES = 200 * 1024 * 1024  # não inicia/continua gravação com menos de 200 MB livres
DISK_CHECK_EVERY = 100              # confere o disco a cada N quadros gravados
PREVIEW_FPS = 10                    # teto da pré-visualização enviada ao navegador
VIEWER_TIMEOUT = 5.0                # s sem o stream ser pedido -> para de gerar JPEG
QUEUE_MAX = 64                      # quadros esperando para ir ao disco
PONTO_RAIO = 2                      # medição de ponto usa mediana de (2R+1)x(2R+1) pixels
# campo de visão da ToF (levantado do documento de ideia). Aproximado: a calibrar.
FOV_H_DEG = 62.8
FOV_V_DEG = 37.9
# a câmera do projeto está montada de cabeça para baixo: 180° é o padrão
VISTA_PADRAO = {"rot": 180, "fh": False, "fv": False, "filtro": 1}
ROTS = (0, 90, 180, 270)
FILTROS = (1, 3, 5, 9)
HIST_MAX = max(FILTROS)
PRESENCA_DIF_MM = 300   # objeto mais perto que o piso vazio por este valor conta como presença
PRESENCA_FRAC = 0.05    # fração mínima de pixels para dizer "objeto detectado"
# gatilho automático por presença (máquina de estados OCIOSO -> PASSAGEM -> OCIOSO)
GATILHO_PASSO = 3       # avalia a presença e o movimento a cada N quadros (~10 Hz a 30 fps)
GATILHO_DEBOUNCE = 2    # avaliações seguidas com presença para abrir a passagem
PRE_S = 1.5             # segundos gravados antes do gatilho (pré-registro em RAM)
SAIDA_S = 2.0           # segundos sem presença para encerrar a passagem
PASSAGEM_MAX_S = 60.0   # limite de segurança de uma passagem
FPS_PRE = 30            # taxa usada para dimensionar buffers e tempos
# movimento dentro da passagem. PROVISÓRIOS: calibrar com gravações reais.
MASCARA_QUADROS = 5     # mediana temporal usada para a máscara do animal (reduz o ruído)
IOU_MOVIMENTO = 0.8     # IoU entre avaliações abaixo deste valor conta como movimento
PARADO_APOS_S = 3.0     # máscara estável por este tempo -> modo PARADO
PARADO_FPS = 1.0        # taxa gravada no modo PARADO
HISTERESE_AVALIACOES = 2  # avaliações seguidas com movimento para voltar ao modo MOVIMENTO
PRE_MOV_S = 1.0         # quadros descartados nos últimos segundos são recuperados ao voltar a mover

# cabeçalho de cada quadro enviado pelo processo da câmera: instante, altura, largura, tem confiança
HDR = struct.Struct("<dIIB")

CTYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".json": "application/json; charset=utf-8",
    ".npy": "application/octet-stream",
}

cv2.setNumThreads(1)  # imagens pequenas: threads extras só custam no Pi


def validar_vista(v):
    """Devolve a configuração validada ou None."""
    try:
        rot = int(v["rot"])
        filtro = int(v["filtro"])
        fh = bool(v["fh"])
        fv = bool(v["fv"])
    except (KeyError, TypeError, ValueError):
        return None
    if rot not in ROTS or filtro not in FILTROS:
        return None
    return {"rot": rot, "fh": fh, "fv": fv, "filtro": filtro}


def ler_vista():
    try:
        with open(CONFIG_VISUAL, encoding="utf-8") as f:
            v = validar_vista(json.load(f))
        if v is not None:
            return v
    except (OSError, ValueError):
        pass
    return dict(VISTA_PADRAO)


def orientar(a, vw):
    """Aplica rotação horária (graus) e espelhamentos, nessa ordem."""
    b = np.rot90(a, k=-((vw["rot"] // 90) % 4))
    if vw["fh"]:
        b = b[:, ::-1]
    if vw["fv"]:
        b = b[::-1, :]
    return np.ascontiguousarray(b)


def _e_sessao(d):
    return any(os.path.exists(os.path.join(d, n)) for n in (ARQ_META, "sessao.json", ARQ_PROF))


def _ler_meta(d):
    """Manifesto da sessão; aceita também o sessao.json das primeiras gravações."""
    for nome in (ARQ_META, "sessao.json"):
        p = os.path.join(d, nome)
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                return None
    return None


def _iso(t):
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="milliseconds")


def _ponto(d, fx, fy):
    """Mediana (sem zeros) numa janela ao redor do ponto (fração da imagem)."""
    if d is None:
        return None, None, None
    h, w = d.shape
    x = min(max(int(fx * (w - 1)), 0), w - 1)
    y = min(max(int(fy * (h - 1)), 0), h - 1)
    win = d[max(0, y - PONTO_RAIO):y + PONTO_RAIO + 1,
            max(0, x - PONTO_RAIO):x + PONTO_RAIO + 1]
    v = win[np.isfinite(win) & (win > 0)]
    mm = float(np.median(v)) if v.size else None
    return mm, x, y


def _codifica_quadro(depth, conf, ts):
    """Mensagem de um quadro: cabeçalho + profundidade uint16 (mm) + confiança float32.

    Escreve direto no buffer final, sem cópias intermediárias. Os bytes são os mesmos
    de HDR.pack + profundidade.astype('<u2') + confiança (testado em test_gatilho).
    Altera `depth` no lugar (zeros para NaN/inf, limite de 0..65535).
    """
    h, w = depth.shape
    n = h * w
    dep = np.nan_to_num(depth, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
    np.clip(dep, 0, 65535, out=dep)
    tem_conf = conf is not None
    buf = bytearray(HDR.size + 2 * n + (4 * n if tem_conf else 0))
    HDR.pack_into(buf, 0, ts, h, w, 1 if tem_conf else 0)
    np.frombuffer(buf, dtype="<u2", count=n, offset=HDR.size)[:] = dep.reshape(-1)
    if tem_conf:
        np.frombuffer(buf, dtype="<f4", count=n, offset=HDR.size + 2 * n)[:] = \
            np.asarray(conf, dtype="<f4").reshape(-1)
    return buf


def _processo_camera(conn, max_range):
    """Processo dono da câmera. Só captura e envia cada quadro pelo pipe."""
    cam = ac.ArducamCamera()
    ret = cam.open(ac.Connection.CSI, 0)
    if ret != 0:
        conn.send(("erro", f"falha ao abrir a câmera (código {ret})"))
        return
    ret = cam.start(ac.FrameType.DEPTH)
    if ret != 0:
        cam.close()
        conn.send(("erro", f"falha ao iniciar o stream de profundidade (código {ret})"))
        return
    cam.setControl(ac.Control.RANGE, max_range)
    alcance = cam.getControl(ac.Control.RANGE) or max_range
    conn.send(("ok", alcance))
    try:
        while True:
            frame = cam.requestFrame(2000)
            if frame is None or not isinstance(frame, ac.DepthData):
                continue
            ts = time.time()
            # copia os buffers antes de devolver o quadro ao SDK
            depth = np.array(frame.depth_data, dtype=np.float32, copy=True)
            c = getattr(frame, "confidence_data", None)
            conf = None if c is None else np.array(c, dtype="<f4", copy=True)
            cam.releaseFrame(frame)
            conn.send_bytes(_codifica_quadro(depth, conf, ts))
    except (EOFError, OSError, KeyboardInterrupt):
        pass  # processo principal fechou o pipe ou pediu para encerrar
    finally:
        try:
            cam.stop()
            cam.close()
        except Exception:
            pass


class TofCamera:
    """Dona da câmera (num processo próprio), da visualização e da gravação."""

    def __init__(self, max_range, out_dir, save_png=False):
        self.out_dir = out_dir
        self.save_png = save_png
        os.makedirs(out_dir, exist_ok=True)
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)

        ctx = mp.get_context("spawn")  # processo limpo, sem herdar threads do servidor
        self.pipe_recv, pipe_send = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=_processo_camera, args=(pipe_send, max_range), daemon=True)
        self.proc.start()
        pipe_send.close()
        estado, valor = self.pipe_recv.recv()
        if estado == "erro":
            self.proc.join(timeout=5)
            raise RuntimeError(valor)
        self.range = valor

        self.view = ler_vista()          # orientação e filtro temporal (só visualização)
        self.hist = deque(maxlen=HIST_MAX)  # últimos quadros, para a média temporal
        self.hist_cal = deque(maxlen=CAL_QUADROS)  # quadros brutos para a calibração (mais ruído baixo)
        self.ref = None                  # piso vazio (quadro já orientado) para presença
        self._cache = None               # último quadro processado para a visualização

        self.preview_jpg = None
        self.preview_seq = 0
        self.viewer_seen = 0.0   # último instante em que um navegador pediu o stream
        self.depth_last = None   # último quadro (array novo a cada quadro; nunca alterado)
        self.last_ts = 0.0
        self.frames_total = 0
        self.fps = 0.0
        self.rec = None          # sessão em gravação (dict) ou None
        self.stop_flag = False   # pedido de parada da gravação atual
        self.write_q = queue.Queue(maxsize=QUEUE_MAX)
        self.legend_png = self._make_legend()
        # gatilho: estado é mexido só pela thread de recepção; o HTTP lê e pede por flag
        self.gatilho_auto = False
        self.estado = "OCIOSO"
        self.modo = "MOVIMENTO"          # dentro da passagem: MOVIMENTO ou PARADO
        self.auto_rec = None
        self.pre = deque(maxlen=int(PRE_S * FPS_PRE))  # últimos quadros, para o pré-registro
        self.recente = deque(maxlen=int(PRE_MOV_S * FPS_PRE))  # quadros recentes, para o modo PARADO
        self._contador = 0
        self._presente = False
        self._presente_seq = 0
        self._ult_presente = 0.0
        self._inicio_passagem = 0.0
        self._mascara_ant = None
        self._mov_seq = 0
        self._est_seq = 0
        self._flush_pendente = False
        self.running = True
        self.writer = threading.Thread(target=self._writer, daemon=True)
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.compactar_q = queue.Queue()  # passagens fechadas, esperando a compactação
        self.compactor = threading.Thread(target=self._compactor, daemon=True)
        self.writer.start()
        self.thread.start()
        self.compactor.start()

    # ---------- imagem ----------

    def _colorize(self, depth):
        d = np.nan_to_num(depth, nan=0.0, posinf=0.0, neginf=0.0)
        g = np.clip(d * 255.0 / self.range, 0, 255).astype(np.uint8)
        return cv2.applyColorMap(g, cv2.COLORMAP_RAINBOW)

    def _make_legend(self):
        """Barra de cores gerada com o mesmo mapa usado na pré-visualização."""
        grad = np.arange(256, dtype=np.uint8).reshape(1, 256)
        bar = cv2.applyColorMap(grad, cv2.COLORMAP_RAINBOW)
        bar = cv2.resize(bar, (256, 20), interpolation=cv2.INTER_NEAREST)
        ok, png = cv2.imencode(".png", bar)
        return png.tobytes() if ok else b""

    def _quadro_vista(self):
        """Quadro para visualização: média temporal e orientação aplicadas.

        Devolve (array, configuração) ou (None, None). Não altera o quadro bruto.
        """
        with self.lock:
            if not self.hist:
                return None, None
            vw = dict(self.view)
            n = vw["filtro"]
            frames = list(self.hist)[-n:]
            key = (self.frames_total, n, vw["rot"], vw["fh"], vw["fv"])
            if self._cache is not None and self._cache[0] == key:
                return self._cache[1], vw
        if n == 1:
            base = frames[-1]
        else:
            base = _mediana(frames)
        out = orientar(base, vw)
        with self.lock:
            self._cache = (key, out)
        return out, vw

    # ---------- recepção de quadros (thread única) ----------

    def _loop(self):
        fps_t0 = time.time()
        fps_n = 0
        last_prev = 0.0
        while self.running:
            try:
                data = self.pipe_recv.recv_bytes()   # libera o GIL enquanto espera
            except (EOFError, OSError):
                self._camera_parou()
                break
            ts, h, w, tem_conf = HDR.unpack_from(data, 0)
            n = h * w
            depth = np.frombuffer(data, dtype="<u2", count=n, offset=HDR.size) \
                .reshape(h, w).astype(np.float32)

            with self.lock:
                viewing = (ts - self.viewer_seen) < VIEWER_TIMEOUT
                self.depth_last = depth
                self.hist.append(depth)
                self.hist_cal.append(depth)
                self.last_ts = ts
                self.frames_total += 1
            fps_n += 1
            if ts - fps_t0 >= 1.0:
                with self.lock:
                    self.fps = fps_n / (ts - fps_t0)
                fps_n, fps_t0 = 0, ts

            if viewing and ts - last_prev >= 1.0 / PREVIEW_FPS:
                vista, _ = self._quadro_vista()
                if vista is not None:
                    ok, jpg = cv2.imencode(".jpg", self._colorize(vista),
                                           [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if ok:
                        with self.cond:
                            self.preview_jpg = jpg.tobytes()
                            self.preview_seq += 1
                            self.cond.notify_all()
                last_prev = ts

            self._gatilho(ts, data, h, w, tem_conf)
            self._gravar_quadro(ts, data, h, w, tem_conf)

    def _camera_parou(self):
        print("câmera parou: o processo da câmera não responde mais", flush=True)
        with self.lock:
            self.fps = 0.0

    # ---------- gravação: decide quais quadros entram na passagem ----------

    def _gravar_quadro(self, ts, data, h, w, tem_conf):
        with self.lock:
            rec = self.rec
            parar = self.stop_flag
        if rec is None:
            return
        if parar:
            self._end(rec)
            return
        if rec["auto"]:
            self.recente.append((ts, data, h, w, tem_conf))
            if self.modo == "PARADO":
                if ts - rec["ult_ts"] < 1.0 / PARADO_FPS:
                    rec["descartados_taxa"] += 1
                    return
            elif self._flush_pendente:
                self._descarrega_recente(rec, ts)
        dep_b, conf_b = _partes(data, h, w, tem_conf)
        self._queue_frame(rec, ts, (h, w), dep_b, conf_b)

    def _descarrega_recente(self, rec, ts_atual):
        """Ao voltar o movimento, grava os quadros descartados no modo PARADO recentes."""
        for t, data, h, w, tc in list(self.recente):
            if rec["ult_ts"] < t < ts_atual:
                dep_b, conf_b = _partes(data, h, w, tc)
                self._queue_frame(rec, t, (h, w), dep_b, conf_b)
        self.recente.clear()
        self._flush_pendente = False

    def _queue_frame(self, rec, ts, forma, dep_b, conf_b):
        with self.lock:
            i = rec["count"]
        try:
            self.write_q.put_nowait(("frame", rec, i, ts, forma, dep_b, conf_b))
        except queue.Full:
            with self.lock:
                rec["perdidos"] += 1
            return
        with self.lock:
            rec["count"] = i + 1
            rec["ult_ts"] = ts
            done = bool(rec["max"]) and rec["count"] >= rec["max"]
        if done:
            self._end(rec)

    def _end(self, rec):
        """Encerra a gravação; a thread de gravação fecha os arquivos depois. Idempotente."""
        with self.lock:
            if rec["fechado"]:
                return
            rec["fechado"] = True
            if self.rec is rec:
                self.rec = None
                self.stop_flag = False
        self.write_q.put(("fim", rec))

    # ---------- gatilho automático por presença e movimento ----------

    def _mascara_estavel(self):
        """Máscara do animal (mediana de poucos quadros, orientada) e a região válida."""
        with self.lock:
            ref = self.ref
            if not self.hist or ref is None:
                return None, None
            frames = list(self.hist)[-MASCARA_QUADROS:]
            vw = dict(self.view)
        d = orientar(_mediana(frames), vw)
        if d.shape != ref.shape:
            return None, None
        valid = (d > 0) & (ref > 0)
        return valid & (d < ref - PRESENCA_DIF_MM), valid

    def _movimento(self, mask):
        """True se a máscara mudou o bastante desde a avaliação anterior (IoU baixo)."""
        prev = self._mascara_ant
        self._mascara_ant = mask
        if prev is None or prev.shape != mask.shape:
            return False
        uniao = np.count_nonzero(mask | prev)
        if uniao == 0:
            return False
        return np.count_nonzero(mask & prev) / uniao < IOU_MOVIMENTO

    def _gatilho(self, ts, data, h, w, tem_conf):
        """OCIOSO -> PASSAGEM com presença estável; dentro da passagem, MOVIMENTO <-> PARADO."""
        with self.lock:
            auto_on = self.gatilho_auto
        if not auto_on:
            if self.auto_rec is not None:
                self._fecha_auto()
            self.estado = "OCIOSO"
            self.modo = "MOVIMENTO"
            self._presente = False
            self._presente_seq = 0
            self.pre.append((ts, data, h, w, tem_conf))
            return

        self._contador += 1
        avalia = self._contador % GATILHO_PASSO == 0  # presença e movimento a ~10 Hz
        mask = None
        if avalia:
            mask, valid = self._mascara_estavel()
            if mask is None or not np.count_nonzero(valid):
                self._presente = False
            else:
                self._presente = np.count_nonzero(mask) / np.count_nonzero(valid) >= PRESENCA_FRAC
            self._presente_seq = self._presente_seq + 1 if self._presente else 0

        if self.estado == "OCIOSO":
            if self._presente_seq >= GATILHO_DEBOUNCE and self._abre_auto(ts):
                self.estado = "PASSAGEM"
                self._ult_presente = ts
                self._inicio_passagem = ts
                self._reinicia_movimento()
            else:
                self.pre.append((ts, data, h, w, tem_conf))
            return

        # PASSAGEM
        if self._presente:
            self._ult_presente = ts
        if ts - self._ult_presente > SAIDA_S or ts - self._inicio_passagem > PASSAGEM_MAX_S:
            self._fecha_auto()
            self.estado = "OCIOSO"
            self.modo = "MOVIMENTO"
            return
        if avalia and self._presente and mask is not None:
            rec = self.auto_rec
            if rec is not None:
                rec["avaliacoes"] = rec.get("avaliacoes", 0) + 1
                if _toca_borda(mask):
                    rec["toca_n"] = rec.get("toca_n", 0) + 1
                else:
                    rec["inteiro_n"] = rec.get("inteiro_n", 0) + 1
            if self._movimento(mask):
                self._mov_seq += 1
                self._est_seq = 0
            else:
                self._est_seq += 1
                self._mov_seq = 0
            periodo = GATILHO_PASSO / FPS_PRE
            if self.modo == "MOVIMENTO" and self._est_seq * periodo >= PARADO_APOS_S:
                self._muda_modo("PARADO", ts)
            elif self.modo == "PARADO" and self._mov_seq >= HISTERESE_AVALIACOES:
                self._muda_modo("MOVIMENTO", ts)

    def _reinicia_movimento(self):
        self.modo = "MOVIMENTO"
        self._est_seq = 0
        self._mov_seq = 0
        self._mascara_ant = None
        self._flush_pendente = False
        self.recente.clear()

    def _muda_modo(self, modo, ts):
        self.modo = modo
        self._est_seq = 0
        self._mov_seq = 0
        with self.lock:
            rec = self.auto_rec
        if rec is not None:
            rec["modos"].append({"modo": modo, "desde": ts})
        if modo == "MOVIMENTO":
            self._flush_pendente = True

    def _abre_auto(self, ts):
        """Abre uma sessão automática e descarrega o pré-registro. Falso se não for possível."""
        with self.lock:
            if self.rec is not None:
                return False  # gravação manual em curso: não abre outra
        try:
            self.start(origem="GATILHO_PRESENCA")
        except RuntimeError as e:
            print("gatilho: não abriu sessão:", e, flush=True)
            return False
        with self.lock:
            self.auto_rec = self.rec
            rec = self.rec
        for t, data, h, w, tc in list(self.pre):
            if ts - t <= PRE_S:
                dep_b, conf_b = _partes(data, h, w, tc)
                self._queue_frame(rec, t, (h, w), dep_b, conf_b)
        self.pre.clear()
        return True

    def _fecha_auto(self):
        with self.lock:
            rec = self.auto_rec
        self.auto_rec = None
        if rec is not None:
            self._end(rec)

    def set_gatilho(self, ativo):
        if ativo and self.ref is None:
            raise RuntimeError("defina o piso vazio antes de ativar o gatilho automático")
        with self.lock:
            self.gatilho_auto = bool(ativo)

    # ---------- gravação em disco (thread separada) ----------

    def _writer(self):
        while True:
            job = self.write_q.get()
            kind = job[0]
            if kind == "sair":
                break
            if kind == "fim":
                self._finish(job[1])
                continue
            _, rec, i, ts, (h, w), dep_b, conf_b = job
            with self.lock:
                if rec["erro"]:
                    continue
            try:
                # um arquivo sequencial por passagem: no SD card, criar um arquivo por
                # quadro é lento. Os bytes já vêm prontos do processo da câmera.
                if rec["fdep"] is None:
                    rec["forma"] = [h, w]
                    rec["fdep"] = open(os.path.join(rec["dir"], ARQ_PROF), "wb")
                    if conf_b is not None:
                        rec["fconf"] = open(os.path.join(rec["dir"], ARQ_CONF), "wb")
                rec["fdep"].write(dep_b)
                if rec["fconf"] is not None:
                    rec["fconf"].write(conf_b if conf_b is not None
                                       else bytes(4 * h * w))
                if self.save_png:
                    prof = np.frombuffer(dep_b, dtype="<u2").reshape(h, w).astype(np.float32)
                    cv2.imwrite(os.path.join(rec["dir"], f"frame_{i:05d}.png"),
                                self._colorize(prof))
            except OSError as e:
                self._fail(rec, f"erro ao gravar: {e}")
                continue
            rec["frames"].append({"indice": i, "t": ts})
            with self.lock:
                rec["salvos"] = len(rec["frames"])
            if (i + 1) % DISK_CHECK_EVERY == 0 and \
                    shutil.disk_usage(self.out_dir).free < MIN_FREE_BYTES:
                self._fail(rec, "disco cheio (mínimo 200 MB livres)")

    def _fail(self, rec, motivo):
        with self.lock:
            if rec["erro"] is None:
                rec["erro"] = motivo
            if self.rec is rec:
                self.stop_flag = True
        print(motivo, flush=True)

    def _finish(self, rec):
        for chave in ("fdep", "fconf"):
            fh = rec[chave]
            if fh is None:
                continue
            try:
                fh.flush()
                os.fsync(fh.fileno())
                fh.close()
            except OSError as e:
                print("erro ao fechar arquivo da sessão:", e, flush=True)
            rec[chave] = None
        with self.lock:
            perdidos = rec["perdidos"]
            erro = rec["erro"]
        meta = self._manifesto(rec, perdidos, erro, time.time())
        try:
            with open(os.path.join(rec["dir"], ARQ_META), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        except OSError as e:
            print("erro ao gravar metadata.json:", e, flush=True)
        self.compactar_q.put(rec["dir"])

    def _ocioso(self):
        """Sem gravação em curso e sem quadros esperando o disco."""
        with self.lock:
            return self.rec is None and self.write_q.empty()

    def _compactor(self):
        while True:
            pasta = self.compactar_q.get()
            if pasta is None:
                break
            try:
                for nome in (ARQ_PROF, ARQ_CONF):
                    p = os.path.join(pasta, nome)
                    if os.path.exists(p) and not os.path.exists(p + ".gz"):
                        compactar_arquivo(p, ocioso=self._ocioso)
                _marca_compactado(pasta)
            except OSError as e:
                print("erro ao compactar", pasta, e, flush=True)

    def _manifesto(self, rec, perdidos, erro, fim):
        frames = rec["frames"]
        forma = rec["forma"]
        dur = fim - rec["started"]
        tem_conf = os.path.exists(os.path.join(rec["dir"], ARQ_CONF))
        arquivos = [{"nome": n, "bytes": os.path.getsize(os.path.join(rec["dir"], n))}
                    for n in sorted(os.listdir(rec["dir"])) if n != ARQ_META]
        return {
            "versao_formato": 1,
            "versao_software": VERSAO_SOFTWARE,
            "evento": {
                "epc": None,                    # leitura RFID: ainda não integrada
                "id_animal": "UNKNOWN",
                "origem_gatilho": rec["origem"],  # MANUAL, FOTO ou GATILHO_PRESENCA
                "inicio": rec["inicio_iso"],
                "fim": _iso(fim),
            },
            "captura": {
                "quadros_salvos": len(frames),
                "quadros_max": rec["max"],
                "quadros_perdidos": perdidos,
                "quadros_descartados_por_taxa": rec["descartados_taxa"],
                "fps_gravado": round(len(frames) / dur, 2) if frames and dur > 0 else None,
                "erro": erro,
            },
            "movimento": {
                "provisorio": True,            # limiares ainda não calibrados com animais reais
                "parametros": {"iou_movimento": IOU_MOVIMENTO,
                               "parado_apos_s": PARADO_APOS_S,
                               "parado_fps": PARADO_FPS,
                               "histerese_avaliacoes": HISTERESE_AVALIACOES,
                               "mascara_quadros": MASCARA_QUADROS},
                "modos": rec["modos"],
            },
            "sensor": {
                "tipo": "ToF Arducam",
                "alcance_mm": self.range,
                "forma": forma,
                # arquivos sequenciais: o quadro k começa no byte k * h * w * itemsize
                "profundidade": {"arquivo": ARQ_PROF, "dtype": "uint16",
                                 "unidade": "mm (a confirmar com objeto de distância conhecida)"},
                "confianca": ({"arquivo": ARQ_CONF, "dtype": "float32",
                               "unidade": "não documentada"} if tem_conf else None),
            },
            "calibracao": {"fov_h_deg": FOV_H_DEG, "fov_v_deg": FOV_V_DEG,
                           "intrinsecas": "aproximadas, não calibradas",
                           "altura_portico_m": None},
            "dados": "brutos: orientação e média temporal não são aplicadas",
            "vista_na_captura": rec["vista"],
            "piso_vazio_definido": rec["piso_vazio"],
            "gatilho": {"pre_s": PRE_S, "saida_s": SAIDA_S,
                        "debounce_quadros": GATILHO_DEBOUNCE, "passo": GATILHO_PASSO},
            "validade": _validade(rec, len(frames)),
            "associacao_peso": {"peso_kg": None, "metodo": None},
            "arquivos": arquivos,
            "frames": frames,
        }

    # ---------- visualização: orientação, média, referência ----------

    def get_view(self):
        with self.lock:
            return dict(self.view)

    def set_view(self, novo):
        with self.lock:
            self.view = dict(novo)
            self.ref = None      # piso vazio fica preso à orientação em que foi tirado
            self._cache = None
        try:
            with open(CONFIG_VISUAL, "w", encoding="utf-8") as f:
                json.dump(novo, f, indent=2)
        except OSError as e:
            print("erro ao salvar visual.json:", e, flush=True)

    def referencia(self):
        d, _ = self._quadro_vista()
        if d is None:
            raise RuntimeError("ainda sem quadro")
        with self.lock:
            self.ref = d.copy()

    def calibrar(self, largura, altura, distancia, area_frac=None):
        """Calibração com objeto de tamanho conhecido, sobre os quadros recentes.

        area_frac: (x0, y0, x1, y1) em frações da imagem EXIBIDA (com a orientação da
        página). Sem área, o objeto é achado automaticamente.
        """
        with self.lock:
            frames = list(self.hist_cal)
            vw = dict(self.view)
        if not frames:
            raise RuntimeError("ainda sem quadro")
        # média dos quadros brutos e a orientação exibida: o retângulo desenhado na tela
        # vale para a imagem que o usuário está vendo
        D = orientar(_mediana(frames), vw)
        h, w = D.shape
        area = None
        if area_frac is not None:
            fx0, fy0, fx1, fy1 = area_frac
            area = (int(fx0 * w), int(fy0 * h), int(math.ceil(fx1 * w)), int(math.ceil(fy1 * h)))
        girado = vw["rot"] in (90, 270)  # a horizontal da imagem exibida é a vertical do sensor
        fov_h = FOV_V_DEG if girado else FOV_H_DEG
        fov_v = FOV_H_DEG if girado else FOV_V_DEG
        try:
            r = analisa_calibracao(D, largura, altura, distancia,
                                   tolerancia_mm=CAL_TOLERANCIA_MM, area=area,
                                   fov_h_deg=fov_h, fov_v_deg=fov_v)
        except ValueError as e:
            raise RuntimeError(str(e))
        r["area_selecionada"] = area_frac is not None
        r["quadros_usados"] = len(frames)
        r["quando"] = _iso(time.time())
        r["objeto_mm"] = {"largura": largura, "altura": altura}
        try:
            with open(CALIBRACAO, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False, indent=2)
        except OSError as e:
            print("erro ao salvar calibracao.json:", e, flush=True)
        hist = self.historico_calibracao()
        hist.append({k: r[k] for k in ("quando", "distancia_regua_mm", "profundidade_medida_mm",
                                       "unidade_relativa", "fx_com_regua", "fy_com_regua",
                                       "pixels_objeto", "objeto_mm")})
        try:
            with open(CALIBRACAO_HIST, "w", encoding="utf-8") as f:
                json.dump(hist[-50:], f, ensure_ascii=False, indent=2)
        except OSError as e:
            print("erro ao salvar historico de calibracao:", e, flush=True)
        return r

    def historico_calibracao(self):
        try:
            with open(CALIBRACAO_HIST, encoding="utf-8") as f:
                h = json.load(f)
            return h if isinstance(h, list) else []
        except (OSError, ValueError):
            return []

    def comparar_calibracoes(self, largura, altura):
        """Focal (fx e fy) de cada distância para o mesmo objeto. Se o sistema está certo,
        a focal não varia com a distância: a dispersão mostra o problema."""
        mesmos = [h for h in self.historico_calibracao()
                  if abs(h["objeto_mm"]["largura"] - largura) < 0.01
                  and abs(h["objeto_mm"]["altura"] - altura) < 0.01]
        if len(mesmos) < 2:
            return {"linhas": mesmos, "veredito": "precisa de pelo menos 2 distâncias "
                                                  "com o mesmo objeto"}
        fx = [h["fx_com_regua"] for h in mesmos]
        media = sum(fx) / len(fx)
        disp = (max(fx) - min(fx)) / media * 100
        if disp < 10:
            veredito = "focal consistente entre distâncias (variação %.0f%%)" % disp
        else:
            veredito = ("focal varia %.0f%% entre distâncias: confira a orientação do objeto "
                        "e o tamanho em pixels; o campo de visão pode não ser o do documento"
                        % disp)
        return {"linhas": mesmos, "dispersao_fx_pct": round(disp, 1), "veredito": veredito}

    def ultima_calibracao(self):
        try:
            with open(CALIBRACAO, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _presenca(self, d):
        with self.lock:
            ref = self.ref
        if d is None or ref is None or ref.shape != d.shape:
            return None
        valid = (d > 0) & (ref > 0)
        if not valid.any():
            return None
        frac = float(np.mean(d[valid] < ref[valid] - PRESENCA_DIF_MM))
        return {"fracao": round(frac, 4), "ativo": frac >= PRESENCA_FRAC}

    # ---------- comandos (chamados pelo servidor HTTP) ----------

    def start(self, max_frames=None, origem="MANUAL"):
        if shutil.disk_usage(self.out_dir).free < MIN_FREE_BYTES:
            raise RuntimeError("pouco espaço livre no disco (mínimo 200 MB)")
        with self.lock:
            if self.rec is not None:
                raise RuntimeError("já existe uma gravação em andamento")
            agora = time.time()
            auto = origem == "GATILHO_PRESENCA"
            dia = time.strftime("%Y-%m-%d", time.localtime(agora))
            base = "ID_UNKNOWN_" + time.strftime("%Y%m%d_%H%M%S", time.localtime(agora)) + \
                f"_{int(agora * 1000) % 1000:03d}"
            pasta_dia = os.path.join(self.out_dir, dia)
            os.makedirs(pasta_dia, exist_ok=True)
            d = os.path.join(pasta_dia, base)
            n = 1
            while os.path.exists(d):  # duas passagens no mesmo milissegundo
                d = os.path.join(pasta_dia, f"{base}_{n}")
                n += 1
            os.makedirs(d)
            self.rec = {
                "name": f"{dia}/{os.path.basename(d)}",
                "dir": d,
                "origem": origem,
                "auto": auto,
                "max": max_frames,
                "count": 0,      # quadros colocados na fila
                "salvos": 0,     # quadros já escritos no disco
                "perdidos": 0,   # descartados por fila cheia
                "descartados_taxa": 0,  # descartados por taxa reduzida (modo PARADO)
                "ult_ts": 0.0,   # instante do último quadro colocado na fila
                "modos": [{"modo": "MOVIMENTO" if auto else "CONTINUA", "desde": agora}],
                "frames": [],    # só a thread de gravação mexe aqui
                "started": agora,
                "inicio_iso": _iso(agora),
                "vista": dict(self.view),
                "piso_vazio": self.ref is not None,
                "erro": None,
                "fdep": None,    # arquivos da sessão, abertos pela thread de gravação
                "fconf": None,
                "forma": None,
                "fechado": False,
                "avaliacoes": 0,   # avaliações de presença desta passagem (gatilho)
                "inteiro_n": 0,    # avaliações com o animal inteiro na imagem
                "toca_n": 0,       # avaliações com o animal encostando na borda
            }
            self.stop_flag = False
            return self.rec["name"]

    def stop(self):
        with self.lock:
            if self.rec is None:
                return None
            self.stop_flag = True
            return self.rec["name"]

    def point(self, fx, fy):
        d, _ = self._quadro_vista()
        mm, x, y = _ponto(d, fx, fy)
        return {"mm": mm, "x": x, "y": y,
                "resolucao": None if d is None else list(d.shape[::-1])}

    def nuvem(self, passo=2):
        """Profundidade em uint16 (mm), já orientada e subamostrada, com intrínsecas aproximadas."""
        d, vw = self._quadro_vista()
        if d is None:
            return None, None
        h, w = d.shape
        sub = np.nan_to_num(d[::passo, ::passo], nan=0.0, posinf=0.0, neginf=0.0)
        sub = np.clip(sub, 0, 65535).astype("<u2")
        girado = vw["rot"] in (90, 270)  # horizontal da imagem passa a ser o vertical do sensor
        fov_h = FOV_V_DEG if girado else FOV_H_DEG
        fov_v = FOV_H_DEG if girado else FOV_V_DEG
        info = {
            "largura": int(sub.shape[1]),
            "altura": int(sub.shape[0]),
            "passo": passo,
            "fx": (w / 2) / math.tan(math.radians(fov_h / 2)),
            "fy": (h / 2) / math.tan(math.radians(fov_v / 2)),
            "cx": (w - 1) / 2,
            "cy": (h - 1) / 2,
        }
        return info, sub.tobytes()

    def status(self):
        d, vw = self._quadro_vista()
        mm, _, _ = _ponto(d, 0.5, 0.5)
        presenca = self._presenca(d)
        with self.lock:
            rec = self.rec
            g = None
            if rec is not None:
                g = {
                    "sessao": rec["name"],
                    "quadros": rec["count"],
                    "salvos": rec["salvos"],
                    "perdidos": rec["perdidos"],
                    "decorrido_s": round(time.time() - rec["started"], 1),
                    "erro": rec["erro"],
                    "parando": self.stop_flag,
                }
            return {
                "alcance_mm": self.range,
                "fps": round(self.fps, 1),
                "quadros_recebidos": self.frames_total,
                "centro_mm": mm,
                "fila": self.write_q.qsize(),
                "gravando": g,
                "config": dict(self.view),
                "referencia": self.ref is not None,
                "presenca": presenca,
                "gatilho": {
                    "automatico": self.gatilho_auto,
                    "estado": self.estado,
                    "modo": self.modo,
                    "sessao_auto": None if self.auto_rec is None else self.auto_rec["name"],
                },
            }

    def sessions(self):
        with self.lock:
            atual = None if self.rec is None else self.rec["name"]
        out = []

        def add(nome, d):
            arquivos = 0
            total = 0
            for e in os.scandir(d):
                if e.is_file():
                    arquivos += 1
                    total += e.stat().st_size
            meta = _ler_meta(d) or {}
            quadros = (meta.get("captura") or {}).get("quadros_salvos", meta.get("quadros"))
            out.append({"nome": nome, "arquivos": arquivos, "bytes": total,
                        "quadros": quadros, "gravando": nome == atual})

        # passagens ficam em AAAA-MM-DD/<passagem>; as primeiras gravações estão na raiz
        for nome in sorted(os.listdir(self.out_dir), reverse=True):
            d = os.path.join(self.out_dir, nome)
            if not os.path.isdir(d):
                continue
            if _e_sessao(d):
                add(nome, d)
                continue
            for sub in sorted(os.listdir(d), reverse=True):
                sd = os.path.join(d, sub)
                if os.path.isdir(sd) and _e_sessao(sd):
                    add(f"{nome}/{sub}", sd)
        return out

    def safe_path(self, rel):
        root = os.path.realpath(self.out_dir)
        p = os.path.realpath(os.path.join(root, rel))
        if p != root and not p.startswith(root + os.sep):
            return None
        return p

    def close(self):
        self.running = False
        self.proc.terminate()
        self.proc.join(timeout=5)
        self.thread.join(timeout=5)
        with self.lock:
            rec = self.rec
        if rec is not None:
            self._end(rec)
        self.write_q.put(("sair",))
        self.writer.join(timeout=60)


def _toca_borda(mask, margem=M_BORDA):
    """True se a máscara encosta numa das bordas da imagem (com a margem)."""
    m = margem
    return bool(mask[:m].any() or mask[-m:].any() or mask[:, :m].any() or mask[:, -m:].any())


def _validade(rec, n_salvos):
    """Bloco 'validade' do manifesto, a partir das avaliações de presença da passagem."""
    aval = rec.get("avaliacoes", 0)
    if not rec.get("auto") or aval == 0:
        return {"animal_inteiro_no_quadro": None, "passagem_valida": None,
                "obs": "sem avaliação de presença nesta passagem"}
    inteiro = rec.get("inteiro_n", 0) > 0
    return {
        "animal_inteiro_no_quadro": inteiro,
        "avaliacoes_presenca": aval,
        "avaliacoes_tocando_borda": rec.get("toca_n", 0),
        "passagem_valida": bool(inteiro and n_salvos > 0),
        "obs": "avaliado sobre a máscara do animal a ~10 Hz, não sobre cada quadro salvo",
    }


def compactar_arquivo(caminho, ocioso=lambda: True):
    """Comprime `caminho` em `caminho.gz` (gzip nível 1), confere o CRC e só então
    remove o original. Pausa entre blocos enquanto `ocioso()` for falso. Devolve True
    se concluiu."""
    tmp = caminho + ".gz.tmp"
    try:
        crc_orig = 0
        with open(caminho, "rb") as src, gzip.open(tmp, "wb", compresslevel=1) as dst:
            while True:
                while not ocioso():
                    time.sleep(0.5)  # gravação em curso: a compactação espera
                bloco = src.read(COMPACT_BLOCO)
                if not bloco:
                    break
                crc_orig = zlib.crc32(bloco, crc_orig)
                dst.write(bloco)
        crc_dec = 0
        with gzip.open(tmp, "rb") as f:
            while True:
                while not ocioso():  # a verificação também não compete com a gravação
                    time.sleep(0.5)
                bloco = f.read(COMPACT_BLOCO)
                if not bloco:
                    break
                crc_dec = zlib.crc32(bloco, crc_dec)
        if crc_dec != crc_orig:
            os.remove(tmp)
            return False
        os.replace(tmp, caminho + ".gz")
        os.remove(caminho)
        return True
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        return False


def _marca_compactado(pasta):
    """Atualiza o manifesto com a compactação e a lista atual de arquivos."""
    caminho = os.path.join(pasta, ARQ_META)
    if not os.path.exists(caminho):
        return
    with open(caminho, encoding="utf-8") as f:
        meta = json.load(f)
    arquivos = [{"nome": n, "bytes": os.path.getsize(os.path.join(pasta, n))}
                for n in sorted(os.listdir(pasta)) if n != ARQ_META]
    meta["arquivos"] = arquivos
    if os.path.exists(os.path.join(pasta, ARQ_PROF + ".gz")):
        meta["sensor"]["compactacao"] = {"formato": "gzip", "nivel": 1,
                                         "verificado_crc32": True}
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def _mediana(frames):
    """Mediana temporal ignorando zeros (sem leitura)."""
    st = np.stack(frames).astype(np.float32)
    st[st <= 0] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pixel sem nenhuma leitura gera aviso
        return np.nan_to_num(np.nanmedian(st, axis=0), nan=0.0)


def _partes(data, h, w, tem_conf):
    """Bytes de profundidade e de confiança de uma mensagem do processo da câmera."""
    n = h * w
    mv = memoryview(data)
    dep_b = mv[HDR.size:HDR.size + 2 * n]
    conf_b = mv[HDR.size + 2 * n:HDR.size + 6 * n] if tem_conf else None
    return dep_b, conf_b


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    cam = None
    index_html = b""

    def log_message(self, fmt, *args):  # sem log de cada requisição
        pass

    def _headers(self, ctype, length, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def _send(self, body, ctype, code=200):
        self._headers(ctype, len(body), code)
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", code)

    def do_GET(self):
        url = urlparse(self.path)
        path = unquote(url.path)
        if path == "/":
            return self._send(self.index_html, "text/html; charset=utf-8")
        if path == "/stream.mjpg":
            return self._stream()
        if path == "/api/status":
            return self._json(self.cam.status())
        if path == "/api/sessoes":
            return self._json(self.cam.sessions())
        if path == "/api/ponto":
            q = parse_qs(url.query)
            try:
                fx = min(max(float(q.get("fx", ["0.5"])[0]), 0.0), 1.0)
                fy = min(max(float(q.get("fy", ["0.5"])[0]), 0.0), 1.0)
            except ValueError:
                return self._json({"erro": "coordenadas inválidas"}, 400)
            return self._json(self.cam.point(fx, fy))
        if path == "/api/nuvem":
            q = parse_qs(url.query)
            try:
                passo = min(max(int(q.get("passo", ["2"])[0]), 1), 4)
            except ValueError:
                return self._json({"erro": "passo inválido"}, 400)
            info, body = self.cam.nuvem(passo)
            if info is None:
                return self._json({"erro": "ainda sem quadro"}, 503)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Nuvem", json.dumps(info))
            self.end_headers()
            return self.wfile.write(body)
        if path == "/api/legenda.png":
            return self._send(self.cam.legend_png, "image/png")
        if path == "/api/calibracao":
            return self._json(self.cam.ultima_calibracao())
        if path == "/api/calibracao/comparacao":
            q = parse_qs(url.query)
            try:
                larg = float(q.get("largura", ["0"])[0])
                alt = float(q.get("altura", ["0"])[0])
            except ValueError:
                return self._json({"erro": "tamanho inválido"}, 400)
            return self._json(self.cam.comparar_calibracoes(larg, alt))
        if path.startswith("/arquivos/"):
            return self._files(path[len("/arquivos/"):])
        self.send_error(404)

    def do_POST(self):
        url = urlparse(self.path)
        path = url.path
        q = parse_qs(url.query)
        try:
            if path == "/api/foto":
                return self._json({"sessao": self.cam.start(max_frames=1, origem="FOTO")})
            if path == "/api/gravar/iniciar":
                return self._json({"sessao": self.cam.start()})
            if path == "/api/gravar/parar":
                return self._json({"sessao": self.cam.stop()})
            if path == "/api/referencia":
                self.cam.referencia()
                return self._json({"ok": True})
            if path == "/api/calibracao":
                try:
                    larg = float(q["largura"][0])
                    alt = float(q["altura"][0])
                    dist = float(q["distancia"][0])
                except (KeyError, ValueError):
                    return self._json({"erro": "informe largura, altura e distância em mm"}, 400)
                if not (0 < larg < 2000 and 0 < alt < 2000 and 50 <= dist <= 5000):
                    return self._json({"erro": "valores fora do intervalo"}, 400)
                area = None
                if any(k in q for k in ("x0", "y0", "x1", "y1")):
                    try:
                        area = tuple(float(q[k][0]) for k in ("x0", "y0", "x1", "y1"))
                    except (KeyError, ValueError):
                        return self._json({"erro": "área inválida"}, 400)
                    x0, y0, x1, y1 = area
                    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                        return self._json({"erro": "área fora da imagem"}, 400)
                return self._json(self.cam.calibrar(larg, alt, dist, area))
            if path == "/api/gatilho":
                ativo = q.get("ativo", ["0"])[0] in ("1", "true", "on")
                self.cam.set_gatilho(ativo)
                return self._json({"automatico": ativo})
            if path == "/api/config":
                novo = self.cam.get_view()
                try:
                    if "rot" in q:
                        novo["rot"] = int(q["rot"][0])
                    if "filtro" in q:
                        novo["filtro"] = int(q["filtro"][0])
                except ValueError:
                    return self._json({"erro": "parâmetro inválido"}, 400)
                for k in ("fh", "fv"):
                    if k in q:
                        novo[k] = q[k][0] in ("1", "true", "on")
                v = validar_vista(novo)
                if v is None:
                    return self._json({"erro": "orientação ou filtro inválido"}, 400)
                self.cam.set_view(v)
                return self._json(v)
        except RuntimeError as e:
            return self._json({"erro": str(e)}, 409)
        self.send_error(404)

    def _stream(self):
        cam = self.cam
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.close_connection = True
        last = -1
        try:
            while True:
                with cam.cond:
                    cam.viewer_seen = time.time()
                    cam.cond.wait_for(
                        lambda: cam.preview_jpg is not None and cam.preview_seq != last,
                        timeout=1.0)
                    jpg, seq = cam.preview_jpg, cam.preview_seq
                if jpg is None or seq == last:
                    continue
                last = seq
                self.wfile.write(
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n"
                )
        except (BrokenPipeError, ConnectionResetError):
            pass  # navegador fechou a aba

    def _files(self, rel):
        rel = rel.strip("/")
        p = self.cam.safe_path(rel)
        if p is None or not os.path.exists(p):
            return self.send_error(404)
        if os.path.isdir(p):
            links = []
            for n in sorted(os.listdir(p)):
                href = "/arquivos/" + quote(f"{rel}/{n}".strip("/"))
                if os.path.isdir(os.path.join(p, n)):
                    href += "/"
                links.append(f'<li><a href="{href}">{html.escape(n)}</a></li>')
            body = (
                "<!doctype html><meta charset='utf-8'>"
                f"<title>{html.escape(rel)}</title>"
                f"<h3>{html.escape(rel)}</h3><p><a href='/'>voltar</a></p>"
                f"<ul>{''.join(links)}</ul>"
            ).encode("utf-8")
            return self._send(body, "text/html; charset=utf-8")
        ctype = CTYPES.get(os.path.splitext(p)[1].lower(), "application/octet-stream")
        # envia em blocos: arquivos grandes não devem ser carregados inteiros na RAM do Pi
        with open(p, "rb") as f:
            self._headers(ctype, os.path.getsize(p))
            shutil.copyfileobj(f, self.wfile)


def main():
    ap = argparse.ArgumentParser(description="Visualizador/gravador da Arducam ToF")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--range", type=int, choices=[2000, 4000], default=4000,
                    help="alcance da câmera em mm (2000 ou 4000)")
    ap.add_argument("--out", default=os.path.expanduser("~/tof_capturas"),
                    help="pasta onde as passagens são gravadas")
    ap.add_argument("--png", action="store_true",
                    help="também grava um PNG colorido por quadro (mais lento no Pi)")
    args = ap.parse_args()

    cam = TofCamera(args.range, args.out, save_png=args.png)
    Handler.cam = cam
    with open(os.path.join(HERE, "index.html"), "rb") as f:
        Handler.index_html = f.read()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Pronto. Abra no navegador: http://<ip-do-raspberry>:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        cam.close()


if __name__ == "__main__":
    import signal

    def _encerra(_sig, _frame):
        raise KeyboardInterrupt  # SIGTERM segue o mesmo caminho do Ctrl+C: fecha a câmera

    signal.signal(signal.SIGTERM, _encerra)
    mp.freeze_support()
    main()
