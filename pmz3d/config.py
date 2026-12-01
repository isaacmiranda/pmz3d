"""Constantes do sistema.

Todo valor ajustável do PMZ3D fica aqui, com a sua unidade e o motivo.
Valores marcados como PROVISÓRIO ainda não foram calibrados com dados reais.
"""

import os

# ---------- caminhos ----------

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_VISUAL = os.path.join(RAIZ, "visual.json")            # orientação e filtro da página
CALIBRACAO = os.path.join(RAIZ, "calibracao.json")           # último resultado de calibração
CALIBRACAO_HIST = os.path.join(RAIZ, "calibracao_historico.json")  # resultados por distância

# ---------- arquivos de uma passagem ----------

ARQ_PROF = "profundidade_uint16.bin"   # quadros sequenciais, cada um h x w uint16 (mm)
ARQ_CONF = "confianca_float32.bin"     # quadros sequenciais, cada um h x w float32
ARQ_META = "metadata.json"             # manifesto da passagem (documento de ideia, 8.5)
VERSAO_SOFTWARE = "pmz3d-0.4"  # só muda quando o formato de saída muda

# ---------- disco e fila de gravação ----------

MIN_FREE_BYTES = 200 * 1024 * 1024  # não inicia/continua gravação com menos de 200 MB livres
DISK_CHECK_EVERY = 100              # confere o disco a cada N quadros gravados
QUEUE_MAX = 64                      # quadros esperando para ir ao disco

# ---------- visualização ----------

PREVIEW_FPS = 10                    # teto da pré-visualização enviada ao navegador
VIEWER_TIMEOUT = 5.0                # s sem o stream ser pedido -> para de gerar JPEG
PONTO_RAIO = 2                      # medição de ponto: mediana de (2R+1) x (2R+1) pixels
VISTA_PADRAO = {"rot": 180, "fh": False, "fv": False, "filtro": 1}  # câmera de cabeça para baixo
ROTS = (0, 90, 180, 270)
FILTROS = (1, 3, 5, 9)              # quadros da média temporal (só visualização)
HIST_MAX = max(FILTROS)

# ---------- sensor ----------

FOV_H_DEG = 62.8                    # campo de visão aproximado (documento de ideia)
FOV_V_DEG = 37.9
FPS_PRE = 30                        # taxa nominal usada para dimensionar buffers e tempos

# ---------- presença ----------

PRESENCA_DIF_MM = 300               # objeto mais perto que o piso vazio por isto conta
PRESENCA_FRAC = 0.05                # fração mínima de pixels para "objeto detectado"

# ---------- gatilho e passagem ----------

GATILHO_PASSO = 3                   # avalia presença e movimento a cada N quadros (~10 Hz)
GATILHO_DEBOUNCE = 2                # avaliações seguidas com presença para abrir a passagem
PRE_S = 1.5                         # s gravados antes do gatilho (pré-registro em RAM)
SAIDA_S = 2.0                       # s sem presença para encerrar a passagem
PASSAGEM_MAX_S = 60.0               # limite de segurança de uma passagem

# ---------- movimento dentro da passagem (PROVISÓRIO) ----------

MASCARA_QUADROS = 5                 # mediana temporal da máscara do animal (reduz ruído)
IOU_MOVIMENTO = 0.8                 # IoU entre avaliações abaixo disto conta como movimento
PARADO_APOS_S = 3.0                 # máscara estável por este tempo -> modo PARADO
PARADO_FPS = 1.0                    # taxa gravada no modo PARADO
HISTERESE_AVALIACOES = 2            # avaliações com movimento para voltar ao modo MOVIMENTO
PRE_MOV_S = 1.0                     # s de quadros descartados recuperados ao voltar a mover
M_BORDA = 4                         # margem (px) para "animal encosta na borda"

# ---------- calibração ----------

CAL_QUADROS = 30                    # quadros brutos usados na calibração (~1 s a 30 fps)
CAL_TOLERANCIA_MM = 20.0            # faixa de distância aceita para o objeto

# ---------- compactação ----------

COMPACT_BLOCO = 1 << 20             # bloco de leitura/escrita da compactação (1 MB)
