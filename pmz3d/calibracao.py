"""Calibração com objeto plano de tamanho conhecido.

Com um objeto de lados conhecidos a uma distância medida com régua, estima:
  - a unidade da profundidade (esperado 1,0 para mm);
  - a distância focal efetiva em cada eixo (pinhole: tamanho_px = tamanho_mm * f / Z);
  - a razão fx/fy, que não depende da distância.

Este módulo não depende de câmera: recebe um quadro de profundidade e devolve números.
"""

import json
import math

import numpy as np

from .config import FOV_H_DEG, FOV_V_DEG


def maior_regiao(mask):
    """Maior componente conectado (4 vizinhos) de uma máscara. Ruído isolado sai."""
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
    saida = np.zeros_like(mask, dtype=bool)
    if melhor:
        ys, xs = zip(*melhor)
        saida[list(ys), list(xs)] = True
    return saida


def analisa(
    D,
    largura_mm,
    altura_mm,
    distancia_mm,
    tolerancia_mm=30.0,
    area=None,
    fov_h_deg=FOV_H_DEG,
    fov_v_deg=FOV_V_DEG,
):
    """Estima unidade, focal e razão a partir de um quadro com o objeto.

    area: (x0, y0, x1, y1) em pixels; se dada, só o que está dentro dela conta.
    Sem área, usa a maior região conectada na faixa de distância.
    Lança ValueError com a causa quando o objeto não é válido.
    """
    D = np.asarray(D, dtype=np.float64)
    h, w = D.shape
    faixa = (D > 0) & (np.abs(D - distancia_mm) <= tolerancia_mm)
    if area is not None:
        x0, y0, x1, y1 = area
        caixa = np.zeros_like(faixa)
        caixa[max(0, y0) : min(h, y1), max(0, x0) : min(w, x1)] = True
        faixa &= caixa
    mask = maior_regiao(faixa) if faixa.any() else faixa
    if mask.sum() < 50:
        cm = (D > 0) & (np.abs(D - distancia_mm / 10) <= tolerancia_mm / 10)
        if cm.sum() >= 50:
            raise ValueError(
                "objeto aparece a %.1f mm: a leitura parece estar em cm, não em mm"
                % (distancia_mm / 10)
            )
        raise ValueError("objeto não encontrado perto da distância informada")

    ys, xs = np.nonzero(mask)
    x0, x1 = np.percentile(xs, [1, 99])  # percentis: borda com ruído não estica a caixa
    y0, y1 = np.percentile(ys, [1, 99])
    w_px = float(x1 - x0 + 1)
    h_px = float(y1 - y0 + 1)
    z_med = float(np.median(D[mask]))

    toca = _toca_borda_da_area(mask, area, h, w)
    if area is not None:
        if toca:
            raise ValueError(
                "a mesma distância aparece até as bordas da área: outra superfície "
                "está a ~%d mm, perto do objeto. Afaste o objeto da superfície, "
                "use uma distância diferente ou aponte a câmera para um fundo mais longe"
                % round(distancia_mm)
            )
    elif toca:
        raise ValueError("o objeto toca a borda da imagem: afaste a câmera ou use um objeto menor")

    preenchimento = mask.sum() / (w_px * h_px)
    if preenchimento < 0.8:
        raise ValueError(
            "a região encontrada não é um retângulo (preenchimento %d%%): "
            "confira se só o objeto está nessa distância" % round(preenchimento * 100)
        )

    fx_ruler = w_px * distancia_mm / largura_mm
    fy_ruler = h_px * distancia_mm / altura_mm
    fx_fov = (w / 2) / math.tan(math.radians(fov_h_deg / 2))
    fy_fov = (h / 2) / math.tan(math.radians(fov_v_deg / 2))
    for f_medido, f_esp in ((fx_ruler, fx_fov), (fy_ruler, fy_fov)):
        if not (0.5 * f_esp <= f_medido <= 2.0 * f_esp):
            raise ValueError(
                "escala incompatível com o campo de visão (f=%.0f px, esperado ~%.0f): "
                "confira a distância e o tamanho do objeto" % (f_medido, f_esp)
            )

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
        "fx_com_medido": round(w_px * z_med / largura_mm, 1),
        "fy_com_medido": round(h_px * z_med / altura_mm, 1),
        "fx_fov_aproximado": round(fx_fov, 1),
        "fy_fov_aproximado": round(fy_fov, 1),
        "razao_fx_fy": round(fx_ruler / fy_ruler, 3),
        "razao_esperada_fx_fy": round(fx_fov / fy_fov, 3),
        "razao_lados_medida_px": round(w_px / h_px, 3),
        "razao_lados_objeto": round(largura_mm / altura_mm, 3),
    }


def _toca_borda_da_area(mask, area, h, w):
    """Com área, a checagem é nas bordas da área; sem área, nas da imagem."""
    if area is None:
        return bool(mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())
    x0, y0, x1, y1 = area
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    return bool(mask[y0].any() or mask[y1 - 1].any() or mask[:, x0].any() or mask[:, x1 - 1].any())


# ---------- resultados guardados ----------


def ler_ultima(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def salvar_ultima(caminho, resultado):
    try:
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(resultado, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("erro ao salvar calibração:", e, flush=True)


def ler_historico(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            h = json.load(f)
        return h if isinstance(h, list) else []
    except (OSError, ValueError):
        return []


def acrescenta_historico(caminho, resultado, limite=50):
    """Guarda o resumo do resultado (distância e focal) para comparar depois."""
    hist = ler_historico(caminho)
    hist.append(
        {
            k: resultado[k]
            for k in (
                "quando",
                "distancia_regua_mm",
                "profundidade_medida_mm",
                "unidade_relativa",
                "fx_com_regua",
                "fy_com_regua",
                "pixels_objeto",
                "objeto_mm",
            )
        }
    )
    try:
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(hist[-limite:], f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("erro ao salvar histórico de calibração:", e, flush=True)


def comparar(historico, largura, altura, limiar_pct=10):
    """Focal de cada distância para o mesmo objeto.

    Com o sistema certo, a focal não varia com a distância: a dispersão mostra o problema.
    """
    mesmos = [
        h
        for h in historico
        if abs(h["objeto_mm"]["largura"] - largura) < 0.01
        and abs(h["objeto_mm"]["altura"] - altura) < 0.01
    ]
    if len(mesmos) < 2:
        return {
            "linhas": mesmos,
            "veredito": "precisa de pelo menos 2 distâncias com o mesmo objeto",
        }
    fx = [h["fx_com_regua"] for h in mesmos]
    media = sum(fx) / len(fx)
    disp = (max(fx) - min(fx)) / media * 100
    if disp < limiar_pct:
        veredito = "focal consistente entre distâncias (variação %.0f%%)" % disp
    else:
        veredito = (
            "focal varia %.0f%% entre distâncias: confira a orientação do objeto "
            "e o tamanho em pixels; o campo de visão pode não ser o do documento" % disp
        )
    return {"linhas": mesmos, "dispersao_fx_pct": round(disp, 1), "veredito": veredito}
