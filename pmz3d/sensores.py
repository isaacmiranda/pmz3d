"""Sensores -> ciclo do lote: radar, LiDAR e RFID alimentam o ControladorLote.

Arquitetura: cada sensor tem uma thread leitora que só lê a porta e decodifica, e coloca os
resultados numa fila. Uma única thread consumidora aplica tudo em ordem de tempo no ciclo,
e avança o tempo (tick) quando a fila fica vazia. Assim o ciclo nunca é mexido por duas
threads ao mesmo tempo.

`Sensores` é a parte pura (testável); `ServicoSensores` adiciona as threads.
"""

import queue
import threading
import time

from .fm50x import MapeadorRFID
from .lidar import LidarTOFSense, MapeadorLidar
from .radar import MapeadorRadar

ATRASO_LEITURA_S = 0.01  # pausa quando a porta não tem bytes
TICK_S = 0.5  # período do tick quando não há leituras


class Sensores:
    """Traduz leituras de cada sensor em eventos do controlador do lote."""

    def __init__(self, controlador, saude=None):
        self.controlador = controlador
        self.saude = saude  # pmz3d.saude.Saude: marca quando cada sensor respondeu
        self._lidar = MapeadorLidar()
        self._radar = MapeadorRadar()
        self._rfid = MapeadorRFID()

    def aplica(self, ts, origem, dados):
        if self.saude is not None:
            self.saude.marca(origem, ts)
        if origem == "lidar":
            eventos = self._lidar.processa(ts, dados)
        elif origem == "radar":
            eventos = self._radar.processa(ts, dados)
        elif origem == "rfid":
            eventos = self._rfid.processa(ts, dados)
        else:
            raise ValueError(f"origem desconhecida: {origem}")
        self.controlador.tick(ts)
        for ev in eventos:
            self.controlador.processa(ev)
        return eventos


class ServicoSensores:
    """Threads leitoras + consumidora. `leitores`: {nome: função que devolve lista de (ts, dados)}."""

    def __init__(self, sensores, leitores):
        self.sensores = sensores
        self.leitores = leitores
        self.fila = queue.Queue()
        self._parar = threading.Event()
        self._threads = []

    def _laço_leitor(self, origem, leitor):
        while not self._parar.is_set():
            itens = leitor()
            if not itens:
                self._parar.wait(ATRASO_LEITURA_S)
                continue
            for ts, dados in itens:
                self.fila.put((ts, origem, dados))

    def _laço_consumidor(self):
        while not self._parar.is_set():
            try:
                ts, origem, dados = self.fila.get(timeout=TICK_S)
            except queue.Empty:
                self.sensores.controlador.tick(time.time())
                continue
            self.sensores.aplica(ts, origem, dados)

    def inicia(self):
        for origem, leitor in self.leitores.items():
            t = threading.Thread(target=self._laço_leitor, args=(origem, leitor), daemon=True)
            t.start()
            self._threads.append(t)
        c = threading.Thread(target=self._laço_consumidor, daemon=True)
        c.start()
        self._threads.append(c)

    def para(self):
        self._parar.set()
        for t in self._threads:
            t.join(timeout=2)
        self.sensores.controlador.encerra()


def leitor_lidar(lidar):
    """Leitor para ServicoSensores a partir de um LidarTOFSense (lê o que há na porta)."""
    agora = time.time()
    return [(agora, q) for q in lidar.le_quadros(64)]


def leitor_radar(radar):
    agora = time.time()
    return [(agora, alvos) for alvos in radar.le_relatorios(256)]


def leitor_rfid(leitor):
    """Leitura multi-tag do FM-50x. Ciclo de 0,1 s; a parada é tratada pelo ServicoSensores."""
    agora = time.time()
    try:
        epcs = leitor.le_varios()
    except Exception:  # erro de leitura do leitor: não derruba o serviço
        return []
    # o leitor respondeu mesmo sem tags: isso conta como "sensor vivo"
    return [(agora, epcs)]


def abre_portas(config_mod):
    """Abre as três portas seriais (só no Raspberry, com pyserial). Devolve os objetos de leitura."""
    import serial  # noqa: F401  (ausente fora do Pi: o chamador trata)

    from .fm50x import FM50x
    from .radar import RadarLD2450

    lidar = LidarTOFSense.abre(config_mod.SENSOR_PORTA_LIDAR, config_mod.LIDAR_BAUD)
    radar = RadarLD2450(
        serial.Serial(config_mod.SENSOR_PORTA_RADAR, config_mod.RADAR_BAUD, timeout=0.05)
    )
    rfid = FM50x(
        serial.Serial(config_mod.SENSOR_PORTA_RFID, config_mod.RFID_BAUD, timeout=0.1),
        config_mod.RFID_ANTENA,
    )
    rfid.configura()
    return lidar, radar, rfid
