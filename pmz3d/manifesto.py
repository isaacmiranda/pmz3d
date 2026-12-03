"""Manifesto (metadata.json) de cada passagem, e listagem das sessões gravadas.

O formato segue a seção 8.5 do documento de ideia. Campos ainda não medidos
(RFID, peso, validade calibrada) ficam nulos, com uma observação quando útil.
"""

import json
import os
from datetime import datetime

from .config import (
    ARQ_CONF,
    ARQ_META,
    ARQ_PROF,
    ESTEREO_ARQ,
    FOV_H_DEG,
    FOV_V_DEG,
    GATILHO_DEBOUNCE,
    GATILHO_PASSO,
    GXIVISION_BASELINE_MM,
    HISTERESE_AVALIACOES,
    IOU_MOVIMENTO,
    MASCARA_QUADROS,
    PARADO_APOS_S,
    PARADO_FPS,
    PRE_S,
    SAIDA_S,
    VERSAO_SOFTWARE,
)


def iso(t):
    """Instante Unix em ISO 8601 com milissegundos e fuso local."""
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="milliseconds")


def e_passagem(pasta):
    """Pasta com dados de passagem (manifesto, profundidade ou formato antigo)."""
    return any(os.path.exists(os.path.join(pasta, n)) for n in (ARQ_META, "sessao.json", ARQ_PROF))


def ler_meta(pasta):
    """Manifesto da passagem; aceita também o sessao.json das primeiras gravações."""
    for nome in (ARQ_META, "sessao.json"):
        caminho = os.path.join(pasta, nome)
        if os.path.exists(caminho):
            try:
                with open(caminho, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                return None
    return None


def validade(rec, n_salvos):
    """Bloco 'validade': o animal esteve inteiro na imagem em alguma avaliação?"""
    aval = rec.get("avaliacoes", 0)
    if not rec.get("auto") or aval == 0:
        return {
            "animal_inteiro_no_quadro": None,
            "passagem_valida": None,
            "obs": "sem avaliação de presença nesta passagem",
        }
    inteiro = rec.get("inteiro_n", 0) > 0
    return {
        "animal_inteiro_no_quadro": inteiro,
        "avaliacoes_presenca": aval,
        "avaliacoes_tocando_borda": rec.get("toca_n", 0),
        "passagem_valida": bool(inteiro and n_salvos > 0),
        "obs": "avaliado sobre a máscara do animal a ~10 Hz, não sobre cada quadro salvo",
    }


def montar(rec, perdidos, erro, fim, alcance_mm):
    """Manifesto completo de uma passagem fechada."""
    frames = rec["frames"]
    dur = fim - rec["started"]
    tem_conf = os.path.exists(os.path.join(rec["dir"], ARQ_CONF))
    arquivos = [
        {"nome": n, "bytes": os.path.getsize(os.path.join(rec["dir"], n))}
        for n in sorted(os.listdir(rec["dir"]))
        if n != ARQ_META
    ]
    ciclo = rec.get("ciclo")
    epc = ciclo["epcs"][0]["id_animal"] if ciclo and ciclo["epcs"] else None
    id_animal = ciclo["id_animal"] if ciclo else "UNKNOWN"
    return {
        "versao_formato": 1,
        "versao_software": VERSAO_SOFTWARE,
        "evento": {
            "epc": epc,  # primeira leitura RFID da passagem; None sem brinco
            "id_animal": id_animal,
            "origem_gatilho": rec["origem"],  # MANUAL, FOTO ou GATILHO_PRESENCA
            "inicio": rec["inicio_iso"],
            "fim": iso(fim),
        },
        "captura": {
            "quadros_salvos": len(frames),
            "quadros_max": rec["max"],
            "quadros_perdidos": perdidos,
            "quadros_descartados_por_taxa": rec["descartados_taxa"],
            # quadros por duração da passagem (inclui o modo PARADO): não é a taxa da câmera
            "fps_gravado": round(len(frames) / dur, 2) if frames and dur > 0 else None,
            "erro": erro,
        },
        "movimento": {
            "provisorio": True,  # limiares ainda não calibrados com animais
            "parametros": {
                "iou_movimento": IOU_MOVIMENTO,
                "parado_apos_s": PARADO_APOS_S,
                "parado_fps": PARADO_FPS,
                "histerese_avaliacoes": HISTERESE_AVALIACOES,
                "mascara_quadros": MASCARA_QUADROS,
            },
            "modos": rec["modos"],
        },
        "sensor": {
            "tipo": "ToF Arducam",
            "alcance_mm": alcance_mm,
            "forma": rec["forma"],
            # arquivos sequenciais: o quadro k começa no byte k * h * w * itemsize
            "profundidade": {
                "arquivo": ARQ_PROF,
                "dtype": "uint16",
                "unidade": "mm (a confirmar com objeto de distância conhecida)",
            },
            "confianca": (
                {"arquivo": ARQ_CONF, "dtype": "float32", "unidade": "não documentada"}
                if tem_conf
                else None
            ),
        },
        "calibracao": {
            "fov_h_deg": FOV_H_DEG,
            "fov_v_deg": FOV_V_DEG,
            "intrinsecas": "aproximadas, não calibradas",
            "altura_portico_m": None,
        },
        "dados": "brutos: orientação e média temporal não são aplicadas",
        "vista_na_captura": rec["vista"],
        "piso_vazio_definido": rec["piso_vazio"],
        "gatilho": {
            "pre_s": PRE_S,
            "saida_s": SAIDA_S,
            "debounce_quadros": GATILHO_DEBOUNCE,
            "passo": GATILHO_PASSO,
        },
        "ciclo": ciclo,  # None para passagens fora do controlador do lote
        "estereo": {
            "baseline_mm": GXIVISION_BASELINE_MM,
            # quadros estéreo gravados nesta passagem (0 ou None: a câmera estéreo não estava ligada)
            "quadros": rec.get("estereo_quadros"),
            "formato": "EST1 (JPEG lado a lado, sem recodificação)"
            if rec.get("estereo_quadros")
            else None,
            "arquivo": ESTEREO_ARQ if rec.get("estereo_quadros") else None,
        },
        "validade": validade(rec, len(frames)),
        "associacao_peso": {"peso_kg": None, "metodo": None},
        "arquivos": arquivos,
        "frames": frames,
    }


def tamanhos(meta, pasta):
    """Tamanho bruto da passagem (como o sensor entregou) e o que está em disco agora.

    O bruto é calculado pelo manifesto: quadros x altura x largura x tipo de dado.
    Depois da compactação, o disco guarda o .gz; a redução é o ganho real.
    """
    sensor = meta.get("sensor") or {}
    forma = sensor.get("forma") or (meta.get("profundidade") or {}).get("forma")
    quadros = (meta.get("captura") or {}).get("quadros_salvos", meta.get("quadros")) or 0
    if not forma or not quadros:
        return {
            "bytes_brutos": None,
            "bytes_em_disco": None,
            "compactada": False,
            "reducao_pct": None,
        }
    h, w = forma
    bruto = quadros * h * w * 2  # profundidade uint16
    if (
        sensor.get("confianca") is not None
        or os.path.exists(os.path.join(pasta, ARQ_CONF + ".gz"))
        or os.path.exists(os.path.join(pasta, ARQ_CONF))
    ):
        bruto += quadros * h * w * 4  # confiança float32
    em_disco = 0
    for n in os.listdir(pasta):
        if n != ARQ_META:
            em_disco += os.path.getsize(os.path.join(pasta, n))
    compactada = os.path.exists(os.path.join(pasta, ARQ_PROF + ".gz"))
    reducao = round(100 * (1 - em_disco / bruto), 1) if bruto else None
    return {
        "bytes_brutos": bruto,
        "bytes_em_disco": em_disco,
        "compactada": compactada,
        "reducao_pct": reducao,
    }


def listar_sessoes(out_dir, atual=None):
    """Passagens gravadas, mais recentes primeiro.

    Passagens ficam em AAAA-MM-DD/<passagem>; as primeiras gravações, na raiz.
    """
    saida = []

    def adiciona(nome, pasta):
        arquivos = 0
        total = 0
        for e in os.scandir(pasta):
            if e.is_file():
                arquivos += 1
                total += e.stat().st_size
        meta = ler_meta(pasta) or {}
        quadros = (meta.get("captura") or {}).get("quadros_salvos", meta.get("quadros"))
        tam = tamanhos(meta, pasta)
        saida.append(
            {
                "nome": nome,
                "arquivos": arquivos,
                "bytes": total,
                "quadros": quadros,
                "gravando": nome == atual,
                **tam,
            }
        )

    for nome in sorted(os.listdir(out_dir), reverse=True):
        pasta = os.path.join(out_dir, nome)
        if not os.path.isdir(pasta):
            continue
        if e_passagem(pasta):
            adiciona(nome, pasta)
            continue
        for sub in sorted(os.listdir(pasta), reverse=True):
            sp = os.path.join(pasta, sub)
            if os.path.isdir(sp) and e_passagem(sp):
                adiciona(f"{nome}/{sub}", sp)
    return saida
