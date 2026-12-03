#!/usr/bin/env python3
"""Ponto de entrada do visualizador e gravador de passagens (PMZ3D).

Uso:
    python3 server.py [--range 4000] [--out ~/tof_capturas] [--port 8000]

A lógica está no pacote `pmz3d/` (veja pmz3d/__init__.py para o mapa dos módulos).
Este arquivo só monta os componentes e sobe o servidor HTTP.
"""

import argparse
import multiprocessing as mp
import os
import signal
from http.server import ThreadingHTTPServer

from pmz3d.armazenamento import escolhe_destino, le_mounts
from pmz3d.camera import TofCamera
from pmz3d.rotas import Handler

RAIZ = os.path.dirname(os.path.abspath(__file__))


def monta_argumentos(argv=None):
    ap = argparse.ArgumentParser(description="Visualizador e gravador da Arducam ToF")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument(
        "--range",
        type=int,
        choices=[2000, 4000],
        default=4000,
        help="alcance da câmera em mm (2000 ou 4000)",
    )
    ap.add_argument(
        "--out",
        default="auto",
        help="pasta das passagens; 'auto' usa o SSD USB se montado e gravável, senão ~/tof_capturas",
    )
    ap.add_argument(
        "--png",
        action="store_true",
        help="também grava um PNG colorido por quadro (mais lento no Pi)",
    )
    return ap.parse_args(argv)


def resolve_destino(valor):
    """Pasta de gravação: caminho explícito ou 'auto' (SSD USB, com cartão SD de reserva)."""
    if valor != "auto":
        return valor
    padrao = os.path.expanduser("~/tof_capturas")
    pasta, tipo = escolhe_destino(padrao, le_mounts())
    print(f"gravação em {pasta} ({tipo})", flush=True)
    return pasta


def inicia_bateria(cam):
    """Liga o monitor de bateria (ADS1115 via I2C), se o divisor estiver montado."""
    import threading

    from pmz3d.adc import ADS1115, LeitorBateria
    from pmz3d.bateria import desliga_sistema, monitora
    from pmz3d.config import BATERIA_ADC_HABILITADA

    if not BATERIA_ADC_HABILITADA:
        return None
    import smbus2  # só no Raspberry com a placa ligada

    leitor = LeitorBateria(ADS1115(smbus2.SMBus(1)))

    def acao():
        cam.desligar()
        desliga_sistema()

    parar = threading.Event()
    threading.Thread(target=monitora, args=(leitor, acao, parar), daemon=True).start()
    return parar


def inicia_sensores(cam):
    """Liga radar, LiDAR e RFID ao ciclo do lote, se SENSORES_HABILITADOS estiver ligado."""
    from pmz3d import config as cfg
    from pmz3d import sensores as sn
    from pmz3d.ciclo import Ciclo
    from pmz3d.lote import ControladorLote

    if not cfg.SENSORES_HABILITADOS:
        return None
    # com o ciclo no comando, o gatilho visual não pode abrir passagens em paralelo
    cam.gatilho.ativo = False
    lidar, radar, rfid = sn.abre_portas(cfg)
    leitores = {
        "lidar": lambda: sn.leitor_lidar(lidar),
        "radar": lambda: sn.leitor_radar(radar),
        "rfid": lambda: sn.leitor_rfid(rfid),
    }
    import time

    from pmz3d.saude import Saude

    saude = Saude(["lidar", "radar", "rfid"], time.time(), cfg.SENSOR_SEM_DADOS_S)
    cam.saude = saude
    servico = sn.ServicoSensores(
        sn.Sensores(ControladorLote(cam.gravador, Ciclo()), saude=saude), leitores
    )
    servico.inicia()
    print("sensores: radar, LiDAR e RFID ligados ao ciclo do lote", flush=True)
    return servico


def monta_estereo(cam):
    """Fonte compartilhada da GXIVISION e a visão para o operador (sem abrir a câmera ainda)."""
    import time

    from pmz3d import config as cfg
    from pmz3d.estereo_gravacao import FonteReconectavel
    from pmz3d.estereo_visao import FonteTravada, VisaoEstereo

    # a fonte tenta abrir a câmera sozinha e reabre se ela cair: não desliga por falta no boot
    fonte = FonteTravada(FonteReconectavel(cfg.ESTEREO_DISPOSITIVO, time.time))
    visao = VisaoEstereo(
        fonte,
        passagem_aberta=lambda: cam.gravador.atual()[0] is not None,
    )
    return fonte, visao


def inicia_estereo(cam, fonte, visao):
    """Grava o par estéreo durante as passagens, se ESTEREO_HABILITADO estiver ligado.

    Devolve (gravacao, parar, thread) para o encerramento, ou None quando desligado.
    """
    import threading

    from pmz3d import config as cfg
    from pmz3d.estereo_gravacao import GravacaoEstereo, laco

    if not cfg.ESTEREO_HABILITADO:
        return None
    gravacao = GravacaoEstereo(
        fonte, cam.gravador, limite_bytes=cfg.ESTEREO_LIMITE_PASSAGEM_MB * 1024 * 1024
    )
    gravacao.visao = visao
    parar = threading.Event()
    thread = threading.Thread(
        target=lambda: print(
            f"estéreo: {laco(gravacao, parar, cfg.ESTEREO_PERIODO_S)} erro(s) no laço",
            flush=True,
        ),
        daemon=True,
    )
    thread.start()
    print(f"estéreo: gravando de {cfg.ESTEREO_DISPOSITIVO}", flush=True)
    return gravacao, parar, thread


def principal(argv=None):
    args = monta_argumentos(argv)
    cam = TofCamera(args.range, resolve_destino(args.out), save_png=args.png)
    inicia_bateria(cam)
    inicia_sensores(cam)
    fonte, visao = monta_estereo(cam)
    estereo = inicia_estereo(cam, fonte, visao)
    Handler.cam = cam
    Handler.visao = visao
    with open(os.path.join(RAIZ, "index.html"), "rb") as f:
        Handler.pagina = f.read()

    servidor = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Pronto. Abra no navegador: http://<ip-do-raspberry>:{args.port}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass  # Ctrl+C ou SIGTERM: fecha tudo abaixo
    finally:
        servidor.server_close()
        if estereo is not None:
            gravacao, parar, thread = estereo
            parar.set()
            thread.join(timeout=5)  # a thread termina o passo atual antes de fechar o arquivo
            gravacao.fecha()
        fonte.fecha()
        cam.close()


def _encerra(_sinal, _quadro):
    raise KeyboardInterrupt  # SIGTERM segue o mesmo caminho do Ctrl+C


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _encerra)
    mp.freeze_support()
    principal()
