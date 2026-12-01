"""Processo dono da câmera.

Roda separado do servidor porque o SDK segura o GIL do Python enquanto espera
cada quadro: com a captura no mesmo processo, a gravação perdia quadros.
Este processo só captura, codifica e envia cada quadro pelo pipe.
"""

import time

import numpy as np
import ArducamDepthCamera as ac

from .quadro import codifica_quadro


def executa(conn, max_range):
    """Ponto de entrada do processo filho (multiprocessing, método spawn).

    Protocolo: primeiro envia ("ok", alcance) ou ("erro", mensagem); depois,
    uma mensagem por quadro (ver quadro.codifica_quadro).
    """
    cam = ac.ArducamCamera()
    ret = cam.open(ac.Connection.CSI, 0)
    if ret != 0:
        conn.send(("erro", f"falha ao abrir a câmera (código {ret})"))
        return
    ret = cam.start(ac.FrameType.DEPTH)
    if ret != 0:
        cam.close()
        conn.send(("erro", f"falha ao iniciar o stream de profundidade (código {ret})"))
        return
    cam.setControl(ac.Control.RANGE, max_range)
    alcance = cam.getControl(ac.Control.RANGE) or max_range
    conn.send(("ok", alcance))
    try:
        while True:
            frame = cam.requestFrame(2000)
            if frame is None or not isinstance(frame, ac.DepthData):
                continue
            ts = time.time()
            # copia os buffers antes de devolver o quadro ao SDK
            depth = np.array(frame.depth_data, dtype=np.float32, copy=True)
            c = getattr(frame, "confidence_data", None)
            conf = None if c is None else np.array(c, dtype="<f4", copy=True)
            cam.releaseFrame(frame)
            conn.send_bytes(codifica_quadro(depth, conf, ts))
    except (EOFError, OSError, KeyboardInterrupt):
        pass  # processo principal fechou o pipe ou pediu para encerrar
    finally:
        try:
            cam.stop()
            cam.close()
        except Exception:
            pass
