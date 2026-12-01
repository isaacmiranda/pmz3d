"""Saúde dos sensores: quais estão enviando dados e quais ficaram sem dados (O-5).

Só sensores declarados como esperados entram no alerta. Um sensor que nunca enviou nada
também conta como ausente, depois do prazo, porque o início do serviço é registrado.
"""


class Saude:
    def __init__(self, esperados, inicio, limite_s):
        self.esperados = list(esperados)
        self.limite_s = limite_s
        self._ultimo = {}
        self._inicio = inicio

    def marca(self, origem, ts):
        self._ultimo[origem] = ts

    def avisos(self, agora):
        out = []
        for origem in self.esperados:
            ref = self._ultimo.get(origem, self._inicio)
            parado = agora - ref
            if parado >= self.limite_s:
                if origem in self._ultimo:
                    out.append(f"sensor {origem} sem dados há {int(parado)} s")
                else:
                    out.append(f"sensor {origem} não enviou dados desde a ligação")
        return out
