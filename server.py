#!/usr/bin/env python3
"""Ponto de entrada do visualizador e gravador de passagens (PMZ3D).

Uso:
    python3 server.py [--range 4000] [--out ~/tof_capturas] [--port 8000]

A lógica está no pacote `pmz3d/` (veja pmz3d/__init__.py para o mapa dos módulos).
Este arquivo só monta os componentes e sobe o servidor HTTP.
"""

import argparse
import multiprocessing as mp
import os
import signal
from http.server import ThreadingHTTPServer

from pmz3d.camera import TofCamera
from pmz3d.rotas import Handler

RAIZ = os.path.dirname(os.path.abspath(__file__))


def monta_argumentos(argv=None):
    ap = argparse.ArgumentParser(description="Visualizador e gravador da Arducam ToF")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument(
        "--range",
        type=int,
        choices=[2000, 4000],
        default=4000,
        help="alcance da câmera em mm (2000 ou 4000)",
    )
    ap.add_argument(
        "--out",
        default=os.path.expanduser("~/tof_capturas"),
        help="pasta onde as passagens são gravadas",
    )
    ap.add_argument(
        "--png",
        action="store_true",
        help="também grava um PNG colorido por quadro (mais lento no Pi)",
    )
    return ap.parse_args(argv)


def principal(argv=None):
    args = monta_argumentos(argv)
    cam = TofCamera(args.range, args.out, save_png=args.png)
    Handler.cam = cam
    with open(os.path.join(RAIZ, "index.html"), "rb") as f:
        Handler.pagina = f.read()

    servidor = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Pronto. Abra no navegador: http://<ip-do-raspberry>:{args.port}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass  # Ctrl+C ou SIGTERM: fecha tudo abaixo
    finally:
        servidor.server_close()
        cam.close()


def _encerra(_sinal, _quadro):
    raise KeyboardInterrupt  # SIGTERM segue o mesmo caminho do Ctrl+C


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _encerra)
    mp.freeze_support()
    principal()
