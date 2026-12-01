#!/usr/bin/env python3
"""Libera espaço no disco do Pi sem apagar dados que ainda não foram copiados.

Regra: uma passagem só pode ser apagada depois de marcada como transferida
(arquivo `transferida.txt` dentro da pasta da passagem). A marcação é feita
com `marcar`, depois que a cópia foi conferida. Sem --confirmar, nada é apagado.

Uso:
  python3 tools/retencao.py situacao  [RAIZ]
  python3 tools/retencao.py marcar    PASTA_DA_PASSAGEM [...]
  python3 tools/retencao.py apagar    [RAIZ] [--mais-antigas-que DIAS] [--confirmar]
"""

import argparse
import datetime as dt
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pmz3d.config import ARQ_META, ARQ_PROF  # noqa: E402

ARQ_MARCA = "transferida.txt"


def passagens(raiz):
    """Gera (pasta, mtime) de cada passagem em RAIZ (pastas por data ou pastas antigas)."""

    def e_passagem(d):
        return any(os.path.exists(os.path.join(d, n)) for n in (ARQ_META, "sessao.json", ARQ_PROF))

    for nome in sorted(os.listdir(raiz)):
        d = os.path.join(raiz, nome)
        if not os.path.isdir(d):
            continue
        if e_passagem(d):
            yield d
            continue
        for sub in sorted(os.listdir(d)):
            sd = os.path.join(d, sub)
            if os.path.isdir(sd) and e_passagem(sd):
                yield sd


def tamanho(pasta):
    total = 0
    for raiz, _, arquivos in os.walk(pasta):
        for a in arquivos:
            total += os.path.getsize(os.path.join(raiz, a))
    return total


def mb(b):
    return f"{b / 1e6:.1f} MB"


def cmd_situacao(a):
    total = 0
    n = marcadas = 0
    for p in passagens(a.raiz):
        n += 1
        total += tamanho(p)
        if os.path.exists(os.path.join(p, ARQ_MARCA)):
            marcadas += 1
    uso = shutil.disk_usage(a.raiz)
    print(f"passagens: {n} ({marcadas} marcadas como transferidas)")
    print(f"ocupadas pelas passagens: {mb(total)}")
    print(
        f"disco: {mb(uso.free)} livres de {mb(uso.total)} ({uso.used / uso.total * 100:.0f}% usado)"
    )


def cmd_marcar(a):
    for p in a.pastas:
        if not os.path.isdir(p):
            print(f"não é uma pasta: {p}", file=sys.stderr)
            continue
        with open(os.path.join(p, ARQ_MARCA), "w", encoding="utf-8") as f:
            f.write(
                f"transferida em {dt.datetime.now().astimezone().isoformat(timespec='seconds')}\n"
            )
        print(f"marcada: {p}")


def cmd_apagar(a):
    limite = None
    if a.mais_antigas_que is not None:
        limite = dt.datetime.now().timestamp() - a.mais_antigas_que * 86400
    candidatas, liberado = [], 0
    for p in passagens(a.raiz):
        if not os.path.exists(os.path.join(p, ARQ_MARCA)):
            continue  # nunca apaga o que não foi marcado como transferido
        if limite is not None and os.path.getmtime(p) > limite:
            continue
        candidatas.append(p)
        liberado += tamanho(p)
    for p in candidatas:
        print(("apagaria: " if not a.confirmar else "apagando: ") + p)
    print(f"{len(candidatas)} passagens, {mb(liberado)}")
    if not a.confirmar:
        print("nada foi apagado (use --confirmar)")
        return
    for p in candidatas:
        shutil.rmtree(p)
    print("feito")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    padrao = os.path.expanduser("~/tof_capturas")

    p = sub.add_parser("situacao")
    p.add_argument("raiz", nargs="?", default=padrao)
    p.set_defaults(fn=cmd_situacao)

    p = sub.add_parser("marcar")
    p.add_argument("pastas", nargs="+")
    p.set_defaults(fn=cmd_marcar)

    p = sub.add_parser("apagar")
    p.add_argument("raiz", nargs="?", default=padrao)
    p.add_argument("--mais-antigas-que", type=float, metavar="DIAS")
    p.add_argument("--confirmar", action="store_true")
    p.set_defaults(fn=cmd_apagar)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
