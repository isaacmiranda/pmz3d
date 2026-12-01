"""Ciclo do lote: modos PRONTO / ECONOMIA LEVE e associação RFID às passagens.

Função pura, sem I/O: recebe eventos (ts, tipo, epc) e devolve ações para o gravador.
Regras do documento de ideia, 8.1A:

- "alvo" (radar ou LiDAR vê o animal) abre passagem se nenhuma estiver aberta;
- "fronteira" (LiDAR volta a ver o piso, ou radar separa dois alvos) fecha a passagem aberta;
- "leitura" (RFID) com passagem aberta é anexada a ela; EPC novo nessa passagem marca fila;
- "leitura" sem passagem aberta abre passagem (gatilho alternativo);
- o mesmo EPC não abre nova passagem dentro de DEBOUNCE_EPC_S;
- sem atividade por SAIDA_CICLO_S, a passagem aberta é fechada ("saida"): é o critério
  principal quando não há RFID, e vale também como rede de segurança com RFID;
- sem atividade por T_INATIVO_S (e sem passagem aberta), entra em ECONOMIA LEVE;
  qualquer atividade acorda para PRONTO.

Sem RFID (exigência do projeto): o gatilho é só radar/LiDAR; a passagem é válida mesmo sem
nenhum EPC e recebe id_animal = UNKNOWN.

Limitação conhecida: a leitura RFID de um animal seguinte que chega antes da fronteira
fica na passagem aberta (marcada como fila); a divisão fina é conferida depois.
"""

from dataclasses import dataclass, field

from .config import DEBOUNCE_EPC_S, SAIDA_CICLO_S, T_INATIVO_S

PRONTO, ECONOMIA = "PRONTO", "ECONOMIA_LEVE"
ALVO, FRONTEIRA, LEITURA = "alvo", "fronteira", "leitura"


@dataclass(frozen=True)
class Evento:
    ts: float
    tipo: str  # ALVO, FRONTEIRA ou LEITURA
    epc: str | None = None


@dataclass
class Passagem:
    id: int
    inicio: float
    motivo: str  # "alvo" ou "leitura"
    fim: float | None = None
    epcs: list = field(default_factory=list)  # [(ts, epc)] em ordem de leitura
    fila: bool = False  # mais de um EPC dentro da mesma passagem
    anterior: int | None = None
    seguinte: int | None = None
    fim_motivo: str | None = None  # "fronteira" ou "saida"


class Ciclo:
    def __init__(self, t_inativo=T_INATIVO_S, debounce=DEBOUNCE_EPC_S, saida=SAIDA_CICLO_S):
        self.t_inativo = t_inativo
        self.debounce = debounce
        self.saida = saida
        self.modo = ECONOMIA
        self.passagens: list[Passagem] = []
        self._aberta: Passagem | None = None
        self._ult_atividade: float | None = None
        self._ult_leitura: dict[str, float] = {}

    @property
    def aberta(self):
        return self._aberta

    def processa(self, ev: Evento):
        """Devolve a lista de ações (tuplas) decorrentes do evento."""
        acoes = []
        if ev.tipo in (ALVO, FRONTEIRA):
            self._ult_atividade = ev.ts
            self._acorda(ev.ts, acoes)
            if ev.tipo == FRONTEIRA:
                self._fecha(ev.ts, acoes, motivo="fronteira")
            elif self._aberta is None:
                self._abre(ev.ts, "alvo", acoes)
        elif ev.tipo == LEITURA:
            self._ult_atividade = ev.ts
            self._acorda(ev.ts, acoes)
            self._leitura(ev, acoes)
        else:
            raise ValueError(f"tipo de evento desconhecido: {ev.tipo}")
        return acoes

    def tick(self, ts):
        """Chamado periodicamente: fecha passagem sem atividade e entra em ECONOMIA LEVE."""
        acoes = []
        if (
            self._aberta is not None
            and self._ult_atividade is not None
            and ts - self._ult_atividade >= self.saida
        ):
            self._fecha(ts, acoes, motivo="saida")
        if (
            self.modo == PRONTO
            and self._aberta is None
            and self._ult_atividade is not None
            and ts - self._ult_atividade >= self.t_inativo
        ):
            self.modo = ECONOMIA
            acoes.append(("modo", ts, ECONOMIA))
        return acoes

    # ---------- internos ----------

    def _acorda(self, ts, acoes):
        if self.modo == ECONOMIA:
            self.modo = PRONTO
            acoes.append(("modo", ts, PRONTO))

    def _leitura(self, ev, acoes):
        epc, ts = ev.epc, ev.ts
        if not epc:
            raise ValueError("leitura sem EPC")
        ult = self._ult_leitura.get(epc)
        self._ult_leitura[epc] = ts
        if ult is not None and ts - ult < self.debounce:
            return  # mesmo animal lido de novo logo em seguida: ignora para abertura
        if self._aberta is None:
            self._abre(ts, "leitura", acoes)
        p = self._aberta
        if any(e != epc for _, e in p.epcs):
            p.fila = True
        p.epcs.append((ts, epc))
        acoes.append(("le", ts, p.id, epc))

    def _abre(self, ts, motivo, acoes):
        anterior = self.passagens[-1] if self.passagens else None
        p = Passagem(id=len(self.passagens) + 1, inicio=ts, motivo=motivo)
        if anterior is not None and anterior.fim is not None and anterior.seguinte is None:
            p.anterior = anterior.id
            anterior.seguinte = p.id
        self.passagens.append(p)
        self._aberta = p
        acoes.append(("abre", ts, p.id, motivo))

    def _fecha(self, ts, acoes, motivo):
        p = self._aberta
        if p is None:
            return
        p.fim = ts
        p.fim_motivo = motivo
        self._aberta = None
        acoes.append(("fecha", ts, p.id))


ORIGEM_POR_MOTIVO = {ALVO: "RADAR_OU_LIDAR", LEITURA: "RFID"}


def identificacao(p: Passagem):
    """(id_animal, identificacao): RFID quando houve leitura; senão UNKNOWN/NENHUMA."""
    if p.epcs:
        return p.epcs[0][1], "RFID"
    return "UNKNOWN", "NENHUMA"


def campos_para_manifesto(p: Passagem) -> dict:
    """Campos de ciclo para o manifesto da passagem (ideia.md, 8.1A e C2)."""
    id_animal, ident = identificacao(p)
    return {
        "id_animal": id_animal,
        "identificacao": ident,
        "fim_motivo": p.fim_motivo,
        "origem_gatilho_ciclo": ORIGEM_POR_MOTIVO[p.motivo],
        "fila": p.fila,
        "passagem_anterior": p.anterior,
        "passagem_seguinte": p.seguinte,
        "epcs": [{"ts": ts, "id_animal": e} for ts, e in p.epcs],
    }
