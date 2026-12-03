"""Informações de operação: o que quem opera precisa ver para saber se está tudo bem.

Tudo aqui é leitura barata (estatísticas do disco, arquivos do sistema) ou cálculo
puro, para que possa ser chamado a cada consulta de estado.
"""

import os
import shutil

from .config import ALERTA_DISCO_PCT, ALERTA_TEMP_C, TAXA_GRAVACAO_BPS

GB = 1024**3
MB = 1024**2


def disco(pasta):
    """Espaço livre e uso do disco onde ficam as passagens."""
    uso = shutil.disk_usage(pasta)
    livre_pct = 100 * uso.free / uso.total
    return {
        "livre_gb": round(uso.free / GB, 2),
        "total_gb": round(uso.total / GB, 2),
        "uso_pct": round(100 * uso.used / uso.total, 1),
        "livre_pct": round(livre_pct, 1),
        # tempo de gravação contínua restante, com a taxa típica de 30 fps
        "horas_restantes": horas_restantes(uso.free),
    }


def horas_restantes(livre_bytes, taxa_bps=TAXA_GRAVACAO_BPS):
    """Horas de gravação contínua que cabem no espaço livre (estimativa de pior caso)."""
    if taxa_bps <= 0:
        return None
    return round(livre_bytes / taxa_bps / 3600, 1)


def temperatura_c():
    """Temperatura da CPU em °C, ou None se o sistema não informar."""
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as f:
            return round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None


def ram_livre_mb():
    """Memória disponível (MemAvailable do kernel), em MB."""
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for linha in f:
                if linha.startswith("MemAvailable:"):
                    return round(int(linha.split()[1]) / 1024, 1)
    except (OSError, ValueError):
        pass
    return None


def sistema():
    """Temperatura, memória e carga do sistema."""
    try:
        carga = round(os.getloadavg()[0], 2)
    except OSError:
        carga = None
    return {"temperatura_c": temperatura_c(), "ram_livre_mb": ram_livre_mb(), "carga": carga}


def alertas(
    disco_info,
    sistema_info,
    ultima=None,
    camera_parada=False,
    erro=None,
    alimentacao=None,
    queda=None,
    sensores=None,
):
    """Lista de alertas para o operador. Lista vazia quando está tudo bem."""
    avisos = list(sensores or [])
    aviso_alim = alerta_alimentacao(alimentacao)
    if aviso_alim:
        avisos.append(aviso_alim)
    if queda:
        avisos.append(
            f"câmera caiu às {queda['hora']} (código {queda['codigo']}): "
            + (
                "subtensão recente"
                if alimentacao and alimentacao["subtensao_ja_ocorreu"]
                else "causa não identificada"
            )
        )
    if disco_info["livre_pct"] < ALERTA_DISCO_PCT:
        avisos.append(f"pouco espaço em disco: {disco_info['livre_gb']} GB livres")
    temp = sistema_info.get("temperatura_c")
    if temp is not None and temp >= ALERTA_TEMP_C:
        avisos.append(f"Raspberry quente ({temp} °C): a CPU pode estar limitando o desempenho")
    if camera_parada:
        avisos.append("câmera sem quadros: verifique o processo e o cabo CSI")
    if ultima and ultima.get("perdidos"):
        avisos.append(f"última passagem perdeu {ultima['perdidos']} quadros")
    if erro:
        avisos.append(f"erro na gravação: {erro}")
    return avisos


# ---------- alimentação e quedas (diagnóstico do Raspberry) ----------

# bits de `vcgencmd get_throttled` (documentação do Raspberry Pi)
BIT_SUBTENSAO_AGORA = 0x1
BIT_LIMITADO_AGORA = 0x4
BIT_SUBTENSAO_OCORREU = 0x10000
BIT_LIMITADO_OCORREU = 0x40000

_cache_throttled = {"t": 0.0, "v": None}


def decodifica_throttled(valor):
    """Dicionário com os estados de alimentação a partir do valor hexadecimal do vcgencmd."""
    return {
        "subtensao_agora": bool(valor & BIT_SUBTENSAO_AGORA),
        "limitado_agora": bool(valor & BIT_LIMITADO_AGORA),
        "subtensao_ja_ocorreu": bool(valor & BIT_SUBTENSAO_OCORREU),
        "limitado_ja_ocorreu": bool(valor & BIT_LIMITADO_OCORREU),
        "bruto": hex(valor),
    }


def le_throttled(agora=None, intervalo_s=10.0):
    """Estado de alimentação do Pi (cacheado por intervalo_s). None fora do Raspberry."""
    import time

    agora = time.time() if agora is None else agora
    if agora - _cache_throttled["t"] < intervalo_s:
        return _cache_throttled["v"]
    v = None
    try:
        import subprocess

        saida = subprocess.run(
            ["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=2
        ).stdout
        if "=" in saida:
            v = decodifica_throttled(int(saida.split("=", 1)[1].strip(), 16))
    except (OSError, ValueError, subprocess.SubprocessError):
        v = None
    _cache_throttled.update(t=agora, v=v)
    return v


def alerta_alimentacao(estado):
    """Texto de alerta quando há subtensão agora ou já ocorreu (None quando está tudo bem)."""
    if not estado:
        return None
    if estado["subtensao_agora"]:
        return "subtensão de alimentação agora: troque a fonte (5 V / 2,5 A ou mais)"
    if estado["subtensao_ja_ocorreu"]:
        return "subtensão de alimentação ocorreu desde o último boot: verifique a fonte"
    return None
