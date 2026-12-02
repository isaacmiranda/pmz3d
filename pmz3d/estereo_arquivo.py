"""Gravação dos quadros estéreo de uma passagem (formato B, ver docs/dimensionamento_ssd.md).

Um arquivo por passagem (`estereo.bin`) com os bytes JPEG que a câmera entrega, sem recodificar.
Cada registro:
    4 bytes  magia b"EST1"
    8 bytes  instante (float64, s, epoch)
    4 bytes  tamanho do JPEG (uint32, little-endian)
    N bytes  JPEG do quadro lado a lado (2560x720)

Robusto a queda de energia: o índice (`estereo_indice.json`) é gravado ao fechar, mas pode ser
refeito varrendo o `.bin`. Um registro incompleto no fim (energia caiu no meio) é ignorado.
"""

import json
import os
import struct

from .config import ESTEREO_ARQ, ESTEREO_INDICE

MAGIA = b"EST1"
CABECALHO = struct.Struct("<dI")  # instante e tamanho, depois da magia
TAM_CABECALHO = len(MAGIA) + CABECALHO.size


class EscritorEstereo:
    def __init__(self, pasta):
        self.pasta = pasta
        self.caminho = os.path.join(pasta, ESTEREO_ARQ)
        self._f = open(self.caminho, "wb")
        self._pos = 0
        self._indice = []

    @property
    def bytes_gravados(self):
        return self._pos

    def escreve(self, ts, jpg: bytes):
        """Anexa um quadro. Devolve a posição do registro no arquivo."""
        if self._f is None:
            raise RuntimeError("arquivo estéreo já fechado")
        pos = self._pos
        registro = MAGIA + CABECALHO.pack(float(ts), len(jpg)) + jpg
        self._f.write(registro)
        self._pos += len(registro)
        self._indice.append({"ts": float(ts), "pos": pos, "bytes": len(jpg)})
        return pos

    def fecha(self):
        """Fecha o arquivo e grava o índice. Devolve o número de quadros."""
        if self._f is None:
            return len(self._indice)
        self._f.flush()
        os.fsync(self._f.fileno())
        self._f.close()
        self._f = None
        with open(os.path.join(self.pasta, ESTEREO_INDICE), "w", encoding="utf-8") as f:
            json.dump({"quadros": self._indice}, f)
        return len(self._indice)


def varre(caminho):
    """Lista de registros (ts, pos, bytes) lendo o próprio arquivo. Ignora o trecho incompleto do fim."""
    saida = []
    with open(caminho, "rb") as f:
        dados = f.read()
    pos = 0
    while pos + TAM_CABECALHO <= len(dados):
        if dados[pos : pos + 4] != MAGIA:
            break  # registro corrompido: para aqui, o resto não é confiável
        ts, n = CABECALHO.unpack_from(dados, pos + 4)
        if pos + TAM_CABECALHO + n > len(dados):
            break  # registro cortado pela queda de energia
        saida.append({"ts": ts, "pos": pos, "bytes": n})
        pos += TAM_CABECALHO + n
    return saida


def indice(pasta):
    """Índice da passagem: o gravado ao fechar, ou o refeito pela varredura se não existir."""
    caminho_idx = os.path.join(pasta, ESTEREO_INDICE)
    if os.path.exists(caminho_idx):
        with open(caminho_idx, encoding="utf-8") as f:
            return json.load(f)["quadros"]
    return varre(os.path.join(pasta, ESTEREO_ARQ))


def le_quadro(pasta, pos, n):
    """Bytes JPEG de um quadro, a partir da posição do registro."""
    with open(os.path.join(pasta, ESTEREO_ARQ), "rb") as f:
        f.seek(pos + TAM_CABECALHO)
        return f.read(n)
