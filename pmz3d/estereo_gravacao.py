"""Liga a gravação estéreo ao ciclo de vida das passagens.

Enquanto houver uma passagem no gravador, cada quadro da fonte estéreo vai para o
`estereo.bin` dentro da pasta dessa passagem. Ao fechar a passagem, o arquivo é fechado e o
índice gravado. Sem passagem, os quadros são descartados (a câmera continua lendo).

`fonte()` devolve (instante, bytes JPEG) ou None. A fonte real (`FonteJpegBruto`) depende de
confirmar na câmera que o OpenCV entrega o JPEG sem recodificar; ver docs/hardware.md.
"""

from .estereo_arquivo import EscritorEstereo


class GravacaoEstereo:
    def __init__(self, fonte, gravador):
        self.fonte = fonte
        self.gravador = gravador
        self._rec = None
        self._escritor = None
        self.quadros = 0  # quadros gravados na passagem atual

    def passo(self):
        """Um ciclo: atualiza a passagem atual e grava o quadro disponível, se houver."""
        rec, _ = self.gravador.atual()
        if rec is None:
            self._fecha_atual()
            return
        if rec is not self._rec:
            self._fecha_atual()
            self._escritor = EscritorEstereo(rec["dir"])
            self._rec = rec
            self.quadros = 0
        item = self.fonte()
        if item is not None:
            ts, jpg = item
            self._escritor.escreve(ts, jpg)
            self.quadros += 1
            rec["estereo_quadros"] = self.quadros  # o manifesto da passagem registra a contagem

    def _fecha_atual(self):
        if self._escritor is not None:
            self._escritor.fecha()
        self._escritor = None
        self._rec = None

    def fecha(self):
        self._fecha_atual()


class FonteJpegBruto:
    """Lê o JPEG bruto da GXIVISION (CAP_PROP_CONVERT_RGB=0). NÃO VERIFICADO com a câmera.

    Se o backend V4L2 não entregar o JPEG bruto com essa flag, esta classe precisa ser trocada
    por leitura direta do dispositivo (V4L2), ou a gravação passa a recodificar a 95.
    """

    def __init__(self, captura, relogio):
        self.captura = captura
        self.relogio = relogio

    def __call__(self):
        ok, dados = self.captura.read()
        if not ok or dados is None:
            return None
        return self.relogio(), bytes(dados)
