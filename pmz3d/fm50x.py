"""Leitor UHF Fonkan FM-50x (FM-503): protocolo ASCII sobre UART.

Fonte: biblioteca CircularLuxury/fonkanFM50x (engenharia reversa, testada no FM-507; o
manual indica que o FM-503 é eletricamente igual). Regras do protocolo:
- comando: LF, texto, CR (o leitor só responde a isto);
- resposta: LF, letra do comando, dados, CR LF;
- "X" = comando não reconhecido; "E", "0", "3", "4", "B", "F" após a letra = erro de leitura.
Não há RSSI no protocolo: o filtro por RSSI do requisito RF-06 não é possível com este leitor.

O leitor não liga sem antena declarada (rfid.exige_antena). Porta serial injetável.
"""

from .ciclo import LEITURA, Evento
from .config import RFID_POTENCIA_DBM, RFID_REGIAO
from .rfid import exige_antena

REGIOES = {"US": 1, "TW": 2, "CN": 3, "CN2": 4, "EU": 5, "JP": 6, "KR": 7, "VN": 8}
BAUDS = {4800: 0, 9600: 1, 14400: 2, 19200: 3, 38400: 4, 57600: 5, 115200: 6, 230400: 7}
POTENCIA_MIN, POTENCIA_MAX = -2, 25


class ErroLeitor(RuntimeError):
    pass


def crc16_genibus(dados: bytes) -> int:
    """CRC-16/GENIBUS (poly 0x1021, init 0xFFFF, xorout 0xFFFF). Vetor: '123456789' -> 0xD64E."""
    crc = 0xFFFF
    for b in dados:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc ^ 0xFFFF


def interpreta_epc(dados_hex: str) -> str:
    """PC + EPC + CRC16 (hex) -> EPC (hex). Confere o CRC; o tamanho vem do campo PC."""
    if len(dados_hex) < 8:
        raise ErroLeitor("resposta de EPC curta demais")
    pc = bytes.fromhex(dados_hex[0:4])
    palavras = (int.from_bytes(pc, "big") >> 11) & 0x1F
    fim_epc = 4 + palavras * 4
    if len(dados_hex) != fim_epc + 4:
        raise ErroLeitor("tamanho do EPC não confere com o campo PC")
    epc = dados_hex[4:fim_epc]
    crc_lido = dados_hex[fim_epc:]
    crc_calc = format(crc16_genibus(bytes.fromhex(dados_hex[:fim_epc])), "04X")
    if crc_lido.upper() != crc_calc:
        raise ErroLeitor(f"CRC inválido: lido {crc_lido}, calculado {crc_calc}")
    return epc.upper()


def monta_comando(texto: str) -> bytes:
    return b"\n" + texto.encode("ascii") + b"\r"


class FM50x:
    def __init__(self, porta, antena, regiao=RFID_REGIAO, potencia_dbm=RFID_POTENCIA_DBM):
        exige_antena(antena)  # sem antena declarada, o leitor não é usado
        self.porta = porta
        self.antena = antena
        self.regiao = regiao
        self.potencia_dbm = potencia_dbm

    # ---------- transporte ----------

    def _envia(self, texto):
        self.porta.write(monta_comando(texto))

    def _le_resposta(self):
        """Lê até o LF e depois até o CR LF. Devolve o texto sem o LF e sem o CR LF."""
        while True:
            b = self.porta.read(1)
            if not b:
                raise ErroLeitor("sem resposta do leitor")
            if b == b"\n":
                break
        corpo = b""
        while True:
            b = self.porta.read(1)
            if not b:
                raise ErroLeitor("resposta incompleta")
            corpo += b
            if corpo.endswith(b"\r\n"):
                return corpo[:-2].decode("ascii", errors="replace")

    def comando(self, texto):
        """Envia e confere a letra de resposta. Devolve o que vem depois da letra."""
        self._envia(texto)
        resp = self._le_resposta()
        if resp == "X":
            raise ErroLeitor(f"comando não reconhecido: {texto}")
        if not resp or resp[0] != texto[0]:
            raise ErroLeitor(f"resposta inesperada para {texto}: {resp!r}")
        return resp[1:]

    # ---------- identificação e configuração ----------

    def versao(self):
        return self.comando("V")

    def id_leitor(self):
        return self.comando("S")

    def le_potencia(self):
        return int(self.comando("N0,00"), 16)

    def define_potencia(self, dbm):
        if not POTENCIA_MIN <= dbm <= POTENCIA_MAX:
            raise ValueError(f"potência fora de {POTENCIA_MIN} a {POTENCIA_MAX} dBm")
        self.comando(f"N1,{dbm:02X}")

    def define_regiao(self, regiao):
        if regiao not in REGIOES:
            raise ValueError(f"região desconhecida: {regiao}")
        self.comando(f"N5,{REGIOES[regiao]:02d}")

    def define_baud(self, baud):
        if baud not in BAUDS:
            raise ValueError(f"baud sem suporte: {baud}")
        self.comando(f"NA,{BAUDS[baud]:02d}")

    def configura(self):
        """Região e potência do projeto. Chamar depois de abrir a porta no baud certo."""
        self.define_regiao(self.regiao)
        self.define_potencia(self.potencia_dbm)

    # ---------- leitura de tags ----------

    def le_epc(self):
        """Uma leitura: EPC (hex) ou None se nenhuma tag está no campo."""
        dados = self.comando("Q")
        if dados == "":
            return None
        return interpreta_epc(dados)

    def le_varios(self):
        """Leitura multi-tag (comando U): lista de EPCs lidos nesta rodada."""
        self._envia("U")
        epcs = []
        while True:
            resp = self._le_resposta()
            if resp == "U" or resp == "":
                break
            if resp[0] != "U":
                raise ErroLeitor(f"resposta inesperada na leitura múltipla: {resp!r}")
            epcs.append(interpreta_epc(resp[1:]))
        return epcs


class MapeadorRFID:
    """Cada EPC lido vira um evento LEITURA do ciclo do lote."""

    def processa(self, ts, epcs):
        return [Evento(ts=ts, tipo=LEITURA, epc=e) for e in epcs]
