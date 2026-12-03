"""Escolha da pasta de gravação: SSD USB quando estiver montado e gravável; senão, cartão SD.

Decisão do usuário (2026-12-01): detectar o SSD quando conectado; sem SSD, trabalhar só com o
cartão de memória. Lê /proc/mounts; a função de decisão não toca no sistema de arquivos, para
ser testável no PC.
"""

import os

from .config import DESTINO_SSD_SUBPASTA

# discos USB aparecem como /dev/sdX; o cartão SD aparece como /dev/mmcblkX (fica de fora)
PREFIXO_USB = "/dev/sd"
SISTEMAS_ACEITOS = {"ext4", "exfat", "vfat", "ntfs", "ntfs3", "btrfs", "xfs"}


def _desescapa(texto):
    # /proc/mounts escreve espaços e tabs como \040 e \011
    return texto.replace("\\040", " ").replace("\\011", "\t").replace("\\134", "\\")


def montagens_usb(texto_mounts):
    """Pontos de montagem de discos USB, na ordem em que aparecem."""
    achados = []
    for linha in texto_mounts.splitlines():
        partes = linha.split()
        if len(partes) < 3:
            continue
        dispositivo, ponto, sistema = partes[0], _desescapa(partes[1]), partes[2]
        if not dispositivo.startswith(PREFIXO_USB):
            continue
        if sistema not in SISTEMAS_ACEITOS or ponto == "/":
            continue
        achados.append(ponto)
    return achados


def escolhe_destino(padrao, texto_mounts, gravavel=os.access):
    """Devolve (pasta, tipo): ("SSD", pasta no SSD) ou ("SD", padrão).

    `gravavel(caminho, os.W_OK)` diz se o ponto de montagem aceita escrita. Um SSD só monta
    como somente leitura quando há erro no disco; nesse caso cai para o cartão.
    """
    for ponto in montagens_usb(texto_mounts):
        if gravavel(ponto, os.W_OK):
            return os.path.join(ponto, DESTINO_SSD_SUBPASTA), "SSD"
    return padrao, "SD"


def le_mounts(caminho="/proc/mounts"):
    try:
        with open(caminho, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""
