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


def alertas(disco_info, sistema_info, ultima=None, camera_parada=False, erro=None):
    """Lista de alertas para o operador. Lista vazia quando está tudo bem."""
    avisos = []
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
