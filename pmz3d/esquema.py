"""Registro de passagem para integração (P-7): converte o manifesto no formato do esquema JSON.

Esquema em docs/api_passagem.schema.json. Campos sem medida ainda (peso até a pesagem ser
associada, confiança) saem como null. `valida` confere obrigatórios, tipos, enums e faixas
sem depender do pacote jsonschema.
"""

import json
import os

from . import manifesto

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCHEMA = os.path.join(RAIZ, "docs", "api_passagem.schema.json")
ORIGENS = {
    "MANUAL",
    "FOTO",
    "GATILHO_PRESENCA",
    "CICLO_RADAR_LIDAR",
    "CICLO_RFID",
}


def registro_api(nome, meta):
    ev = meta.get("evento", {})
    ciclo = meta.get("ciclo") or {}
    fila = bool(ciclo.get("fila"))
    origem = ciclo.get("origem_gatilho_ciclo") or ev.get("origem_gatilho")
    if origem not in ORIGENS:
        origem = "MANUAL"
    id_animal = ev.get("id_animal", "UNKNOWN")
    return {
        "id": nome,
        "id_animal": id_animal,
        "identificacao": ciclo.get("identificacao")
        or ("RFID" if id_animal != "UNKNOWN" else "NENHUMA"),
        "inicio": ev.get("inicio"),
        "peso_kg": (meta.get("associacao_peso") or {}).get("peso_kg"),
        "confianca": None,  # indicador de confiança ainda não medido (pendência 3)
        "associacao": (meta.get("associacao_peso") or {}).get("metodo"),
        "fila": fila,
        "origem_gatilho": origem,
    }


def lista(raiz):
    """Registros de todas as passagens sob `raiz`, da mais antiga para a mais nova."""
    saida = []
    for dirpath, dirnames, _ in os.walk(raiz):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        if os.path.exists(os.path.join(dirpath, manifesto.ARQ_META)):
            nome = os.path.relpath(dirpath, raiz)
            saida.append(registro_api(nome, manifesto.ler_meta(dirpath)))
    return sorted(saida, key=lambda r: r["inicio"] or "")


def carrega_schema(caminho=SCHEMA):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def valida(registro, schema):
    """Lista de erros (vazia quando o registro segue o esquema)."""
    erros = []
    for campo in schema.get("required", []):
        if campo not in registro:
            erros.append(f"faltando: {campo}")
    tipos = {"string": str, "boolean": bool, "number": (int, float), "null": type(None)}
    for campo, regra in schema.get("properties", {}).items():
        if campo not in registro:
            continue
        valor = registro[campo]
        permitidos = regra.get("type")
        if permitidos is not None:
            if isinstance(permitidos, str):
                permitidos = [permitidos]
            ok = any(
                isinstance(valor, tipos[t]) and not (t == "number" and isinstance(valor, bool))
                for t in permitidos
            )
            if not ok:
                erros.append(f"{campo}: tipo inválido")
                continue
        if "enum" in regra and valor not in regra["enum"]:
            erros.append(f"{campo}: valor fora do enum")
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            if "minimum" in regra and valor < regra["minimum"]:
                erros.append(f"{campo}: abaixo do mínimo")
            if "maximum" in regra and valor > regra["maximum"]:
                erros.append(f"{campo}: acima do máximo")
    if schema.get("additionalProperties") is False:
        extra = set(registro) - set(schema.get("properties", {}))
        for campo in sorted(extra):
            erros.append(f"campo não previsto: {campo}")
    return erros
