"""Fachada da câmera: junta os módulos e expõe a API que o servidor HTTP usa.

Responsabilidades desta classe:
  - processo da câmera e thread que recebe os quadros;
  - estado da visualização (orientação, média temporal, piso vazio, pré-visualização);
  - decisão de gravar cada quadro (passagem manual ou automática, com modos);
  - chamadas de calibração e de consulta.

O disco fica com `Gravador`; a decisão de início, modo e fim fica com `Gatilho`.
"""

import math
import multiprocessing as mp
import os
import threading
import time
from collections import deque

import cv2
import numpy as np

from . import calibracao, camera_proc, imagem, manifesto, operacao
from .config import (
    CAL_QUADROS,
    CAL_TOLERANCIA_MM,
    CALIBRACAO,
    CALIBRACAO_HIST,
    CAMERA_SEM_QUADRO_S,
    FOV_H_DEG,
    FOV_V_DEG,
    HIST_MAX,
    MASCARA_QUADROS,
    PRESENCA_DIF_MM,
    PRESENCA_FRAC,
    PREVIEW_FPS,
    VIEWER_TIMEOUT,
)
from .desligamento import encerra_com_seguranca
from .gatilho import Gatilho
from .gravador import Gravador
from .quadro import HDR, decodifica_cabecalho, partes


class TofCamera:
    """Dona da câmera (num processo próprio), da visualização e da gravação.

    iniciar_camera=False cria o objeto sem hardware: usado pelos testes, que
    alimentam quadros diretamente por `_processa_quadro`.
    """

    def __init__(
        self, max_range, out_dir, save_png=False, iniciar_camera=True, ligada_no_inicio=False
    ):
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.range = max_range
        self.running = True

        # visualização
        self.view = imagem.ler_vista()
        self.hist = deque(maxlen=HIST_MAX)  # média temporal (visualização)
        self.hist_cal = deque(maxlen=CAL_QUADROS)  # calibração: mais quadros, menos ruído
        self.ref = None  # piso vazio, na orientação de quando foi tirado
        self._cache = None
        self.preview_jpg = None
        self.preview_seq = 0
        self.viewer_seen = 0.0  # último pedido do stream
        self.depth_last = None
        self.last_ts = 0.0
        self.frames_total = 0
        self.fps = 0.0
        self._fps_t0 = time.time()
        self._fps_n = 0
        self._last_preview = 0.0
        self.legend_png = imagem.legenda_png()

        # gravação e gatilho
        self.gravador = Gravador(out_dir, max_range, save_png)
        self.gatilho = Gatilho(self.gravador, self._mascara_estavel, self._contexto_passagem)

        self.proc = None
        self.pipe_recv = None
        self.thread = None
        # Câmera desligada por padrão (economia de energia): o operador liga pela página.
        # iniciar_camera=False é o modo de teste: os quadros são alimentados direto.
        self._ligada = False
        self._desligando = False
        self.ultima_queda = None
        self.saude = None  # Saude dos sensores, quando o ciclo do lote estiver ligado
        self.gravador.iniciar_threads(compactar=iniciar_camera)
        if not iniciar_camera:
            self._ligada = True
        elif ligada_no_inicio:
            self.ligar()

    @property
    def ligada(self):
        return self._ligada

    def ligar(self):
        """Sobe o processo da câmera e a thread de recepção. Idempotente."""
        with self.lock:
            if self._ligada:
                return
        self._desligando = False
        self._iniciar_processo(self.range)  # levanta RuntimeError se a câmera não abrir
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        with self.lock:
            self._ligada = True

    def desligar(self):
        """Encerra a gravação em curso, derruba o processo da câmera e zera o estado de quadros."""
        self.gatilho.ativo = False
        self.gatilho.fecha()
        rec, _ = self.gravador.atual()
        if rec is not None:
            self.gravador.fechar(rec)  # a thread de escrita ainda grava o que estava na fila
        with self.lock:
            if not self._ligada:
                return
            self._desligando = True
        if self.proc is not None:
            self.proc.terminate()
            self.proc.join(timeout=5)
        if self.thread is not None:
            self.thread.join(timeout=3)
        with self.lock:
            self._ligada = False
            self.fps = 0.0
            self.proc = None
            self.thread = None

    def _registra_queda(self):
        """Guarda hora e código de saída do processo da câmera, para o painel mostrar a causa."""
        codigo = None
        if self.proc is not None:
            self.proc.join(timeout=2)
            codigo = self.proc.exitcode
        self.ultima_queda = {"hora": time.strftime("%H:%M:%S"), "codigo": codigo}

    def _exige_ligada(self):
        if not self._ligada:
            raise RuntimeError("câmera desligada: ligue a câmera primeiro")

    def _iniciar_processo(self, max_range):
        ctx = mp.get_context("spawn")  # processo limpo, sem herdar threads do servidor
        self.pipe_recv, envia = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=camera_proc.executa, args=(envia, max_range), daemon=True)
        self.proc.start()
        envia.close()
        estado, valor = self.pipe_recv.recv()
        if estado == "erro":
            self.proc.join(timeout=5)
            raise RuntimeError(valor)
        self.range = valor
        self.gravador.alcance = valor

    # ---------- recepção de quadros ----------

    def _loop(self):
        while self.running:
            try:
                data = self.pipe_recv.recv_bytes()  # libera o GIL enquanto espera
            except (EOFError, OSError):
                if not self._desligando:
                    self._registra_queda()
                    print("câmera parou: o processo da câmera não responde mais", flush=True)
                with self.lock:
                    self.fps = 0.0
                break
            self._processa_quadro(data)

    def _processa_quadro(self, data):
        """Caminho de um quadro: visualização, gatilho e gravação."""
        ts, h, w, tem_conf = decodifica_cabecalho(data)
        depth = (
            np.frombuffer(data, dtype="<u2", count=h * w, offset=HDR.size)
            .reshape(h, w)
            .astype(np.float32)
        )
        with self.lock:
            visto = (ts - self.viewer_seen) < VIEWER_TIMEOUT
            self.depth_last = depth
            self.hist.append(depth)
            self.hist_cal.append(depth)
            self.last_ts = ts
            self.frames_total += 1
        self._atualiza_fps(ts)
        if visto and ts - self._last_preview >= 1.0 / PREVIEW_FPS:
            self._atualiza_preview()
            self._last_preview = ts
        self.gatilho.processa(ts, data, h, w, tem_conf)
        self._grava_quadro(ts, data, h, w, tem_conf)

    def _atualiza_fps(self, ts):
        self._fps_n += 1
        if ts - self._fps_t0 >= 1.0:
            with self.lock:
                self.fps = self._fps_n / (ts - self._fps_t0)
            self._fps_n, self._fps_t0 = 0, ts

    def _grava_quadro(self, ts, data, h, w, tem_conf):
        rec, parar = self.gravador.atual()
        if rec is None:
            return
        if parar:
            self.gravador.fechar(rec)
            return
        if rec["auto"]:
            self.gatilho.guarda_recente(ts, data, h, w, tem_conf)
            if self.gatilho.descarta(rec, ts):
                rec["descartados_taxa"] += 1
                return
            self.gatilho.recupera_se_preciso(rec, ts)
        dep_b, conf_b = partes(data, h, w, tem_conf)
        self.gravador.enfileira(rec, ts, (h, w), dep_b, conf_b)

    # ---------- visualização ----------

    def _quadro_vista(self):
        """Quadro com média temporal e orientação aplicadas. Não altera o quadro bruto."""
        with self.lock:
            if not self.hist:
                return None, None
            vista = dict(self.view)
            n = vista["filtro"]
            frames = list(self.hist)[-n:]
            chave = (self.frames_total, n, vista["rot"], vista["fh"], vista["fv"])
            if self._cache is not None and self._cache[0] == chave:
                return self._cache[1], vista
        base = frames[-1] if n == 1 else imagem.mediana(frames)
        out = imagem.orientar(base, vista)
        with self.lock:
            self._cache = (chave, out)
        return out, vista

    def _atualiza_preview(self):
        vista, _ = self._quadro_vista()
        if vista is None:
            return
        ok, jpg = cv2.imencode(
            ".jpg", imagem.colorir(vista, self.range), [cv2.IMWRITE_JPEG_QUALITY, 80]
        )
        if ok:
            with self.cond:
                self.preview_jpg = jpg.tobytes()
                self.preview_seq += 1
                self.cond.notify_all()

    def _mascara_estavel(self):
        """Máscara do animal (mediana curta, orientada) e a região válida."""
        with self.lock:
            ref = self.ref
            if not self.hist or ref is None:
                return None, None
            frames = list(self.hist)[-MASCARA_QUADROS:]
            vista = dict(self.view)
        d = imagem.orientar(imagem.mediana(frames), vista)
        if d.shape != ref.shape:
            return None, None
        valid = (d > 0) & (ref > 0)
        return valid & (d < ref - PRESENCA_DIF_MM), valid

    def _contexto_passagem(self):
        with self.lock:
            return dict(self.view), self.ref is not None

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

    def get_view(self):
        with self.lock:
            return dict(self.view)

    def set_view(self, nova):
        with self.lock:
            self.view = dict(nova)
            self.ref = None  # o piso vazio fica preso à orientação em que foi tirado
            self._cache = None
        imagem.salvar_vista(nova)

    def referencia(self):
        self._exige_ligada()
        d, _ = self._quadro_vista()
        if d is None:
            raise RuntimeError("ainda sem quadro")
        with self.lock:
            self.ref = d.copy()

    def set_gatilho(self, ativo):
        if ativo:
            self._exige_ligada()
        if ativo and self.ref is None:
            raise RuntimeError("defina o piso vazio antes de ativar o gatilho automático")
        self.gatilho.ativo = bool(ativo)

    def point(self, fx, fy):
        d, _ = self._quadro_vista()
        mm, x, y = imagem.ponto(d, fx, fy)
        return {"mm": mm, "x": x, "y": y, "resolucao": None if d is None else list(d.shape[::-1])}

    def nuvem(self, passo=2):
        """Profundidade (uint16, mm) orientada e subamostrada, com intrínsecas aproximadas."""
        d, vista = self._quadro_vista()
        if d is None:
            return None, None
        h, w = d.shape
        sub = np.nan_to_num(d[::passo, ::passo], nan=0.0, posinf=0.0, neginf=0.0)
        sub = np.clip(sub, 0, 65535).astype("<u2")
        girado = vista["rot"] in (90, 270)  # horizontal da imagem é a vertical do sensor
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
        # os métodos chamados aqui pegam o próprio lock: não se chama nada com o lock já tomado
        d, _ = self._quadro_vista()
        mm, _, _ = imagem.ponto(d, 0.5, 0.5)
        presenca = self._presenca(d)
        rec, _ = self.gravador.atual()
        gravando = None if rec is None else self.gravador.resumo(rec)
        passagem = self.gatilho.passagem
        if gravando is not None:
            gravando["modo_gravacao"] = self._modo_gravacao(rec)
        with self.lock:
            fps = round(self.fps, 1)
            config = dict(self.view)
            referencia = self.ref is not None
            total = self.frames_total
            ultimo_quadro = self.last_ts
        agora = time.time()
        quadro_ha_s = round(agora - ultimo_quadro, 1) if ultimo_quadro else None
        # câmera desligada não é falha: o alerta só vale com a câmera ligada
        camera_parada = self._ligada and (quadro_ha_s is None or quadro_ha_s > CAMERA_SEM_QUADRO_S)
        geral = self.gravador.resumo_geral()
        disco = operacao.disco(self.gravador.out_dir)
        sistema = operacao.sistema()
        erro = gravando["erro"] if gravando else None
        return {
            "alcance_mm": self.range,
            "camera": {"ligada": self._ligada},
            "fps": fps,
            "quadros_recebidos": total,
            "quadro_ha_s": quadro_ha_s,
            "centro_mm": mm,
            "fila": self.gravador.tamanho_fila(),
            "gravando": gravando,
            "config": config,
            "referencia": referencia,
            "presenca": presenca,
            "gatilho": {
                "automatico": self.gatilho.ativo,
                "estado": self.gatilho.estado,
                "modo": self.gatilho.modo,
                "sessao_auto": None if passagem is None else passagem["name"],
            },
            "operacao": {
                "disco": disco,
                "sistema": sistema,
                "ultima_passagem": geral["ultima"],
                "perdidos_total": geral["perdidos_total"],
                "compactacoes_pendentes": self.gravador.compactacoes_pendentes(),
                "alimentacao": operacao.le_throttled(),
                "ultima_queda": self.ultima_queda,
                "alertas": operacao.alertas(
                    disco,
                    sistema,
                    geral["ultima"],
                    camera_parada=camera_parada,
                    erro=erro,
                    alimentacao=operacao.le_throttled(),
                    queda=self.ultima_queda,
                    sensores=self.saude.avisos(time.time()) if self.saude else [],
                ),
            },
        }

    def _modo_gravacao(self, rec):
        """Taxa com que a passagem em curso está sendo gravada."""
        if rec["auto"] and self.gatilho.modo == "PARADO":
            return "PARADO"  # animal imóvel: taxa reduzida
        return "CHEIA"

    def instantaneo_jpg(self):
        """Uma imagem colorida do último quadro, para a visão de resumo (sem vídeo)."""
        vista, _ = self._quadro_vista()
        if vista is None:
            return None
        ok, jpg = cv2.imencode(
            ".jpg", imagem.colorir(vista, self.range), [cv2.IMWRITE_JPEG_QUALITY, 80]
        )
        return jpg.tobytes() if ok else None

    def sessions(self):
        rec, _ = self.gravador.atual()
        return manifesto.listar_sessoes(self.gravador.out_dir, None if rec is None else rec["name"])

    def safe_path(self, rel):
        """Caminho absoluto dentro da pasta de saída, ou None se escapar dela."""
        raiz = os.path.realpath(self.gravador.out_dir)
        p = os.path.realpath(os.path.join(raiz, rel))
        if p != raiz and not p.startswith(raiz + os.sep):
            return None
        return p

    # ---------- comandos de gravação ----------

    def start(self, max_frames=None, origem="MANUAL"):
        self._exige_ligada()
        vista, piso = self._contexto_passagem()
        return self.gravador.abrir(origem, max_frames=max_frames, vista=vista, piso_vazio=piso)

    def stop(self):
        return self.gravador.pedir_parada()

    def encerrar_gravacoes(self):
        """Fecha a passagem em curso (automática ou manual) e espera tudo ser escrito."""
        self.gatilho.fecha()
        rec, _ = self.gravador.atual()
        if rec is not None:
            self.gravador.fechar(rec)
        self.gravador.esperar_escrita()
        self.gravador.encerrar_compactacao()

    # ---------- calibração ----------

    def calibrar(self, largura, altura, distancia, area_frac=None):
        self._exige_ligada()
        """Calibração com objeto de tamanho conhecido, sobre os últimos quadros.

        area_frac: (x0, y0, x1, y1) em frações da imagem exibida; sem área, o objeto
        é procurado automaticamente.
        """
        with self.lock:
            frames = list(self.hist_cal)
            vista = dict(self.view)
        if not frames:
            raise RuntimeError("ainda sem quadro")
        D = imagem.orientar(imagem.mediana(frames), vista)
        h, w = D.shape
        area = None
        if area_frac is not None:
            fx0, fy0, fx1, fy1 = area_frac
            area = (int(fx0 * w), int(fy0 * h), int(math.ceil(fx1 * w)), int(math.ceil(fy1 * h)))
        girado = vista["rot"] in (90, 270)
        try:
            r = calibracao.analisa(
                D,
                largura,
                altura,
                distancia,
                tolerancia_mm=CAL_TOLERANCIA_MM,
                area=area,
                fov_h_deg=FOV_V_DEG if girado else FOV_H_DEG,
                fov_v_deg=FOV_H_DEG if girado else FOV_V_DEG,
            )
        except ValueError as e:
            raise RuntimeError(str(e))
        r["area_selecionada"] = area_frac is not None
        r["quadros_usados"] = len(frames)
        r["quando"] = manifesto.iso(time.time())
        r["objeto_mm"] = {"largura": largura, "altura": altura}
        calibracao.salvar_ultima(CALIBRACAO, r)
        calibracao.acrescenta_historico(CALIBRACAO_HIST, r)
        return r

    def ultima_calibracao(self):
        return calibracao.ler_ultima(CALIBRACAO)

    def comparar_calibracoes(self, largura, altura):
        return calibracao.comparar(calibracao.ler_historico(CALIBRACAO_HIST), largura, altura)

    # ---------- encerramento ----------

    def close(self):
        """Encerramento seguro (SIGTERM ou Ctrl+C): fecha a passagem, espera a escrita, depois a câmera."""
        self.running = False
        self.gatilho.ativo = False
        self.gatilho.fecha()
        encerra_com_seguranca(self.gravador)
        if self.proc is not None:
            self.proc.terminate()
            self.proc.join(timeout=5)
        if self.thread is not None:
            self.thread.join(timeout=5)
