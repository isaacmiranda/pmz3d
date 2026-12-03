#!/usr/bin/env python3
"""Calibração do par estéreo GXIVISION com o tabuleiro (cantos internos de config.TABULEIRO_CANTOS).

Uso (no PC, com fotos do tabuleiro em duas pastas, uma por lente, mesmos nomes de arquivo):
  python3 tools/calibra_estereo.py ESQ_DIR DIR_DIR [--saida calibracao_estereo.json] [--tamanho 1280x720]

Saída: JSON com as matrizes de cada lente, R, T e a linha de base (|T|, em mm se o tabuleiro
tiver quadrados em mm: informar --quadrado-mm). Confira |T| com a linha de base ajustada no
módulo (GXIVISION_BASELINE_MM): se não bater, a calibração não vale para essa configuração.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from pmz3d.config import TABULEIRO_CANTOS  # noqa: E402


def encontra_cantos(imagem_cinza, cantos=TABULEIRO_CANTOS):
    """Cantos subpixel do tabuleiro, ou None se não encontrar."""
    ok, pts = cv2.findChessboardCorners(imagem_cinza, cantos, None)
    if not ok:
        return None
    criterio = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
    return cv2.cornerSubPix(imagem_cinza, pts, (11, 11), (-1, -1), criterio)


def calibra(pares, tamanho, quadrado_mm=1.0, cantos=TABULEIRO_CANTOS):
    """pares: lista de (imagem_esquerda, imagem_direita) em cinza, do mesmo instante.

    Devolve dict com matrizes, distorções, R, T e a linha de base (|T|).
    """
    cols, lins = cantos
    objeto = np.zeros((cols * lins, 3), np.float32)
    objeto[:, :2] = np.mgrid[0:cols, 0:lins].T.reshape(-1, 2) * quadrado_mm
    obj_pts, pts_e, pts_d = [], [], []
    for esq, dir_ in pares:
        ce, cd = encontra_cantos(esq, cantos), encontra_cantos(dir_, cantos)
        if ce is None or cd is None:
            continue
        obj_pts.append(objeto)
        pts_e.append(ce)
        pts_d.append(cd)
    if len(obj_pts) < 3:
        raise ValueError(f"pares com tabuleiro completo: {len(obj_pts)} (mínimo 3)")
    _, M1, D1, _, _ = cv2.calibrateCamera(obj_pts, pts_e, tamanho, None, None)
    _, M2, D2, _, _ = cv2.calibrateCamera(obj_pts, pts_d, tamanho, None, None)
    rms, M1, D1, M2, D2, R, T, _, _ = cv2.stereoCalibrate(
        obj_pts, pts_e, pts_d, M1, D1, M2, D2, tamanho, flags=cv2.CALIB_FIX_INTRINSIC
    )
    return {
        "rms_px": float(rms),
        "pares_usados": len(obj_pts),
        "M1": M1.tolist(),
        "D1": D1.ravel().tolist(),
        "M2": M2.tolist(),
        "D2": D2.ravel().tolist(),
        "R": R.tolist(),
        "T": T.ravel().tolist(),
        "linha_base": float(np.linalg.norm(T)),
        "quadrado_mm": quadrado_mm,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("esq_dir")
    ap.add_argument("dir_dir")
    ap.add_argument("--saida", default="calibracao_estereo.json")
    ap.add_argument("--tamanho", default="1280x720")
    ap.add_argument("--quadrado-mm", type=float, default=1.0)
    a = ap.parse_args(argv)
    w, h = (int(v) for v in a.tamanho.split("x"))
    nomes = sorted(os.listdir(a.esq_dir))
    pares = []
    for n in nomes:
        e = cv2.imread(os.path.join(a.esq_dir, n), cv2.IMREAD_GRAYSCALE)
        d = cv2.imread(os.path.join(a.dir_dir, n), cv2.IMREAD_GRAYSCALE)
        if e is not None and d is not None:
            pares.append((e, d))
    res = calibra(pares, (w, h), a.quadrado_mm)
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(
        f"rms {res['rms_px']:.3f} px, {res['pares_usados']} pares, linha de base {res['linha_base']:.2f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
