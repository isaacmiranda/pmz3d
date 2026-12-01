"""Formato da mensagem de um quadro, do processo da câmera ao servidor.

Mensagem = cabeçalho + profundidade uint16 (mm) + confiança float32 (opcional).
O mesmo formato é o dos arquivos gravados, quadro após quadro.
"""

import struct

import numpy as np

# instante (double), altura, largura, tem confiança (uint8)
HDR = struct.Struct("<dIIB")


def codifica_quadro(depth, conf, ts):
    """Monta a mensagem de um quadro, escrevendo direto no buffer final.

    Altera `depth` no lugar: NaN e inf viram 0, e o valor fica em 0..65535.
    """
    h, w = depth.shape
    n = h * w
    dep = np.nan_to_num(depth, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
    np.clip(dep, 0, 65535, out=dep)
    tem_conf = conf is not None
    buf = bytearray(HDR.size + 2 * n + (4 * n if tem_conf else 0))
    HDR.pack_into(buf, 0, ts, h, w, 1 if tem_conf else 0)
    np.frombuffer(buf, dtype="<u2", count=n, offset=HDR.size)[:] = dep.reshape(-1)
    if tem_conf:
        np.frombuffer(buf, dtype="<f4", count=n, offset=HDR.size + 2 * n)[:] = np.asarray(
            conf, dtype="<f4"
        ).reshape(-1)
    return buf


def decodifica_cabecalho(data):
    """(instante, altura, largura, tem_confiança) de uma mensagem."""
    ts, h, w, tem_conf = HDR.unpack_from(data, 0)
    return ts, h, w, bool(tem_conf)


def partes(data, h, w, tem_conf):
    """Bytes da profundidade e da confiança de uma mensagem, sem copiar."""
    n = h * w
    mv = memoryview(data)
    dep_b = mv[HDR.size : HDR.size + 2 * n]
    conf_b = mv[HDR.size + 2 * n : HDR.size + 6 * n] if tem_conf else None
    return dep_b, conf_b
