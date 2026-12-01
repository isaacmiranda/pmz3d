"""Importação da pesagem manual e associação às passagens (documento de ideia, 8.4).

Formato de entrada, o mesmo que tools/passagens.py já usa:
    id_animal,data,hora,peso_kg,responsavel
com data AAAA-MM-DD e hora HH:MM[:SS] (horário local). Também aceita a coluna `eid`
no lugar de `id_animal` e `data_hora` (ISO 8601) no lugar de data+hora.
O arquivo de pesagens é dado de entrada: nada aqui o altera.

Associação:
- pelo id_animal (EID) quando alguma passagem lida o mesmo brinco: método "eid";
- senão, pelo horário mais próximo dentro de PESAGEM_JANELA_S: método "horario",
  para conferência do operador;
- sem passagem próxima: "sem_passagem".
"""

import csv
from dataclasses import dataclass
from datetime import datetime

from .config import PESAGEM_JANELA_S


@dataclass
class Pesagem:
    id_animal: str
    ts: float
    peso_kg: float
    responsavel: str


def _ts(linha):
    if linha.get("data_hora"):
        return datetime.fromisoformat(linha["data_hora"].strip()).timestamp()
    return datetime.fromisoformat(f"{linha['data'].strip()}T{linha['hora'].strip()}").timestamp()


def le_csv(caminho_ou_arquivo):
    """Lê o CSV de pesagens. Aceita caminho ou um objeto de arquivo aberto (para teste)."""
    if isinstance(caminho_ou_arquivo, str):
        with open(caminho_ou_arquivo, newline="", encoding="utf-8") as f:
            linhas = list(csv.DictReader(f))
    else:
        linhas = list(csv.DictReader(caminho_ou_arquivo))
    pesagens = []
    for i, r in enumerate(linhas, start=2):
        try:
            eid = (r.get("id_animal") or r.get("eid") or "").strip()
            peso = float(r["peso_kg"].replace(",", "."))
            pesagens.append(
                Pesagem(
                    id_animal=eid,
                    ts=_ts(r),
                    peso_kg=peso,
                    responsavel=(r.get("responsavel") or "").strip(),
                )
            )
        except (KeyError, ValueError, AttributeError) as e:
            raise ValueError(f"linha {i} inválida: {e}") from e
    return pesagens


def associa(pesagens, passagens):
    """Uma entrada por pesagem, com o método de associação.

    passagens: objetos ou dicts com `id`, `inicio` (epoch s) e `epcs` (lista de
    (ts, id_animal) ou só de id_animal, como em ciclo.Passagem).
    """
    passagens = list(passagens)
    resultado = []
    for p in pesagens:
        por_eid = [x for x in passagens if p.id_animal and p.id_animal in _eids(x)]
        if por_eid:
            escolhida, metodo = por_eid[0], "eid"
        else:
            proximas = sorted(
                (x for x in passagens if abs(_get(x, "inicio") - p.ts) <= PESAGEM_JANELA_S),
                key=lambda x: abs(_get(x, "inicio") - p.ts),
            )
            escolhida, metodo = (proximas[0], "horario") if proximas else (None, "sem_passagem")
        resultado.append(
            {
                "id_animal": p.id_animal,
                "peso_kg": p.peso_kg,
                "responsavel": p.responsavel,
                "passagem": _get(escolhida, "id") if escolhida is not None else None,
                "metodo": metodo,
                "conferido_por": None,  # preenchido pelo operador, nunca pelo sistema
            }
        )
    return resultado


def _eids(x):
    epcs = _get(x, "epcs") or []
    return [e[1] if isinstance(e, tuple) else e for e in epcs]


def _get(obj, chave):
    if isinstance(obj, dict):
        return obj.get(chave)
    return getattr(obj, chave, None)


# ---------- passagens gravadas, índice, relatório e conferência ----------


def passagem_de_manifesto(nome, meta):
    """Resumo de uma passagem para a associação, a partir do metadata.json."""
    from datetime import datetime as _dt

    ev = meta.get("evento", {})
    ciclo = meta.get("ciclo") or {}
    eids = [e.get("id_animal") for e in ciclo.get("epcs", []) if e.get("id_animal")]
    if not eids and ev.get("epc"):
        eids = [ev["epc"]]
    inicio = _dt.fromisoformat(ev["inicio"]).timestamp() if ev.get("inicio") else None
    return {
        "id": nome,
        "inicio": inicio,
        "epcs": eids,
        "id_animal": ev.get("id_animal", "UNKNOWN"),
        "valida": (meta.get("validade") or {}).get("passagem_valida"),
    }


def conferencias_ler(caminho):
    """Conferências já feitas pelo operador: {passagem: {"conferido_por": ..., "quando": ...}}."""
    import json

    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def conferencias_gravar(caminho, dados):
    import json

    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def indice(pesagens, passagens, conferencias=None):
    """Associação completa, com o nome do operador quando a passagem já foi conferida."""
    conferencias = conferencias or {}
    linhas = associa(pesagens, passagens)
    for linha in linhas:
        c = conferencias.get(linha["passagem"]) if linha["passagem"] else None
        if c:
            linha["conferido_por"] = c.get("conferido_por")
            linha["quando"] = c.get("quando")
    return linhas


def relatorio(linhas, passagens):
    """Pendências: pesagens sem passagem, passagens sem pesagem e associações por horário."""
    com_peso = {linha["passagem"] for linha in linhas if linha["passagem"]}
    return {
        "pesagens_sem_passagem": [linha for linha in linhas if linha["metodo"] == "sem_passagem"],
        "passagens_sem_pesagem": [
            p["id"] for p in passagens if p["id"] not in com_peso and p.get("valida") is not False
        ],
        "para_conferir": [
            linha
            for linha in linhas
            if linha["metodo"] == "horario" and not linha.get("conferido_por")
        ],
    }
