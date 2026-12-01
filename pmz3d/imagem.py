"""Operações sobre a imagem de profundidade: orientação, média, medição e cores.

Nada aqui depende do hardware: são funções puras sobre arrays numpy.
"""

import json
import warnings

import cv2
import numpy as np

from .config import (CONFIG_VISUAL, M_BORDA, PONTO_RAIO, ROTS, FILTROS,
                     VISTA_PADRAO)


def validar_vista(v):
    """Configuração de visualização validada, ou None se inválida."""
    try:
        rot = int(v["rot"])
        filtro = int(v["filtro"])
        fh = bool(v["fh"])
        fv = bool(v["fv"])
    except (KeyError, TypeError, ValueError):
        return None
    if rot not in ROTS or filtro not in FILTROS:
        return None
    return {"rot": rot, "fh": fh, "fv": fv, "filtro": filtro}


def ler_vista():
    """Última configuração salva, ou a padrão."""
    try:
        with open(CONFIG_VISUAL, encoding="utf-8") as f:
            v = validar_vista(json.load(f))
        if v is not None:
            return v
    except (OSError, ValueError):
        pass
    return dict(VISTA_PADRAO)


def salvar_vista(vista):
    with open(CONFIG_VISUAL, "w", encoding="utf-8") as f:
        json.dump(vista, f, indent=2)


def orientar(a, vista):
    """Rotação horária em graus, depois espelhamentos. Devolve uma cópia contígua."""
    b = np.rot90(a, k=-((vista["rot"] // 90) % 4))
    if vista["fh"]:
        b = b[:, ::-1]
    if vista["fv"]:
        b = b[::-1, :]
    return np.ascontiguousarray(b)


def mediana(frames):
    """Mediana temporal, ignorando zeros (zero = sem leitura)."""
    st = np.stack(frames).astype(np.float32)
    st[st <= 0] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pixel sem nenhuma leitura gera aviso
        return np.nan_to_num(np.nanmedian(st, axis=0), nan=0.0)


def ponto(d, fx, fy):
    """Distância (mm) na vizinhança de um ponto, em fração da imagem.

    Usa a mediana dos pixels válidos numa janela (2R+1) x (2R+1).
    Devolve (mm ou None, x, y) em pixels.
    """
    if d is None:
        return None, None, None
    h, w = d.shape
    x = min(max(int(fx * (w - 1)), 0), w - 1)
    y = min(max(int(fy * (h - 1)), 0), h - 1)
    janela = d[max(0, y - PONTO_RAIO):y + PONTO_RAIO + 1,
               max(0, x - PONTO_RAIO):x + PONTO_RAIO + 1]
    validos = janela[np.isfinite(janela) & (janela > 0)]
    mm = float(np.median(validos)) if validos.size else None
    return mm, x, y


def toca_borda(mask, margem=M_BORDA):
    """True se a máscara encosta numa das bordas da imagem (dentro da margem)."""
    m = margem
    return bool(mask[:m].any() or mask[-m:].any() or mask[:, :m].any() or mask[:, -m:].any())


def colorir(depth, alcance_mm):
    """Profundidade em cores (mapa RAINBOW), para a pré-visualização e a inspeção."""
    d = np.nan_to_num(depth, nan=0.0, posinf=0.0, neginf=0.0)
    g = np.clip(d * 255.0 / alcance_mm, 0, 255).astype(np.uint8)
    return cv2.applyColorMap(g, cv2.COLORMAP_RAINBOW)


def legenda_png():
    """Barra de cores gerada com o mesmo mapa da pré-visualização."""
    grad = np.arange(256, dtype=np.uint8).reshape(1, 256)
    barra = cv2.applyColorMap(grad, cv2.COLORMAP_RAINBOW)
    barra = cv2.resize(barra, (256, 20), interpolation=cv2.INTER_NEAREST)
    ok, png = cv2.imencode(".png", barra)
    return png.tobytes() if ok else b""
