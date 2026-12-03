"""Visão ao vivo da GXIVISION para o operador: baixa resolução, sob demanda.

Economia de recursos, na mesma linha da visão da ToF:
- a câmera só é lida enquanto a página pede a imagem; sem pedidos por `ocioso_s` segundos, a
  leitura para e o dispositivo é fechado;
- o JPEG é decodificado já reduzido (1/4: cada lente em 320x180, o par em 640x180), o que custa
  bem menos que decodificar e redimensionar a resolução cheia;
- no máximo um quadro a cada `intervalo_s`, mesmo que a página peça mais vezes.

Durante uma passagem gravada, a gravação entrega os quadros (`recebe`), e a visão não abre uma
segunda leitura da câmera. A leitura compartilhada é protegida por um lock (`FonteTravada`).
"""

import threading
import time

import cv2
import numpy as np

REDUCAO = cv2.IMREAD_REDUCED_COLOR_4  # decodifica o JPEG já em 1/4 da resolução


class FonteTravada:
    """Envolve a fonte de quadros com um lock: gravação e visão não leem a câmera ao mesmo tempo."""

    def __init__(self, fonte):
        self.fonte = fonte
        self._lock = threading.Lock()

    def __call__(self):
        with self._lock:
            return self.fonte()

    def fecha(self):
        with self._lock:
            self.fonte.fecha()


class VisaoEstereo:
    def __init__(
        self,
        fonte,
        relogio=time.time,
        passagem_aberta=lambda: False,
        intervalo_s=0.2,
        ocioso_s=15.0,
        qualidade=70,
    ):
        self.fonte = fonte  # chamável -> (ts, jpg) ou None; tem fecha()
        self.relogio = relogio
        self.passagem_aberta = passagem_aberta
        self.intervalo_s = intervalo_s
        self.ocioso_s = ocioso_s
        self.qualidade = qualidade
        self._lock = threading.Lock()  # protege o último quadro pronto
        self._ultimo = None
        self._ultima_decodificacao = -1e9
        self._pedido = -1e9
        self._thread = None

    def recebe(self, ts, jpg):
        """Quadro vindo da gravação ou da leitura da visão. Decodifica no máximo a cada intervalo."""
        agora = self.relogio()
        if agora - self._ultima_decodificacao < self.intervalo_s:
            return
        self._ultima_decodificacao = agora
        pequeno = self._reduz(jpg)
        if pequeno is not None:
            with self._lock:
                self._ultimo = pequeno

    def _reduz(self, jpg):
        dados = np.frombuffer(jpg, np.uint8)
        img = cv2.imdecode(dados, REDUCAO)
        if img is None:
            return None
        ok, saida = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, self.qualidade])
        return saida.tobytes() if ok else None

    def jpeg(self):
        """Último quadro reduzido, ou None. Pedir a imagem liga a leitura se ela estiver parada."""
        self._pedido = self.relogio()
        self._garante_leitura()
        with self._lock:
            return self._ultimo

    def _garante_leitura(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._laco, daemon=True)
        self._thread.start()

    def _laco(self):
        while self.relogio() - self._pedido < self.ocioso_s:
            if self.passagem_aberta():
                # a gravação está lendo a câmera; a visão só espera
                time.sleep(self.intervalo_s)
                continue
            item = self.fonte()
            if item is not None:
                self.recebe(*item)
            else:
                time.sleep(self.intervalo_s)
        if not self.passagem_aberta():
            self.fonte.fecha()  # ociosa: libera a câmera
