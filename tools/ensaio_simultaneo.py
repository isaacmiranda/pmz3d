#!/usr/bin/env python3
"""Sobe o servidor com a gravação estéreo ligada só nesta execução (para ensaio).

A ToF e a GXIVISION captam ao mesmo tempo. O padrão do projeto (ESTEREO_HABILITADO = False)
não muda: este script liga a flag em memória antes de subir o servidor.

Uso no Raspberry (com o servidor normal parado):
  cd ~/pmz3d && /usr/bin/python3 tools/ensaio_simultaneo.py --range 4000 --out ~/tof_capturas
  /usr/bin/python3 tools/ensaio_simultaneo.py --sem-estereo ...   # linha de base, só a ToF

Os argumentos restantes vão para o `server.py` (--range, --out, --port, --png).
"""

import os
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    sem_estereo = "--sem-estereo" in argv
    if sem_estereo:
        argv.remove("--sem-estereo")

    from pmz3d import config as cfg

    cfg.ESTEREO_HABILITADO = not sem_estereo
    print(f"ensaio: estéreo {'desligado (linha de base)' if sem_estereo else 'ligado'}", flush=True)

    import server

    server.principal(argv)


if __name__ == "__main__":
    main()
