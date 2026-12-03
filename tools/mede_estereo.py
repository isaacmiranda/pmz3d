#!/usr/bin/env python3
"""Mede a captura estéreo da GXIVISION no Raspberry, com a câmera no lugar de coleta.

Usa a mesma abertura do servidor (`abre_captura_v4l2`), então o que aparece aqui é o que a
gravação vai ter. Não grava nada no disco: só conta quadros e mede o brilho.

Uso (no Raspberry, com o servidor parado ou com a câmera livre):
  cd ~/pmz3d && /usr/bin/python3 tools/mede_estereo.py --segundos 20

Saída: fps efetivo, tamanho médio do quadro, brilho médio (0 a 255) e quadros rejeitados.
Use em campo, ao sol e à sombra, para decidir se a taxa de quadros se sustenta.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from pmz3d import config as cfg  # noqa: E402
from pmz3d.estereo_gravacao import FonteJpegBruto, abre_captura_v4l2  # noqa: E402


def mede(segundos, amostra_brilho_a_cada=10):
    captura = abre_captura_v4l2(cfg.ESTEREO_DISPOSITIVO)
    fonte = FonteJpegBruto(captura, time.time)
    quadros = 0
    tamanhos = []
    brilhos = []
    t0 = time.time()
    try:
        while time.time() - t0 < segundos:
            item = fonte()
            if item is None:
                continue
            quadros += 1
            _, jpg = item
            tamanhos.append(len(jpg))
            if quadros % amostra_brilho_a_cada == 0:
                img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_GRAYSCALE)
                if img is not None:
                    brilhos.append(float(img.mean()))
    finally:
        captura.release()
    dt = time.time() - t0
    return {
        "fps": quadros / dt if dt else 0.0,
        "quadros": quadros,
        "rejeitados": fonte.rejeitados,
        "kb_medio": (sum(tamanhos) / len(tamanhos) / 1024) if tamanhos else None,
        "brilho": float(np.mean(brilhos)) if brilhos else None,
        "segundos": dt,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--segundos", type=float, default=20.0)
    a = ap.parse_args(argv)
    r = mede(a.segundos)
    print(f"dispositivo: {cfg.ESTEREO_DISPOSITIVO}")
    print(f"quadros: {r['quadros']} em {r['segundos']:.1f} s -> {r['fps']:.1f} fps")
    print(f"rejeitados: {r['rejeitados']}")
    if r["kb_medio"] is not None:
        print(f"tamanho medio: {r['kb_medio']:.0f} kB por quadro")
    if r["brilho"] is not None:
        print(f"brilho medio: {r['brilho']:.0f} (0 a 255)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
