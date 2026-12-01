"""Gatilho automático: quando uma passagem começa e termina, e em que modo grava.

Máquina de estados (avaliada a ~10 Hz sobre a máscara do animal):

    OCIOSO --presença estável--> PASSAGEM --sem presença por SAIDA_S--> OCIOSO

Dentro da PASSAGEM há dois modos:
    MOVIMENTO  grava em taxa cheia;
    PARADO     grava PARADO_FPS quadros por segundo (animal imóvel).
O retorno ao movimento recupera os quadros descartados no último segundo.

Entradas: quadros (ts, bytes da mensagem). Saídas: chamadas ao gravador.
"""

from collections import deque

import numpy as np

from .config import (FPS_PRE, GATILHO_DEBOUNCE, GATILHO_PASSO, HISTERESE_AVALIACOES,
                     IOU_MOVIMENTO, PARADO_APOS_S, PARADO_FPS, PASSAGEM_MAX_S,
                     PRE_MOV_S, PRE_S, PRESENCA_FRAC, SAIDA_S)
from .imagem import toca_borda
from .quadro import partes

OCIOSO, PASSAGEM = "OCIOSO", "PASSAGEM"
MOVIMENTO, PARADO = "MOVIMENTO", "PARADO"


class Gatilho:
    """Decide o início, o modo e o fim de cada passagem automática.

    mascara_fn():  devolve (máscara do animal, região válida) ou (None, None)
    contexto_fn(): devolve (vista da captura, piso vazio definido?) para o registro
    """

    def __init__(self, gravador, mascara_fn, contexto_fn):
        self.gravador = gravador
        self._mascara = mascara_fn
        self._contexto = contexto_fn
        self.ativo = False
        self.estado = OCIOSO
        self.modo = MOVIMENTO
        self.passagem = None            # registro da passagem automática em curso
        self.pre = deque(maxlen=int(PRE_S * FPS_PRE))       # pré-registro (só em OCIOSO)
        self.recente = deque(maxlen=int(PRE_MOV_S * FPS_PRE))  # para o retorno ao movimento
        self._contador = 0
        self._presente = False
        self._presente_seq = 0
        self._ult_presente = 0.0
        self._inicio = 0.0
        self._mascara_ant = None
        self._mov_seq = 0
        self._est_seq = 0
        self._flush_pendente = False

    # ---------- entrada: um quadro por chamada ----------

    def processa(self, ts, data, h, w, tem_conf):
        """Atualiza o estado com um quadro e abre ou fecha a passagem quando for o caso."""
        if not self.ativo:
            self._desliga(ts, data, h, w, tem_conf)
            return
        self._contador += 1
        avalia = self._contador % GATILHO_PASSO == 0
        mask = None
        if avalia:
            mask = self._avalia_presenca()
        if self.estado == OCIOSO:
            self._ocioso(ts, data, h, w, tem_conf)
        else:
            self._passagem(ts, avalia, mask)

    def _desliga(self, ts, data, h, w, tem_conf):
        if self.passagem is not None:
            self.fecha()
        self.estado = OCIOSO
        self.modo = MOVIMENTO
        self._presente = False
        self._presente_seq = 0
        self.pre.append((ts, data, h, w, tem_conf))

    def _avalia_presenca(self):
        """Atualiza presença e sequência; devolve a máscara usada (ou None)."""
        mask, valid = self._mascara()
        if mask is None or not np.count_nonzero(valid):
            self._presente = False
        else:
            self._presente = np.count_nonzero(mask) / np.count_nonzero(valid) >= PRESENCA_FRAC
        self._presente_seq = self._presente_seq + 1 if self._presente else 0
        return mask

    def _ocioso(self, ts, data, h, w, tem_conf):
        if self._presente_seq >= GATILHO_DEBOUNCE and self._abre(ts):
            self.estado = PASSAGEM
            self._ult_presente = ts
            self._inicio = ts
            self._reinicia_movimento()
        else:
            self.pre.append((ts, data, h, w, tem_conf))

    def _passagem(self, ts, avalia, mask):
        if self._presente:
            self._ult_presente = ts
        if ts - self._ult_presente > SAIDA_S or ts - self._inicio > PASSAGEM_MAX_S:
            self.fecha()
            self.estado = OCIOSO
            self.modo = MOVIMENTO
            return
        if avalia and self._presente and mask is not None:
            self._registra_avaliacao(mask)
            if self._movimento(mask):
                self._mov_seq += 1
                self._est_seq = 0
            else:
                self._est_seq += 1
                self._mov_seq = 0
            periodo = GATILHO_PASSO / FPS_PRE
            if self.modo == MOVIMENTO and self._est_seq * periodo >= PARADO_APOS_S:
                self._muda_modo(PARADO, ts)
            elif self.modo == PARADO and self._mov_seq >= HISTERESE_AVALIACOES:
                self._muda_modo(MOVIMENTO, ts)

    def _registra_avaliacao(self, mask):
        """Conta se o animal esteve inteiro na imagem (para a validade da passagem)."""
        if self.passagem is None:
            return
        self.passagem["avaliacoes"] = self.passagem.get("avaliacoes", 0) + 1
        chave = "toca_n" if toca_borda(mask) else "inteiro_n"
        self.passagem[chave] = self.passagem.get(chave, 0) + 1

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

    def _muda_modo(self, modo, ts):
        self.modo = modo
        self._est_seq = 0
        self._mov_seq = 0
        if self.passagem is not None:
            self.passagem["modos"].append({"modo": modo, "desde": ts})
        if modo == MOVIMENTO:
            self._flush_pendente = True

    def _reinicia_movimento(self):
        self.modo = MOVIMENTO
        self._est_seq = 0
        self._mov_seq = 0
        self._mascara_ant = None
        self._flush_pendente = False
        self.recente.clear()

    # ---------- abertura e fechamento ----------

    def _abre(self, ts):
        """Abre a passagem e descarrega o pré-registro. Falso se não for possível."""
        if self.gravador.atual()[0] is not None:
            return False  # gravação manual em curso: o gatilho espera, sem alarde
        vista, piso = self._contexto()
        try:
            nome = self.gravador.abrir("GATILHO_PRESENCA", vista=vista, piso_vazio=piso)
        except RuntimeError as e:
            print("gatilho: não abriu passagem:", e, flush=True)
            return False
        rec, _ = self.gravador.atual()
        self.passagem = rec
        for t, data, h, w, tc in list(self.pre):
            if ts - t <= PRE_S:
                dep_b, conf_b = partes(data, h, w, tc)
                self.gravador.enfileira(rec, t, (h, w), dep_b, conf_b)
        self.pre.clear()
        return nome is not None

    def fecha(self):
        rec = self.passagem
        self.passagem = None
        if rec is not None:
            self.gravador.fechar(rec)

    # ---------- decisão de gravar cada quadro (passagem automática) ----------

    def guarda_recente(self, ts, data, h, w, tem_conf):
        self.recente.append((ts, data, h, w, tem_conf))

    def descarta(self, rec, ts):
        """True se o quadro deve ser descartado pelo modo PARADO (taxa reduzida)."""
        return self.modo == PARADO and ts - rec["ult_ts"] < 1.0 / PARADO_FPS

    def recupera_se_preciso(self, rec, ts):
        """Ao voltar o movimento, envia os quadros descartados recentes ainda não gravados."""
        if not self._flush_pendente:
            return
        for t, data, h, w, tc in list(self.recente):
            if rec["ult_ts"] < t < ts:
                dep_b, conf_b = partes(data, h, w, tc)
                self.gravador.enfileira(rec, t, (h, w), dep_b, conf_b)
        self.recente.clear()
        self._flush_pendente = False
