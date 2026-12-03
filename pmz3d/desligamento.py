"""Encerramento seguro das gravações (documento de ideia, 8.7 e A-10).

Ordem: pedir parada, fechar a passagem em curso, esperar a escrita terminar (o gravador
faz fsync ao fechar cada arquivo), e só então encerrar a compactação. Assim nenhuma
sessão fica aberta quando a energia cai.
"""


def encerra_com_seguranca(gravador):
    """Devolve a lista de etapas executadas, em texto, para o registro."""
    etapas = []
    rec, _ = gravador.atual()
    if rec is not None:
        nome = rec.get("name", "?")
        gravador.pedir_parada()
        gravador.fechar(rec)
        etapas.append(f"passagem encerrada: {nome}")
    else:
        etapas.append("nenhuma passagem em curso")
    escrita = getattr(gravador, "_writer", None)
    if escrita is not None:
        gravador.esperar_escrita()
        etapas.append("escrita concluída")
    gravador.encerrar_compactacao()
    etapas.append("compactação encerrada")
    return etapas
