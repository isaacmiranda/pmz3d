#!/usr/bin/env python3
"""Calibração pela linha de comando, com um objeto plano de tamanho conhecido.

Uso (no PC, com o servidor no Pi rodando):
    python3 tools/calibra_objeto.py --largura 42 --altura 28 --distancia 280

  --largura, --altura   lados do objeto em mm (horizontal e vertical da imagem)
  --distancia           distância da lente à face do objeto, em mm (régua)
  --area x0 y0 x1 y1    opcional: retângulo em frações da imagem, em volta do objeto

A análise está em pmz3d/calibracao.py; este script só coleta o quadro do servidor
e mostra o resultado. Ao final, restaura a orientação e o filtro que estavam ativos.
"""

import argparse
import json
import os
import sys
import time
import urllib.request

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pmz3d import calibracao  # noqa: E402
from pmz3d.config import CAL_TOLERANCIA_MM  # noqa: E402


def coleta_quadro(servidor, n=30, pausa=0.1):
    """Média de n quadros (filtrados pelo servidor), em mm."""
    soma = None
    for _ in range(n):
        r = urllib.request.urlopen(servidor + "/api/nuvem?passo=1", timeout=5)
        info = json.loads(r.headers.get("X-Nuvem"))
        d = np.frombuffer(r.read(), dtype="<u2").reshape(info["altura"], info["largura"])
        d = d.astype(np.float64)
        soma = d if soma is None else soma + d
        time.sleep(pausa)
    return soma / n


def _config(servidor, query):
    req = urllib.request.Request(servidor + "/api/config?" + query, method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=5).read())


def principal(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--servidor", default="http://192.168.0.16:8000")
    ap.add_argument("--largura", type=float, required=True)
    ap.add_argument("--altura", type=float, required=True)
    ap.add_argument("--distancia", type=float, required=True)
    ap.add_argument("--quadros", type=int, default=30)
    ap.add_argument("--area", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    a = ap.parse_args(argv)

    status = json.loads(urllib.request.urlopen(a.servidor + "/api/status", timeout=5).read())
    antiga = status["config"]
    _config(a.servidor, "rot=0&fh=0&fv=0&filtro=5")  # bruto: o objeto é medido no sensor
    try:
        D = coleta_quadro(a.servidor, n=a.quadros)
    finally:
        _config(a.servidor, f"rot={antiga['rot']}&fh={int(antiga['fh'])}"
                            f"&fv={int(antiga['fv'])}&filtro={antiga['filtro']}")

    h, w = D.shape
    area = None
    if a.area:
        x0, y0, x1, y1 = a.area
        area = (int(x0 * w), int(y0 * h), int(np.ceil(x1 * w)), int(np.ceil(y1 * h)))
    try:
        r = calibracao.analisa(D, a.largura, a.altura, a.distancia,
                               tolerancia_mm=CAL_TOLERANCIA_MM, area=area)
    except ValueError as e:
        print(f"Erro: {e}")
        return 1
    for k, v in r.items():
        print(f"{k}: {v}")
    print()
    if abs(r["unidade_relativa"] - 1.0) < 0.05:
        print("unidade em mm confirmada")
    else:
        print("a unidade NÃO bate com mm: verifique a leitura antes de calibrar")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
