"""Gravação em disco: abre e fecha passagens, enfileira quadros e escreve os arquivos.

Dois caminhos de execução:
  - quem captura quadros chama `enfileira` (rápido: só coloca na fila);
  - uma thread própria tira da fila e escreve no disco. Se a fila encher, o quadro
    é descartado e contado, sem travar a captura.

Uma thread separada compacta as passagens fechadas, quando o sistema está ocioso.
"""

import json
import os
import queue
import shutil
import threading
import time
from collections import deque

import cv2
import numpy as np

from . import compactacao, manifesto
from .config import ARQ_CONF, ARQ_META, ARQ_PROF, DISK_CHECK_EVERY, MIN_FREE_BYTES, QUEUE_MAX
from .imagem import colorir

# tipos de mensagem da fila de escrita
_QUADRO, _FIM, _SAIR = "frame", "fim", "sair"


class Gravador:
    def __init__(self, out_dir, alcance_mm=4000, salvar_png=False):
        self.out_dir = out_dir
        self.alcance = alcance_mm
        self.salvar_png = salvar_png
        os.makedirs(out_dir, exist_ok=True)
        self.lock = threading.Lock()
        self.rec = None  # passagem em gravação, ou None
        self.stop_flag = False  # parada pedida; efetivada pela thread de recepção
        self.fila = queue.Queue(maxsize=QUEUE_MAX)
        self.compactar_q = queue.Queue()
        self.ultima = None  # resumo da última passagem fechada (para a operação)
        self.perdidos_total = 0  # quadros descartados por fila cheia, desde o início
        self._writer = threading.Thread(target=self._escreve, daemon=True)
        self._compactor = threading.Thread(target=self._compacta, daemon=True)

    def iniciar_threads(self, compactar=True):
        """Inicia a escrita e, se `compactar`, a compactação das passagens fechadas."""
        self._writer.start()
        if compactar:
            self._compactor.start()

    # ---------- ciclo de vida de uma passagem ----------

    def abrir(self, origem, max_frames=None, vista=None, piso_vazio=False):
        """Cria a pasta e o registro da passagem. Devolve o nome relativo à pasta de saída."""
        if shutil.disk_usage(self.out_dir).free < MIN_FREE_BYTES:
            raise RuntimeError("pouco espaço livre no disco (mínimo 200 MB)")
        with self.lock:
            if self.rec is not None:
                raise RuntimeError("já existe uma gravação em andamento")
            agora = time.time()
            auto = origem == "GATILHO_PRESENCA"
            dia = time.strftime("%Y-%m-%d", time.localtime(agora))
            pasta_dia = os.path.join(self.out_dir, dia)
            os.makedirs(pasta_dia, exist_ok=True)
            pasta = _pasta_livre(pasta_dia, _nome_passagem(agora))
            os.makedirs(pasta)
            self.rec = _novo_registro(
                pasta, dia, origem, auto, max_frames, agora, vista or {}, piso_vazio
            )
            self.stop_flag = False
            return self.rec["name"]

    def pedir_parada(self):
        """Pede a parada da passagem atual. Devolve o nome, ou None se não há gravação."""
        with self.lock:
            if self.rec is None:
                return None
            self.stop_flag = True
            return self.rec["name"]

    def fechar(self, rec):
        """Encerra a passagem. Idempotente: a thread de escrita fecha os arquivos depois."""
        with self.lock:
            if rec["fechado"]:
                return
            rec["fechado"] = True
            if self.rec is rec:
                self.rec = None
                self.stop_flag = False
        self.fila.put((_FIM, rec))

    def atual(self):
        """Passagem em gravação e se a parada foi pedida."""
        with self.lock:
            return self.rec, self.stop_flag

    def ocioso(self):
        """Sem gravação em curso e sem quadros esperando o disco."""
        with self.lock:
            return self.rec is None and self.fila.empty()

    def enfileira(self, rec, ts, forma, dep_b, conf_b):
        """Coloca um quadro na fila de escrita. Se a fila estiver cheia, descarta e conta."""
        with self.lock:
            i = rec["count"]
        try:
            self.fila.put_nowait((_QUADRO, rec, i, ts, forma, dep_b, conf_b))
        except queue.Full:
            with self.lock:
                rec["perdidos"] += 1
                self.perdidos_total += 1
            return
        with self.lock:
            rec["count"] = i + 1
            rec["ult_ts"] = ts
            concluida = bool(rec["max"]) and rec["count"] >= rec["max"]
        if concluida:
            self.fechar(rec)

    def resumo(self, rec):
        """Estado da passagem para a página (sem expor o registro inteiro)."""
        with self.lock:
            return {
                "sessao": rec["name"],
                "quadros": rec["count"],
                "salvos": rec["salvos"],
                "perdidos": rec["perdidos"],
                "decorrido_s": round(time.time() - rec["started"], 1),
                "taxa_fps": _taxa(rec["instantes"]),
                "erro": rec["erro"],
                "parando": self.stop_flag,
            }

    def tamanho_fila(self):
        return self.fila.qsize()

    def compactacoes_pendentes(self):
        return self.compactar_q.qsize()

    def resumo_geral(self):
        """Totais e última passagem, para a tela de operação."""
        with self.lock:
            return {
                "ultima": None if self.ultima is None else dict(self.ultima),
                "perdidos_total": self.perdidos_total,
            }

    def esperar_escrita(self):
        """Espera a fila de escrita esvaziar e encerra a thread de escrita."""
        self.fila.put((_SAIR,))
        self._writer.join(timeout=60)

    def encerrar_compactacao(self):
        self.compactar_q.put(None)

    # ---------- threads ----------

    def _escreve(self):
        while True:
            item = self.fila.get()
            tipo = item[0]
            if tipo == _SAIR:
                break
            if tipo == _FIM:
                self._finaliza(item[1])
                continue
            _, rec, i, ts, forma, dep_b, conf_b = item
            with self.lock:
                if rec["erro"]:
                    continue
            self._grava_quadro(rec, i, ts, forma, dep_b, conf_b)

    def _grava_quadro(self, rec, i, ts, forma, dep_b, conf_b):
        h, w = forma
        try:
            # um arquivo sequencial por passagem: criar um arquivo por quadro é lento no SD
            if rec["fdep"] is None:
                rec["forma"] = [h, w]
                rec["fdep"] = open(os.path.join(rec["dir"], ARQ_PROF), "wb")
                if conf_b is not None:
                    rec["fconf"] = open(os.path.join(rec["dir"], ARQ_CONF), "wb")
            rec["fdep"].write(dep_b)
            if rec["fconf"] is not None:
                rec["fconf"].write(conf_b if conf_b is not None else bytes(4 * h * w))
            if self.salvar_png:
                prof = np.frombuffer(dep_b, dtype="<u2").reshape(h, w).astype(np.float32)
                cv2.imwrite(
                    os.path.join(rec["dir"], f"frame_{i:05d}.png"), colorir(prof, self.alcance)
                )
        except OSError as e:
            self._falha(rec, f"erro ao gravar: {e}")
            return
        rec["frames"].append({"indice": i, "t": ts})
        with self.lock:
            rec["salvos"] = len(rec["frames"])
            rec["instantes"].append(ts)
        if (i + 1) % DISK_CHECK_EVERY == 0 and shutil.disk_usage(
            self.out_dir
        ).free < MIN_FREE_BYTES:
            self._falha(rec, "disco cheio (mínimo 200 MB livres)")

    def _falha(self, rec, motivo):
        with self.lock:
            if rec["erro"] is None:
                rec["erro"] = motivo
            if self.rec is rec:
                self.stop_flag = True
        print(motivo, flush=True)

    def _finaliza(self, rec):
        for chave in ("fdep", "fconf"):
            fh = rec[chave]
            if fh is None:
                continue
            try:
                fh.flush()
                os.fsync(fh.fileno())
                fh.close()
            except OSError as e:
                print("erro ao fechar arquivo da passagem:", e, flush=True)
            rec[chave] = None
        with self.lock:
            perdidos = rec["perdidos"]
            erro = rec["erro"]
        meta = manifesto.montar(rec, perdidos, erro, time.time(), self.alcance)
        with self.lock:
            self.ultima = {
                "nome": rec["name"],
                "inicio": rec["inicio_iso"],
                "quadros": len(rec["frames"]),
                "perdidos": perdidos,
                "valida": meta["validade"]["passagem_valida"],
            }
        try:
            with open(os.path.join(rec["dir"], ARQ_META), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        except OSError as e:
            print("erro ao gravar metadata.json:", e, flush=True)
        self.compactar_q.put(rec["dir"])

    def _compacta(self):
        while True:
            pasta = self.compactar_q.get()
            if pasta is None:
                break
            try:
                for nome in (ARQ_PROF, ARQ_CONF):
                    caminho = os.path.join(pasta, nome)
                    if os.path.exists(caminho) and not os.path.exists(caminho + ".gz"):
                        compactacao.compactar_arquivo(caminho, ocioso=self.ocioso)
                compactacao.registra_no_manifesto(pasta)
            except OSError as e:
                print("erro ao compactar", pasta, e, flush=True)


def _taxa(instantes):
    """Quadros por segundo nos últimos quadros salvos, ou None se ainda não há dados."""
    if len(instantes) < 2:
        return None
    duracao = instantes[-1] - instantes[0]
    return round((len(instantes) - 1) / duracao, 1) if duracao > 0 else None


def _nome_passagem(agora):
    """ID_UNKNOWN_<AAAAMMDD_HHMMSS_mmm>, conforme o documento de ideia (seção 8.5)."""
    base = time.strftime("%Y%m%d_%H%M%S", time.localtime(agora))
    return f"ID_UNKNOWN_{base}_{int(agora * 1000) % 1000:03d}"


def _pasta_livre(pasta_dia, base):
    """Caminho que ainda não existe (duas passagens no mesmo milissegundo)."""
    pasta = os.path.join(pasta_dia, base)
    n = 1
    while os.path.exists(pasta):
        pasta = os.path.join(pasta_dia, f"{base}_{n}")
        n += 1
    return pasta


def _novo_registro(pasta, dia, origem, auto, max_frames, agora, vista, piso_vazio):
    """Estado inicial de uma passagem."""
    modo = "MOVIMENTO" if auto else "CONTINUA"
    return {
        "name": f"{dia}/{os.path.basename(pasta)}",
        "dir": pasta,
        "origem": origem,
        "auto": auto,
        "max": max_frames,
        "count": 0,  # quadros colocados na fila
        "salvos": 0,  # quadros já escritos no disco
        "perdidos": 0,  # descartados por fila cheia
        "descartados_taxa": 0,  # descartados pelo modo PARADO
        "ult_ts": 0.0,  # instante do último quadro colocado na fila
        "modos": [{"modo": modo, "desde": agora}],
        "frames": [],  # só a thread de escrita mexe aqui
        "started": agora,
        "inicio_iso": manifesto.iso(agora),
        "vista": dict(vista),
        "piso_vazio": piso_vazio,
        "erro": None,
        "fdep": None,  # arquivos abertos pela thread de escrita
        "fconf": None,
        "forma": None,
        "fechado": False,
        "instantes": deque(maxlen=60),  # instantes dos últimos quadros salvos (taxa atual)
        "avaliacoes": 0,  # avaliações de presença desta passagem (gatilho)
        "inteiro_n": 0,  # avaliações com o animal inteiro na imagem
        "toca_n": 0,  # avaliações com o animal encostando na borda
    }
