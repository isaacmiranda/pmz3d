#!/usr/bin/env python3
"""Ferramentas para ler as passagens gravadas pelo PMZ3D.

Uso:
  python3 tools/passagens.py listar  RAIZ                       # lista as passagens
  python3 tools/passagens.py indice  RAIZ -o indice.csv [-p pesagens.csv]
  python3 tools/passagens.py nuvens  PASTA -o SAIDA [--passo 2]  # uma nuvem .npz por quadro

RAIZ é a pasta de capturas (por padrão ~/tof_capturas). Cada passagem tem
metadata.json (manifesto), profundidade_uint16.bin e, se existir,
confianca_float32.bin. Os arquivos são lidos como sequência de quadros.

Não depende da câmera: roda no PC, numa cópia dos dados.
"""

import argparse
import csv
import gzip
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pmz3d.config import ARQ_CONF, ARQ_META, ARQ_PROF, FOV_H_DEG, FOV_V_DEG  # noqa: E402


def _ler_meta(pasta):
    for nome in (ARQ_META, "sessao.json"):  # sessao.json: primeiras gravações, formato antigo
        p = os.path.join(pasta, nome)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f), nome
    return None, None


def passagens(raiz):
    """Gera (pasta, manifesto) para cada passagem encontrada em RAIZ."""

    def e_passagem(d):
        return any(os.path.exists(os.path.join(d, n)) for n in (ARQ_META, "sessao.json", ARQ_PROF))

    for nome in sorted(os.listdir(raiz)):
        d = os.path.join(raiz, nome)
        if not os.path.isdir(d):
            continue
        candidatos = [d] if e_passagem(d) else [os.path.join(d, s) for s in sorted(os.listdir(d))]
        for c in candidatos:
            if os.path.isdir(c) and e_passagem(c):
                meta, _ = _ler_meta(c)
                yield c, meta or {}


def _ler_bin(pasta, nome, dtype):
    """Lê um arquivo binário da passagem, compactado (.gz) ou não."""
    p = os.path.join(pasta, nome)
    if os.path.exists(p):
        return np.fromfile(p, dtype=dtype)
    with gzip.open(p + ".gz", "rb") as f:
        return np.frombuffer(f.read(), dtype=dtype)


def carregar(pasta):
    """Devolve (manifesto, profundidade[N,h,w] uint16 mm, confiança[N,h,w] float32 ou None)."""
    meta, origem = _ler_meta(pasta)
    if meta is None:
        raise FileNotFoundError(f"sem manifesto em {pasta}")
    if origem == "sessao.json":
        forma = meta["profundidade"]["forma"]
        conf_existe = os.path.exists(os.path.join(pasta, ARQ_CONF))
    else:
        forma = meta["sensor"]["forma"]
        conf_existe = meta["sensor"]["confianca"] is not None
    h, w = forma
    prof = _ler_bin(pasta, ARQ_PROF, "<u2").reshape(-1, h, w)
    conf = None
    if conf_existe:
        conf = _ler_bin(pasta, ARQ_CONF, "<f4").reshape(-1, h, w)
    return meta, prof, conf


def _linha_indice(pasta, meta, assoc, raiz):
    if meta.get("evento"):  # formato novo
        ev, cap = meta["evento"], meta["captura"]
        id_animal, origem = ev["id_animal"], ev["origem_gatilho"]
        inicio, quadros, perdidos = ev["inicio"], cap["quadros_salvos"], cap["quadros_perdidos"]
    else:  # formato antigo (sessao.json)
        id_animal, origem = "UNKNOWN", "DESCONHECIDA"
        inicio, quadros = meta.get("iniciada"), meta.get("quadros")
        perdidos = meta.get("quadros_perdidos")
    nome = os.path.relpath(pasta, raiz)  # relativo à raiz das capturas, o mesmo nome da associação
    a = assoc.get(nome, {})
    peso = a.get("peso_kg")
    return {
        "pasta": nome,
        "inicio": inicio,
        "id_animal": id_animal,
        "origem_gatilho": origem,
        "quadros": quadros,
        "quadros_perdidos": perdidos,
        "peso_kg": "" if peso is None else peso,
        "associacao": a.get("metodo") or "",
        "conferido_por": a.get("conferido_por") or "",
    }


def cmd_listar(a):
    for pasta, meta in passagens(a.raiz):
        q = (meta.get("captura") or {}).get("quadros_salvos", meta.get("quadros"))
        print(f"{os.path.relpath(pasta, a.raiz)}\tquadros={q}")


def associacoes(raiz, caminho_pesagens):
    """Pesagem de cada passagem: por brinco (eid) ou por horário, com o operador que conferiu."""
    from pmz3d.pesagem import conferencias_ler, indice, le_csv, passagem_de_manifesto

    ps = [
        (os.path.relpath(p, raiz), passagem_de_manifesto(os.path.relpath(p, raiz), m))
        for p, m in passagens(raiz)
    ]
    pesagens = le_csv(caminho_pesagens)
    conf = conferencias_ler(os.path.join(raiz, "conferencias_pesagem.json"))
    linhas = indice(pesagens, [x for _, x in ps], conf)
    return {
        linha["passagem"]: {
            "peso_kg": linha["peso_kg"],
            "metodo": linha["metodo"],
            "conferido_por": linha.get("conferido_por"),
        }
        for linha in linhas
        if linha["passagem"]
    }


def cmd_indice(a):
    assoc = associacoes(a.raiz, a.pesagens) if a.pesagens else {}
    linhas = [_linha_indice(p, m, assoc, a.raiz) for p, m in passagens(a.raiz)]
    campos = [
        "pasta",
        "inicio",
        "id_animal",
        "origem_gatilho",
        "quadros",
        "quadros_perdidos",
        "peso_kg",
        "associacao",
        "conferido_por",
    ]
    with open(a.saida, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(linhas)
    print(f"{len(linhas)} passagens em {a.saida}")


def cmd_nuvens(a):
    meta, prof, conf = carregar(a.pasta)
    h, w = prof.shape[1:]
    fx = (w / 2) / math.tan(math.radians(FOV_H_DEG / 2))
    fy = (h / 2) / math.tan(math.radians(FOV_V_DEG / 2))
    cx, cy = (w - 1) / 2, (h - 1) / 2
    os.makedirs(a.saida, exist_ok=True)
    us, vs = np.meshgrid(np.arange(0, w, a.passo), np.arange(0, h, a.passo))
    for k in range(prof.shape[0]):
        z = prof[k, :: a.passo, :: a.passo].astype(np.float32)
        ok = z > 0
        x = (us - cx) * z / fx
        y = (vs - cy) * z / fy
        xyz = np.stack([x[ok], y[ok], z[ok]], axis=1).astype(np.float32)
        extra = {}
        if conf is not None:
            extra["confianca"] = conf[k, :: a.passo, :: a.passo][ok].astype(np.float32)
        np.savez_compressed(os.path.join(a.saida, f"nuvem_{k:05d}.npz"), xyz=xyz, **extra)
    print(f"{prof.shape[0]} nuvens em {a.saida} (intrínsecas aproximadas)")


def cmd_png(a):
    """Um PNG por quadro. Padrão: 16 bits em escala de cinza, com o valor em mm (sem perda)."""
    import cv2  # só este comando precisa do OpenCV

    meta, prof, conf = carregar(a.pasta)
    os.makedirs(a.saida, exist_ok=True)
    for k in range(prof.shape[0]):
        quadro = prof[k]
        if a.cor:
            g = np.clip(quadro.astype(np.float32) * 255.0 / a.alcance, 0, 255).astype(np.uint8)
            img = cv2.applyColorMap(g, cv2.COLORMAP_RAINBOW)  # só para inspeção visual
        else:
            img = quadro  # uint16: o OpenCV grava PNG de 16 bits
        cv2.imwrite(os.path.join(a.saida, f"frame_{k:05d}.png"), img)
    modo = "colorido (8 bits, inspeção)" if a.cor else "16 bits em mm (treinamento)"
    print(f"{prof.shape[0]} PNGs em {a.saida}: {modo}")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("listar")
    p.add_argument("raiz", nargs="?", default=os.path.expanduser("~/tof_capturas"))
    p.set_defaults(fn=cmd_listar)

    p = sub.add_parser("indice")
    p.add_argument("raiz", nargs="?", default=os.path.expanduser("~/tof_capturas"))
    p.add_argument("-o", "--saida", default="indice.csv")
    p.add_argument(
        "-p", "--pesagens", help="CSV de pesagens (id_animal,data,hora,peso_kg,responsavel)"
    )
    p.set_defaults(fn=cmd_indice)

    p = sub.add_parser("nuvens")
    p.add_argument("pasta")
    p.add_argument("-o", "--saida", required=True)
    p.add_argument("--passo", type=int, default=2)
    p.set_defaults(fn=cmd_nuvens)

    p = sub.add_parser("png")
    p.add_argument("pasta")
    p.add_argument("-o", "--saida", required=True)
    p.add_argument(
        "--cor",
        action="store_true",
        help="gera PNG colorido de 8 bits, só para inspeção (não usar no treino)",
    )
    p.add_argument("--alcance", type=int, default=4000, help="alcance em mm, para o modo --cor")
    p.set_defaults(fn=cmd_png)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
