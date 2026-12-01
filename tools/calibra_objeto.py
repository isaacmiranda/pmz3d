#!/usr/bin/env python3
"""Calibração simples com um objeto de tamanho conhecido (ex.: celular deitado).

Uso (no PC, com o servidor no Pi rodando):
  python3 tools/calibra_objeto.py --largura 159.99 --altura 74.36 --distancia 159

  --largura, --altura: lados do objeto em mm, na horizontal e na vertical da imagem
  --distancia: distância, em mm, da lente da câmera à face do objeto (régua)

O script põe a câmera em orientação bruta (0°, sem filtro) enquanto roda, e
restaura a configuração anterior ao final.

O que ele estima:
  - unidade: a profundidade medida no objeto, dividida pela distância da régua
    (esperado 1,0; se for ~10, a unidade é cm)
  - distância focal efetiva em cada eixo (fx, fy), a partir do tamanho em pixels
  - relação fx/fy, que não depende da distância

A análise (funcao analisa) é pura e roda sem câmera; é o que os testes usam.
"""

import argparse
import json
import math
import sys
import time
import urllib.request

import numpy as np

FOV_H_DEG = 62.8  # campo de visão aproximado (documento de ideia); a calibração corrige
FOV_V_DEG = 37.9


def _maior_regiao(mask):
    """Maior componente conectado (4 vizinhos) de uma máscara booleana. Ruído isolado sai."""
    h, w = mask.shape
    visitado = np.zeros_like(mask, dtype=bool)
    melhor = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if visitado[y0, x0]:
            continue
        pilha = [(y0, x0)]
        visitado[y0, x0] = True
        comp = []
        while pilha:
            y, x = pilha.pop()
            comp.append((y, x))
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not visitado[ny, nx]:
                    visitado[ny, nx] = True
                    pilha.append((ny, nx))
        if len(comp) > len(melhor):
            melhor = comp
    out = np.zeros_like(mask, dtype=bool)
    if melhor:
        ys, xs = zip(*melhor)
        out[list(ys), list(xs)] = True
    return out


def analisa(D, largura_mm, altura_mm, distancia_mm, tolerancia_mm=30.0, area=None,
            fov_h_deg=FOV_H_DEG, fov_v_deg=FOV_V_DEG):
    """Analisa um quadro de profundidade (mm) com um objeto plano e de tamanho conhecido.

    area: (x0, y0, x1, y1) em pixels do quadro D; se dada, só o que estiver dentro dela
    conta como objeto (o usuário desenha a caixa em volta). Sem área, usa a maior região
    conectada na faixa de distância. Devolve um dicionário com as estimativas.
    """
    D = np.asarray(D, dtype=np.float64)
    h, w = D.shape
    faixa = (D > 0) & (np.abs(D - distancia_mm) <= tolerancia_mm)
    if area is not None:
        x0, y0, x1, y1 = area
        caixa = np.zeros_like(faixa)
        caixa[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = True
        faixa &= caixa
    mask = _maior_regiao(faixa) if faixa.any() else faixa
    if mask.sum() < 50:
        cm = (D > 0) & (np.abs(D - distancia_mm / 10) <= tolerancia_mm / 10)
        if cm.sum() >= 50:
            raise ValueError("objeto aparece a %.1f mm: a leitura parece estar em cm, não em mm"
                             % (distancia_mm / 10))
        raise ValueError("objeto não encontrado perto da distância informada")
    ys, xs = np.nonzero(mask)
    # percentis em vez de min/max: borda com ruído não estica a caixa
    x0, x1 = np.percentile(xs, [1, 99])
    y0, y1 = np.percentile(ys, [1, 99])
    w_px = float(x1 - x0 + 1)
    h_px = float(y1 - y0 + 1)
    if area is not None:
        # com área desenhada, o objeto não pode encostar nas bordas da área
        x0, y0, x1, y1 = area
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(w, x1), min(h, y1)
        toca = bool(mask[y0].any() or mask[y1 - 1].any() or mask[:, x0].any() or mask[:, x1 - 1].any())
        if toca:
            raise ValueError("a mesma distância aparece até as bordas da área: outra superfície "
                             "está a ~%d mm, perto do objeto. Afaste o objeto da superfície, "
                             "use uma distância diferente ou aponte a câmera para um fundo mais longe"
                             % round(distancia_mm))
    else:
        toca = bool(mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())
        # recusa o que não é um objeto plano e inteiro na cena
        if toca:
            raise ValueError("o objeto toca a borda da imagem: afaste a câmera ou use um objeto menor")
    preenchimento = mask.sum() / (w_px * h_px)
    if preenchimento < 0.8:
        raise ValueError("a região encontrada não é um retângulo (preenchimento %d%%): "
                         "confira se só o objeto está nessa distância" % round(preenchimento * 100))
    z_med = float(np.median(D[mask]))

    # pinhole: tamanho_px = tamanho_mm * f / Z
    fx_ruler = w_px * distancia_mm / largura_mm
    fy_ruler = h_px * distancia_mm / altura_mm
    fx_medido = w_px * z_med / largura_mm
    fy_medido = h_px * z_med / altura_mm

    fx_fov = (w / 2) / math.tan(math.radians(fov_h_deg / 2))
    fy_fov = (h / 2) / math.tan(math.radians(fov_v_deg / 2))
    # a escala tem de ser compatível com o campo de visão; senão a distância ou o objeto estão errados
    for f_medido, f_esp in ((fx_ruler, fx_fov), (fy_ruler, fy_fov)):
        if not (0.5 * f_esp <= f_medido <= 2.0 * f_esp):
            raise ValueError("escala incompatível com o campo de visão (f=%.0f px, esperado ~%.0f): "
                             "confira a distância e o tamanho do objeto" % (f_medido, f_esp))

    return {
        "resolucao": [w, h],
        "pixels_objeto": int(mask.sum()),
        "caixa_px": [round(w_px, 1), round(h_px, 1)],
        "toca_a_borda": toca,
        "profundidade_medida_mm": round(z_med, 1),
        "distancia_regua_mm": distancia_mm,
        "unidade_relativa": round(z_med / distancia_mm, 3),
        "fx_com_regua": round(fx_ruler, 1),
        "fy_com_regua": round(fy_ruler, 1),
        "fx_com_medido": round(fx_medido, 1),
        "fy_com_medido": round(fy_medido, 1),
        "fx_fov_aproximado": round(fx_fov, 1),
        "fy_fov_aproximado": round(fy_fov, 1),
        "razao_fx_fy": round(fx_ruler / fy_ruler, 3),
        "razao_esperada_fx_fy": round(fx_fov / fy_fov, 3),
        "razao_lados_medida_px": round(w_px / h_px, 3),
        "razao_lados_objeto": round(largura_mm / altura_mm, 3),
    }


def busca_quadro(servidor, n=30, pausa=0.1):
    """Média de n quadros (já filtrados pelo servidor), em mm. Sem sinal: zeros."""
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--servidor", default="http://192.168.0.16:8000")
    ap.add_argument("--largura", type=float, required=True, help="lado horizontal, mm")
    ap.add_argument("--altura", type=float, required=True, help="lado vertical, mm")
    ap.add_argument("--distancia", type=float, required=True, help="distância da lente, mm")
    ap.add_argument("--quadros", type=int, default=30)
    a = ap.parse_args(argv)

    status = json.loads(urllib.request.urlopen(a.servidor + "/api/status", timeout=5).read())
    antiga = status["config"]
    _config(a.servidor, "rot=0&fh=0&fv=0&filtro=5")
    try:
        D = busca_quadro(a.servidor, n=a.quadros)
    finally:
        _config(a.servidor, f"rot={antiga['rot']}&fh={int(antiga['fh'])}&fv={int(antiga['fv'])}"
                            f"&filtro={antiga['filtro']}")
    r = analisa(D, a.largura, a.altura, a.distancia)
    for k, v in r.items():
        print(f"{k}: {v}")
    print()
    if r["toca_a_borda"]:
        print("AVISO: o objeto toca a borda da imagem; aproxime a câmera ou use um objeto menor")
    ok_unidade = abs(r["unidade_relativa"] - 1.0) < 0.05
    print("unidade em mm confirmada" if ok_unidade else
          "a unidade NÃO bate com mm: verifique a leitura antes de calibrar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
