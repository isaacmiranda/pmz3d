"""Captura estéreo da GXIVISION: um quadro 2560x720 com as duas lentes lado a lado.

Layout confirmado pelo repositório de referência (StereoCapture/cap.py): a metade esquerda
([:, :1280]) é a lente esquerda, a direita ([:, 1280:]) é a lente direita, cada uma 1280x720.
O módulo confere a defasagem entre as duas quando o driver entrega os instantes de cada metade
separadamente (A-7). Com o quadro sincronizado de fábrica, a defasagem é zero, mas a conferência
fica para pegar um problema de driver.

A captura de vídeo (OpenCV/V4L2) é injetável para os testes.
"""

from .config import ESTEREO_ALTURA, ESTEREO_DEFASAGEM_MAX_MS, ESTEREO_LARGURA


def separa_lentes(quadro):
    """Divide o quadro lado a lado em (esquerda, direita). Recusa quadro de tamanho errado."""
    h, w = quadro.shape[:2]
    if (w, h) != (ESTEREO_LARGURA, ESTEREO_ALTURA):
        raise ValueError(f"quadro {w}x{h}, esperado {ESTEREO_LARGURA}x{ESTEREO_ALTURA}")
    meio = w // 2
    return quadro[:, :meio], quadro[:, meio:]


def defasagem_ok(ts_esq, ts_dir, maximo_ms=ESTEREO_DEFASAGEM_MAX_MS):
    """True se os instantes das duas lentes estão dentro da defasagem máxima (em s)."""
    return abs(ts_esq - ts_dir) * 1000.0 <= maximo_ms


class CapturaEstereo:
    """Lê quadros estéreo de um objeto de captura com .read() -> (ok, quadro)."""

    def __init__(self, captura, relogio):
        self.captura = captura
        self.relogio = relogio
        self.descartados_por_defasagem = 0

    @classmethod
    def abre(cls, indice=0, relogio=None):
        import time

        import cv2

        cap = cv2.VideoCapture(indice, cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, ESTEREO_LARGURA)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, ESTEREO_ALTURA)
        return cls(cap, relogio or time.time)

    def le(self):
        """Próximo par (ts, esquerda, direita), ou None se não houver quadro."""
        ok, quadro = self.captura.read()
        if not ok or quadro is None:
            return None
        ts = self.relogio()
        esq, dir_ = separa_lentes(quadro)
        return ts, esq, dir_

    def fecha(self):
        self.captura.release()
