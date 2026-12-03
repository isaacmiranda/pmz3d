"""Leitor RFID (FM-503): trava de segurança antes de qualquer comando.

Documento de ideia, seção 10 e S-1: o leitor UHF nunca deve ser ligado sem antena.
Esta camada não conversa com o hardware (o protocolo ainda é Q1 do ideia.md); ela só
impede que o driver seja iniciado sem a antena declarada na configuração.
"""


class AntenaNaoConfigurada(RuntimeError):
    pass


def exige_antena(antena):
    """Valida a descrição da antena. `antena` é um dict com `ganho_dbi` (número > 0)."""
    if not isinstance(antena, dict):
        raise AntenaNaoConfigurada("antena não declarada: o leitor não pode ser ligado sem antena")
    ganho = antena.get("ganho_dbi")
    if not isinstance(ganho, (int, float)) or isinstance(ganho, bool) or ganho <= 0:
        raise AntenaNaoConfigurada("ganho da antena ausente ou inválido em `ganho_dbi`")
    return ganho


class LeitorRFID:
    """Esqueleto do driver. `iniciar()` recusa a operação sem antena; a comunicação entra depois."""

    def __init__(self, porta, antena=None, baud=115200):
        self.porta = porta
        self.baud = baud
        self.ganho_dbi = exige_antena(antena)  # falha já na construção
        self.ligado = False

    def iniciar(self):
        self.ligado = True
        return self

    def parar(self):
        self.ligado = False
