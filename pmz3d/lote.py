"""Controlador do lote: liga o ciclo (ciclo.py) aos registros de gravação (gravador.py).

O ciclo decide quando uma passagem começa, termina e de quem é; este controlador abre e
fecha o registro correspondente no gravador e grava os campos do ciclo no manifesto.
Os quadros continuam sendo enfileirados pela câmera no registro que estiver em curso.

Ligação entre passagens: a seguinte só é conhecida depois que ela abre. Por isso, quando
isso acontece, o manifesto da anterior é corrigido no arquivo (se já tiver sido escrito).

Conflito: se já houver gravação manual ou automática em andamento, a passagem do ciclo
não é aberta; fica em `nao_gravadas` com o motivo, para o operador ver.
"""

import json
import os

from .ciclo import Ciclo, campos_para_manifesto
from .config import ARQ_META

ORIGEM_POR_MOTIVO = {"alvo": "CICLO_RADAR_LIDAR", "leitura": "CICLO_RFID"}


class ControladorLote:
    def __init__(self, gravador, ciclo=None):
        self.gravador = gravador
        self.ciclo = ciclo or Ciclo()
        self._recs = {}  # id da passagem -> registro do gravador
        self._fechadas = {}  # id -> (registro, campos já gravados)
        self.nao_gravadas = []  # [(id, motivo)]

    def processa(self, ev):
        acoes = self.ciclo.processa(ev)
        self._executa(acoes)
        return acoes

    def tick(self, ts):
        acoes = self.ciclo.tick(ts)
        self._executa(acoes)
        return acoes

    def _executa(self, acoes):
        for acao in acoes:
            if acao[0] == "abre":
                _, _ts, pid, motivo = acao
                self._abre(pid, motivo)
            elif acao[0] == "fecha":
                self._fecha(acao[2])
        self._atualiza_ligacoes()

    def _abre(self, pid, motivo):
        try:
            self.gravador.abrir(ORIGEM_POR_MOTIVO[motivo])
        except RuntimeError as e:
            self.nao_gravadas.append((pid, str(e)))
            return
        rec, _ = self.gravador.atual()
        self._recs[pid] = rec

    def _passagem(self, pid):
        return next(p for p in self.ciclo.passagens if p.id == pid)

    def _fecha(self, pid):
        rec = self._recs.pop(pid, None)
        if rec is None:
            return
        campos = campos_para_manifesto(self._passagem(pid))
        rec["ciclo"] = campos
        self.gravador.fechar(rec)
        self._fechadas[pid] = (rec, campos)

    def _atualiza_ligacoes(self):
        """Quando a passagem seguinte abre, a anterior ganha o campo passagem_seguinte.

        O manifesto da anterior já foi escrito ao fechar; esta função o corrige no arquivo,
        se ele já existir (a thread de escrita pode ainda não ter terminado: tenta depois).
        """
        for pid, (rec, antigos) in list(self._fechadas.items()):
            novos = campos_para_manifesto(self._passagem(pid))
            if novos == antigos:
                continue
            caminho = os.path.join(rec.get("dir", ""), ARQ_META)
            if not os.path.exists(caminho):
                continue  # ainda não escrito: tenta de novo na próxima chamada
            with open(caminho, encoding="utf-8") as f:
                meta = json.load(f)
            meta["ciclo"] = novos
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
            rec["ciclo"] = novos
            self._fechadas[pid] = (rec, novos)

    def encerra(self):
        """Fecha as passagens abertas (encerramento do servidor)."""
        for pid in list(self._recs):
            self._fecha(pid)
        self._atualiza_ligacoes()
