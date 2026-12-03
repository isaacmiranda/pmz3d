"""Liga a gravação estéreo ao ciclo de vida das passagens.

Enquanto houver uma passagem no gravador, cada quadro da fonte estéreo vai para o
`estereo.bin` dentro da pasta dessa passagem. Ao fechar a passagem, o arquivo é fechado e o
índice gravado. Sem passagem, os quadros são descartados (a câmera continua lendo).

`fonte()` devolve (instante, bytes JPEG) ou None. A fonte real (`FonteJpegBruto`) depende de
confirmar na câmera que o OpenCV entrega o JPEG sem recodificar; ver docs/hardware.md.
"""

from .estereo_arquivo import TAM_CABECALHO, EscritorEstereo


class GravacaoEstereo:
    def __init__(self, fonte, gravador, limite_bytes=None):
        self.fonte = fonte
        self.gravador = gravador
        self.limite_bytes = limite_bytes  # orçamento por passagem; None = sem limite
        self._rec = None
        self._escritor = None
        self.quadros = 0  # quadros gravados na passagem atual
        self.cortados = 0  # quadros descartados por estourar o orçamento da passagem atual
        self.visao = None  # VisaoEstereo: recebe os quadros lidos, sem uma segunda leitura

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
            self.cortados = 0
        item = self.fonte()
        if item is not None:
            ts, jpg = item
            if self.visao is not None:
                self.visao.recebe(ts, jpg)
            if self._estoura(len(jpg)):
                self.cortados += 1
                rec["estereo_cortados"] = self.cortados
                return
            self._escritor.escreve(ts, jpg)
            self.quadros += 1
            rec["estereo_quadros"] = self.quadros  # o manifesto da passagem registra a contagem

    def _estoura(self, tam_jpeg):
        if self.limite_bytes is None:
            return False
        return self._escritor.bytes_gravados + TAM_CABECALHO + tam_jpeg > self.limite_bytes

    def _fecha_atual(self):
        if self._escritor is not None:
            self._escritor.fecha()
        self._escritor = None
        self._rec = None

    def fecha(self):
        self._fecha_atual()


SOI = b"\xff\xd8"  # início de imagem JPEG
EOI = b"\xff\xd9"  # fim de imagem JPEG


class FonteJpegBruto:
    """Lê o JPEG bruto da GXIVISION (CAP_PROP_CONVERT_RGB=0). Verificado no Pi: 0 rejeitados em 90 quadros.

    Só entrega quadros que começam com SOI e terminam com EOI. Se o backend recodificar ou
    devolver pixels crus, os quadros são recusados e contados em `rejeitados`: isso indica
    que a leitura precisa mudar (leitura direta do V4L2, ou recodificar a 95).
    """

    def __init__(self, captura, relogio):
        self.captura = captura
        self.relogio = relogio
        self.rejeitados = 0

    def __call__(self):
        ok, dados = self.captura.read()
        if not ok or dados is None:
            return None
        bruto = dados.tobytes() if hasattr(dados, "tobytes") else bytes(dados)
        if not (bruto.startswith(SOI) and bruto.endswith(EOI)):
            self.rejeitados += 1
            return None
        return self.relogio(), bruto


class FonteReconectavel:
    """Lê o JPEG bruto e reabre a câmera quando ela cai ou ainda não está presente.

    Após `falhas_ate_reabrir` leituras sem quadro seguidas, fecha e tenta abrir de novo, esperando
    `espera_s` entre as tentativas. Quadros que não são JPEG completo contam em `rejeitados` e não
    derrubam a captura. `reconexoes` conta quantas vezes a câmera foi reaberta com sucesso depois
    da primeira abertura.
    """

    def __init__(
        self,
        dispositivo,
        relogio,
        abre=None,
        falhas_ate_reabrir=30,
        espera_s=2.0,
        log=print,
    ):
        self.dispositivo = dispositivo
        self.relogio = relogio
        self.abre = abre or abre_captura_v4l2
        self.falhas_ate_reabrir = falhas_ate_reabrir
        self.espera_s = espera_s
        self.log = log
        self.captura = None
        self.rejeitados = 0
        self.reconexoes = 0
        self._aberturas = 0
        self._falhas = 0
        self._proxima_tentativa = 0.0

    def _garante_aberta(self):
        if self.captura is not None:
            return True
        agora = self.relogio()
        if agora < self._proxima_tentativa:
            return False
        try:
            self.captura = self.abre(self.dispositivo)
        except OSError as erro:
            self._proxima_tentativa = agora + self.espera_s
            self.log(f"estéreo: {erro}; nova tentativa em {self.espera_s:.0f} s")
            return False
        if self._aberturas > 0:
            self.reconexoes += 1
            self.log(f"estéreo: câmera reconectada ({self.reconexoes})")
        self._aberturas += 1
        self._falhas = 0
        return True

    def _fecha(self):
        try:
            self.captura.release()
        except Exception:  # noqa: BLE001 - a câmera pode já ter sumido do sistema
            pass
        self.captura = None
        self._proxima_tentativa = self.relogio() + self.espera_s

    def fecha(self):
        if self.captura is not None:
            try:
                self.captura.release()
            except Exception:  # noqa: BLE001 - a câmera pode já ter sumido do sistema
                pass
            self.captura = None

    def __call__(self):
        if not self._garante_aberta():
            return None
        ok, dados = self.captura.read()
        if not ok or dados is None:
            self._falhas += 1
            if self._falhas >= self.falhas_ate_reabrir:
                self.log("estéreo: sem quadros; fechando e reabrindo a câmera")
                self._fecha()
            return None
        self._falhas = 0
        bruto = dados.tobytes() if hasattr(dados, "tobytes") else bytes(dados)
        if not (bruto.startswith(SOI) and bruto.endswith(EOI)):
            self.rejeitados += 1
            return None
        return self.relogio(), bruto


def abre_captura_v4l2(dispositivo):
    """Abre a GXIVISION pelo V4L2 pedindo o JPEG sem recodificar. Só no Raspberry, com a câmera.

    Testado no Pi: sem MJPG e 2560x720 o backend entrega pixels crus (480x640x2), não JPEG.
    """
    import cv2

    from pmz3d import config as cfg

    captura = cv2.VideoCapture(dispositivo, cv2.CAP_V4L2)
    captura.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    captura.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.ESTEREO_LARGURA)
    captura.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.ESTEREO_ALTURA)
    captura.set(cv2.CAP_PROP_CONVERT_RGB, 0)
    if not captura.isOpened():
        raise OSError(f"não abriu a câmera estéreo em {dispositivo}")
    return captura


def laco(gravacao, parar, periodo_s):
    """Chama `gravacao.passo()` até o evento `parar`. Erros de um quadro não derrubam o laço.

    Devolve quantos erros ocorreram (para o log).
    """
    erros = 0
    while not parar.is_set():
        try:
            gravacao.passo()
        except Exception:  # noqa: BLE001 - o laço não pode morrer por um quadro ruim
            erros += 1
        parar.wait(periodo_s)
    return erros
