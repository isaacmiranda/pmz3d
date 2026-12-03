#!/usr/bin/env python3
"""Extrai os quadros estéreo gravados (estereo.bin) como imagens, no PC, para o treino.

Uso:
  python3 tools/estereo.py listar  PASTA_DA_PASSAGEM
  python3 tools/estereo.py extrair PASTA_DA_PASSAGEM SAIDA [--formato png|jpg] [--lente esq|dir|ambas]
  python3 tools/estereo.py video   PASTA_DA_PASSAGEM SAIDA.mp4 [--lente esq|dir] [--fps 30]

Os quadros saem em SAIDA/esq/ e SAIDA/dir/ (ou só a lente escolhida), com nome pelo instante.
O arquivo original não é alterado. PNG é o formato padrão para o treino (sem perda extra).
"""

import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from pmz3d import estereo_arquivo as ea  # noqa: E402


def decodifica(pasta, item):
    bts = ea.le_quadro(pasta, item["pos"], item["bytes"])
    img = cv2.imdecode(np.frombuffer(bts, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"quadro em {item['ts']} não decodifica")
    meio = img.shape[1] // 2
    return img[:, :meio], img[:, meio:]


def cmd_listar(a):
    idx = ea.indice(a.pasta)
    print(f"{len(idx)} quadros")
    if idx:
        print(f"primeiro {idx[0]['ts']:.3f} s, último {idx[-1]['ts']:.3f} s")
    return 0


def cmd_extrair(a):
    idx = ea.indice(a.pasta)
    lentes = ["esq", "dir"] if a.lente == "ambas" else [a.lente]
    for lente in lentes:
        os.makedirs(os.path.join(a.saida, lente), exist_ok=True)
    ext = "png" if a.formato == "png" else "jpg"
    for i, item in enumerate(idx):
        esq, dir_ = decodifica(a.pasta, item)
        for lente in lentes:
            img = esq if lente == "esq" else dir_
            nome = os.path.join(a.saida, lente, f"{i:06d}_{item['ts']:.3f}.{ext}")
            cv2.imwrite(nome, img)
    print(f"{len(idx)} quadros em {a.saida}")
    return 0


def cmd_video(a):
    """MP4 só para quem precisa dele, gerado no PC com ffmpeg a partir dos quadros extraídos."""
    if not shutil.which("ffmpeg"):
        print("ffmpeg não encontrado: instale-o no PC", file=sys.stderr)
        return 2
    tmp = a.saida + ".frames"
    cmd_extrair(argparse.Namespace(pasta=a.pasta, saida=tmp, formato="png", lente=a.lente))
    lista = sorted(os.listdir(os.path.join(tmp, a.lente)))
    with open(os.path.join(tmp, "lista.txt"), "w", encoding="utf-8") as f:
        for nome in lista:
            f.write(f"file '{os.path.join(tmp, a.lente, nome)}'\nduration {1 / a.fps:.6f}\n")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            os.path.join(tmp, "lista.txt"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            a.saida,
        ],
        check=True,
    )
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("listar")
    p.add_argument("pasta")
    p.set_defaults(fn=cmd_listar)
    p = sub.add_parser("extrair")
    p.add_argument("pasta")
    p.add_argument("saida")
    p.add_argument("--formato", choices=["png", "jpg"], default="png")
    p.add_argument("--lente", choices=["esq", "dir", "ambas"], default="ambas")
    p.set_defaults(fn=cmd_extrair)
    p = sub.add_parser("video")
    p.add_argument("pasta")
    p.add_argument("saida")
    p.add_argument("--lente", choices=["esq", "dir"], default="esq")
    p.add_argument("--fps", type=float, default=30.0)
    p.set_defaults(fn=cmd_video)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
