"""Compactação das passagens fechadas (gzip nível 1), com verificação de integridade.

Roda só quando o sistema está ocioso: nunca compete com a gravação em curso.
"""

import gzip
import json
import os
import time
import zlib

from .config import ARQ_META, ARQ_PROF, COMPACT_BLOCO


def compactar_arquivo(caminho, ocioso=lambda: True):
    """Comprime `caminho` em `caminho.gz`, confere o CRC32 e só então remove o original.

    `ocioso()` é consultada entre os blocos: enquanto for falsa, a compactação espera.
    Devolve True se concluiu; em caso de falha, o original é mantido.
    """
    tmp = caminho + ".gz.tmp"
    try:
        crc_orig = _comprime(caminho, tmp, ocioso)
        crc_dec = _confere(tmp, ocioso)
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


def _espera_ocioso(ocioso):
    while not ocioso():
        time.sleep(0.5)


def _comprime(origem, destino, ocioso):
    crc = 0
    with open(origem, "rb") as src, gzip.open(destino, "wb", compresslevel=1) as dst:
        while True:
            _espera_ocioso(ocioso)
            bloco = src.read(COMPACT_BLOCO)
            if not bloco:
                return crc
            crc = zlib.crc32(bloco, crc)
            dst.write(bloco)


def _confere(gz, ocioso):
    """CRC32 dos dados descomprimidos, para comparar com o do original."""
    crc = 0
    with gzip.open(gz, "rb") as f:
        while True:
            _espera_ocioso(ocioso)
            bloco = f.read(COMPACT_BLOCO)
            if not bloco:
                return crc
            crc = zlib.crc32(bloco, crc)


def registra_no_manifesto(pasta):
    """Atualiza o manifesto com a lista atual de arquivos e a compactação, se houver."""
    caminho = os.path.join(pasta, ARQ_META)
    if not os.path.exists(caminho):
        return
    with open(caminho, encoding="utf-8") as f:
        meta = json.load(f)
    meta["arquivos"] = [{"nome": n, "bytes": os.path.getsize(os.path.join(pasta, n))}
                        for n in sorted(os.listdir(pasta)) if n != ARQ_META]
    if os.path.exists(os.path.join(pasta, ARQ_PROF + ".gz")):
        meta["sensor"]["compactacao"] = {"formato": "gzip", "nivel": 1,
                                         "verificado_crc32": True}
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
