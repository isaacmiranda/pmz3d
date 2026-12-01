#!/usr/bin/env python3
"""Pesagem manual: índice com a associação às passagens, relatório e conferência do operador.

Uso:
  python3 tools/pesagem.py indice    RAIZ PESAGENS.csv [-o indice.csv]
  python3 tools/pesagem.py relatorio RAIZ PESAGENS.csv
  python3 tools/pesagem.py conferir  RAIZ NOME_DA_PASSAGEM --por NOME

RAIZ é a pasta de capturas. As conferências ficam em RAIZ/conferencias_pesagem.json,
fora das passagens: o sistema nunca altera o arquivo de pesagens.
"""

import argparse
import csv
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d import manifesto  # noqa: E402
from pmz3d.pesagem import (  # noqa: E402
    conferencias_gravar,
    conferencias_ler,
    indice,
    le_csv,
    passagem_de_manifesto,
    relatorio,
)

ARQ_CONFERENCIAS = "conferencias_pesagem.json"


def passagens(raiz):
    saida = []
    for dirpath, dirnames, _ in os.walk(raiz):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        if manifesto.e_passagem(dirpath) and os.path.exists(
            os.path.join(dirpath, manifesto.ARQ_META)
        ):
            nome = os.path.relpath(dirpath, raiz)
            saida.append(passagem_de_manifesto(nome, manifesto.ler_meta(dirpath)))
    return sorted(saida, key=lambda p: p["inicio"] or 0)


def cmd_indice(a):
    pesagens = le_csv(a.pesagens)
    linhas = indice(pesagens, passagens(a.raiz), conferencias_ler(_arq(a.raiz)))
    campos = [
        "passagem",
        "id_animal",
        "peso_kg",
        "responsavel",
        "metodo",
        "conferido_por",
        "quando",
    ]
    if a.o:
        with open(a.o, "w", newline="", encoding="utf-8") as f:
            _escreve(f, campos, linhas)
    else:
        _escreve(sys.stdout, campos, linhas)
    return 0


def _escreve(f, campos, linhas):
    w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
    w.writeheader()
    for linha in linhas:
        w.writerow({k: "" if linha.get(k) is None else linha.get(k) for k in campos})


def cmd_relatorio(a):
    pesagens = le_csv(a.pesagens)
    ps = passagens(a.raiz)
    rel = relatorio(indice(pesagens, ps, conferencias_ler(_arq(a.raiz))), ps)
    print(f"pesagens sem passagem: {len(rel['pesagens_sem_passagem'])}")
    for linha in rel["pesagens_sem_passagem"]:
        print(f"  {linha['id_animal']} {linha['peso_kg']} kg ({linha['responsavel']})")
    print(f"passagens sem pesagem: {len(rel['passagens_sem_pesagem'])}")
    for nome in rel["passagens_sem_pesagem"]:
        print(f"  {nome}")
    print(f"associações por horário a conferir: {len(rel['para_conferir'])}")
    for linha in rel["para_conferir"]:
        print(f"  {linha['passagem']} <- {linha['id_animal']} {linha['peso_kg']} kg")
    return 0


def cmd_conferir(a):
    existentes = {p["id"] for p in passagens(a.raiz)}
    if a.passagem not in existentes:
        print(f"passagem não encontrada: {a.passagem}", file=sys.stderr)
        return 1
    caminho = _arq(a.raiz)
    dados = conferencias_ler(caminho)
    dados[a.passagem] = {
        "conferido_por": a.por,
        "quando": dt.datetime.now().isoformat(timespec="seconds"),
    }
    conferencias_gravar(caminho, dados)
    print(f"conferida: {a.passagem} por {a.por}")
    return 0


def _arq(raiz):
    return os.path.join(raiz, ARQ_CONFERENCIAS)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("indice")
    p.add_argument("raiz")
    p.add_argument("pesagens")
    p.add_argument("-o")
    p.set_defaults(fn=cmd_indice)
    p = sub.add_parser("relatorio")
    p.add_argument("raiz")
    p.add_argument("pesagens")
    p.set_defaults(fn=cmd_relatorio)
    p = sub.add_parser("conferir")
    p.add_argument("raiz")
    p.add_argument("passagem")
    p.add_argument("--por", required=True)
    p.set_defaults(fn=cmd_conferir)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
