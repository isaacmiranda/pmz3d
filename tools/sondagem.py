#!/usr/bin/env python3
"""Sondagem de um sensor isolado, para a bancada: mostra o que chega da porta, sem o servidor.

Uso (no Raspberry, com o sensor conectado):
  python3 tools/sondagem.py lidar  /dev/ttyS0   [--segundos 10]
  python3 tools/sondagem.py radar  /dev/ttyUSB0 [--segundos 10]
  python3 tools/sondagem.py rfid   /dev/ttyACM0 [--segundos 10]

Não altera a configuração do sensor (só o leitor RFID recebe a região e a potência do projeto,
e só se você pedir com --configura). Use para confirmar porta, baud e formato antes do servidor.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pmz3d import config as cfg  # noqa: E402
from pmz3d.fm50x import FM50x  # noqa: E402
from pmz3d.lidar import Decodificador as DecLidar  # noqa: E402
from pmz3d.lidar import classifica
from pmz3d.radar import DecodificadorRadar, no_corredor  # noqa: E402


def sonda_lidar(porta, segundos):
    dec = DecLidar()
    print("lidar: distância, válido e classificação (piso ou animal)")
    return _laço(
        porta,
        segundos,
        dec,
        lambda q: f"{q['distancia_mm']} mm  valido={q['valido']}  {classifica(q)}",
    )


def sonda_radar(porta, segundos):
    dec = DecodificadorRadar()
    print("radar: alvos ativos (x, y, velocidade) e se algum está no corredor")

    def fmt(alvos):
        ativos = [a for a in alvos if a["ativo"]]
        partes = [f"({a['x_mm']}, {a['y_mm']}, v={a['velocidade_cm_s']})" for a in ativos]
        return (" ".join(partes) or "sem alvo") + (
            "  [no corredor]" if any(no_corredor(a) for a in alvos) else ""
        )

    return _laço(porta, segundos, dec, fmt)


def sonda_rfid(porta, segundos, configura):
    leitor = FM50x(porta, cfg.RFID_ANTENA)
    print("rfid: versão, id e tags lidas")
    print("   versão:", leitor.versao(), "| id:", leitor.id_leitor())
    if configura:
        leitor.configura()
        print("   região e potência do projeto aplicadas")
    prazo = time.time() + segundos
    vistos = set()
    while time.time() < prazo:
        for epc in leitor.le_varios():
            if epc not in vistos:
                vistos.add(epc)
                print("   tag:", epc)
        time.sleep(0.05)
    print(f"tags distintas em {segundos} s: {len(vistos)}")
    return 0


def _laço(porta, segundos, dec, fmt):
    prazo = time.time() + segundos
    n = 0
    while time.time() < prazo:
        dados = porta.read(256)
        if not dados:
            time.sleep(0.01)
            continue
        for item in dec.alimenta(dados):
            n += 1
            print("  ", fmt(item))
    print(f"{n} leituras em {segundos} s; descartadas pela soma: {getattr(dec, 'descartados', 0)}")
    return 0


def abre(dispositivo, baud):
    import serial

    return serial.Serial(dispositivo, baud, timeout=0.1)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("sensor", choices=["lidar", "radar", "rfid"])
    ap.add_argument("porta")
    ap.add_argument("--segundos", type=float, default=10)
    ap.add_argument(
        "--configura", action="store_true", help="aplica região e potência do projeto (rfid)"
    )
    a = ap.parse_args(argv)
    if a.sensor == "lidar":
        return sonda_lidar(abre(a.porta, cfg.LIDAR_BAUD), a.segundos)
    if a.sensor == "radar":
        return sonda_radar(abre(a.porta, cfg.RADAR_BAUD), a.segundos)
    return sonda_rfid(abre(a.porta, cfg.RFID_BAUD), a.segundos, a.configura)


if __name__ == "__main__":
    sys.exit(main())
