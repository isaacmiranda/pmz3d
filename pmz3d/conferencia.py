"""Conferência da pesagem na página: passagens com associação por horário ainda não conferidas.

Associação por brinco não precisa de conferência. Por horário, o operador confirma o nome dele;
a confirmação fica em `conferencias_pesagem.json`, na pasta das capturas (o CSV nunca é alterado).
"""

import os

from . import config as _cfg
from . import esquema, pesagem


def _passagens(out_dir):
    """Resumo de cada passagem, no formato que a associação usa."""
    from . import manifesto

    saida = []
    for registro in esquema.lista(out_dir):
        meta = manifesto.ler_meta(os.path.join(out_dir, registro["id"]))
        saida.append(pesagem.passagem_de_manifesto(registro["id"], meta))
    return saida


def pendentes(out_dir, arquivo_pesagens=None):
    """Associações por horário sem conferência. Lista vazia se não há arquivo de pesagens."""
    arquivo_pesagens = arquivo_pesagens or _cfg.PESAGEM_ARQUIVO
    if not os.path.exists(arquivo_pesagens):
        return {"arquivo": False, "pendentes": []}
    pesagens_lidas = pesagem.le_csv(arquivo_pesagens)
    conf = pesagem.conferencias_ler(os.path.join(out_dir, "conferencias_pesagem.json"))
    linhas = pesagem.indice(pesagens_lidas, _passagens(out_dir), conf)
    pend = [
        {
            "passagem": linha["passagem"],
            "id_animal": linha["id_animal"],
            "peso_kg": linha["peso_kg"],
            "responsavel": linha["responsavel"],
        }
        for linha in linhas
        if linha["metodo"] == "horario" and not linha.get("conferido_por") and linha["passagem"]
    ]
    return {"arquivo": True, "pendentes": pend}


def confirma(out_dir, passagem_id, por, arquivo_pesagens=None):
    """Registra quem conferiu. Recusa passagem desconhecida ou nome vazio."""
    por = (por or "").strip()
    if not por:
        raise ValueError("informe o nome de quem conferiu")
    existentes = {p["id"] for p in _passagens(out_dir)}
    if passagem_id not in existentes:
        raise ValueError(f"passagem não encontrada: {passagem_id}")
    import datetime as dt

    caminho = os.path.join(out_dir, "conferencias_pesagem.json")
    dados = pesagem.conferencias_ler(caminho)
    dados[passagem_id] = {
        "conferido_por": por,
        "quando": dt.datetime.now().isoformat(timespec="seconds"),
    }
    pesagem.conferencias_gravar(caminho, dados)
    return dados[passagem_id]
