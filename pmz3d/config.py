"""Constantes do sistema.

Todo valor ajustável do PMZ3D fica aqui, com a sua unidade e o motivo.
Valores marcados como PROVISÓRIO ainda não foram calibrados com dados reais.
"""

import os

# ---------- caminhos ----------

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_VISUAL = os.path.join(RAIZ, "visual.json")  # orientação e filtro da página
CALIBRACAO = os.path.join(RAIZ, "calibracao.json")  # último resultado de calibração
CALIBRACAO_HIST = os.path.join(RAIZ, "calibracao_historico.json")  # resultados por distância

# ---------- arquivos de uma passagem ----------

ARQ_PROF = "profundidade_uint16.bin"  # quadros sequenciais, cada um h x w uint16 (mm)
ARQ_CONF = "confianca_float32.bin"  # quadros sequenciais, cada um h x w float32
ARQ_META = "metadata.json"  # manifesto da passagem (documento de ideia, 8.5)
VERSAO_SOFTWARE = "pmz3d-0.4"  # só muda quando o formato de saída muda

# ---------- disco e fila de gravação ----------

MIN_FREE_BYTES = 200 * 1024 * 1024  # não inicia/continua gravação com menos de 200 MB livres
DISK_CHECK_EVERY = 100  # confere o disco a cada N quadros gravados
QUEUE_MAX = 64  # quadros esperando para ir ao disco

# ---------- visualização ----------

PREVIEW_FPS = 10  # teto da pré-visualização enviada ao navegador
VIEWER_TIMEOUT = 5.0  # s sem o stream ser pedido -> para de gerar JPEG
PONTO_RAIO = 2  # medição de ponto: mediana de (2R+1) x (2R+1) pixels
VISTA_PADRAO = {"rot": 180, "fh": False, "fv": False, "filtro": 1}  # câmera de cabeça para baixo
ROTS = (0, 90, 180, 270)
FILTROS = (1, 3, 5, 9)  # quadros da média temporal (só visualização)
HIST_MAX = max(FILTROS)

# ---------- sensor ----------

FOV_H_DEG = 62.8  # campo de visão aproximado (documento de ideia)
FOV_V_DEG = 37.9
FPS_PRE = 30  # taxa nominal usada para dimensionar buffers e tempos

# ---------- presença ----------

PRESENCA_DIF_MM = 300  # objeto mais perto que o piso vazio por isto conta
PRESENCA_FRAC = 0.05  # fração mínima de pixels para "objeto detectado"

# ---------- gatilho e passagem ----------

GATILHO_PASSO = 3  # avalia presença e movimento a cada N quadros (~10 Hz)
GATILHO_DEBOUNCE = 2  # avaliações seguidas com presença para abrir a passagem
PRE_S = 1.5  # s gravados antes do gatilho (pré-registro em RAM)
SAIDA_S = 2.0  # s sem presença para encerrar a passagem
PASSAGEM_MAX_S = 60.0  # limite de segurança de uma passagem

# ---------- movimento dentro da passagem (PROVISÓRIO) ----------

MASCARA_QUADROS = 5  # mediana temporal da máscara do animal (reduz ruído)
IOU_MOVIMENTO = 0.8  # IoU entre avaliações abaixo disto conta como movimento
PARADO_APOS_S = 3.0  # máscara estável por este tempo -> modo PARADO
PARADO_FPS = 1.0  # taxa gravada no modo PARADO
HISTERESE_AVALIACOES = 2  # avaliações com movimento para voltar ao modo MOVIMENTO
PRE_MOV_S = 1.0  # s de quadros descartados recuperados ao voltar a mover
M_BORDA = 4  # margem (px) para "animal encosta na borda"

# ---------- calibração ----------

CAL_QUADROS = 30  # quadros brutos usados na calibração (~1 s a 30 fps)
CAL_TOLERANCIA_MM = 20.0  # faixa de distância aceita para o objeto

# ---------- operação ----------

TAXA_GRAVACAO_BPS = 7.8e6  # bytes/s de gravação contínua a 30 fps (medido: ~259 kB/quadro)
ALERTA_DISCO_PCT = 15.0  # alerta quando o espaço livre cai abaixo disto (%)
ALERTA_TEMP_C = 75.0  # alerta de temperatura da CPU (°C)
CAMERA_SEM_QUADRO_S = 3.0  # sem quadro há mais que isto: câmera parada

# ---------- compactação ----------

COMPACT_BLOCO = 1 << 20  # bloco de leitura/escrita da compactação (1 MB)

# ---------- ciclo do lote (documento de ideia, 8.1A; valores PROPOSTOS) ----------

T_INATIVO_S = 120.0  # s sem atividade (radar/LiDAR/RFID) para entrar em ECONOMIA LEVE
DEBOUNCE_EPC_S = 4.0  # o mesmo EPC não abre nova passagem dentro desta janela (3–5 s)

# ---------- energia (documento de ideia, 8.7; valores PROPOSTOS) ----------

BATERIA_CORTE_V = 10.8  # abaixo disto por tempo prolongado: suspende capturas e desliga
BATERIA_CORTE_S = 60.0  # tempo abaixo do corte antes de agir (evita desligar por pico)

# ---------- pesagem manual (documento de ideia, 8.4; formato PROPOSTO) ----------

PESAGEM_JANELA_S = 24 * 3600.0  # diferença máxima passagem x pesagem (aberto: mesmo dia)
SAIDA_CICLO_S = 5.0  # s sem alvo nem leitura para considerar que o animal saiu (decidido: 5 s)

# ---------- armazenamento e antena (decisões do usuário, 2026-12-01) ----------

DESTINO_SSD_SUBPASTA = "tof_capturas"  # pasta criada dentro do SSD montado
RFID_ANTENA_GANHO_DBI = 5.0  # ganho da antena do FM-503 (dBi), decidido pelo usuário

# ---------- gravação estéreo (GXIVISION) ----------

# grava o par estéreo nas passagens; desligado até validar o JPEG bruto (docs/estereo.md)
ESTEREO_HABILITADO = False
# caminho estável por nome (o número /dev/videoN muda quando a câmera reconecta)
ESTEREO_DISPOSITIVO = "/dev/v4l/by-id/usb-VNV_USB_Camera-video-index0"
ESTEREO_PERIODO_S = 1.0 / 30  # período de leitura da fonte (30 fps)
# exposição e ganho manuais (opcional). PADRÃO = automática (None): com 400/95 a câmera ficou quase preta
# em teste limpo, e a automática, embora caia para ~15 fps, dá imagem usável. Não ligar sem testar a luz.
ESTEREO_EXPOSICAO = None
ESTEREO_GANHO = 34
# orçamento por passagem, decidido 2026-12-02; quadros além disso são cortados
ESTEREO_LIMITE_PASSAGEM_MB = 300

# ---------- LiDAR TOFSense (protocolo do pacote Waveshare TOF_Laser_Range_Sensor_demo) ----------

LIDAR_BAUD = 921600  # UART do exemplo de Raspberry Pi
LIDAR_PISO_MM = 3300  # distância esperada até o piso (montagem a 3,30 m, decidido)
LIDAR_TOLERANCIA_MM = 150  # PROPOSTO: menos que isto do piso conta como piso visível

# ---------- bateria por ADC (ADS1115 via I2C; decisão: sem Arduino no M1) ----------

BATERIA_ADC_HABILITADA = False  # ligar só quando o divisor resistivo estiver montado
BATERIA_DIVISOR = 4.0  # PROPOSTO: tensão da bateria / tensão no ADC (ex.: 30 kΩ + 10 kΩ)
ADS1115_ENDERECO = 0x48  # endereço I2C padrão (ADDR ao GND)
GXIVISION_BASELINE_MM = 160  # linha de base da estéreo (decisão do usuário, 2026-12-01)
BATERIA_DESLIGA_SO = (
    False  # ao cortar por bateria baixa, também desliga o Raspberry (8.7); decidir antes de ligar
)
BATERIA_INTERVALO_S = 5.0  # período de leitura da bateria

# ---------- radar HLK-LD2450 (protocolo da documentação do fabricante; ver pmz3d/radar.py) ----------

RADAR_BAUD = 256000  # padrão do LD2450 (a biblioteca csRon usa o mesmo valor)
RADAR_ALCANCE_MM = 8000  # alcance de detecção do sensor (especificação)
RADAR_CORREDOR_MEIA_LARGURA_MM = 1000  # PROPOSTO: alvo com |x| acima disto fica fora do corredor

# ---------- leitor RFID FM-50x (protocolo ASCII; ver pmz3d/fm50x.py) ----------

RFID_REGIAO = (
    "US"  # 915–928 MHz, como no projeto (código 01 do leitor; a biblioteca usa EU por padrão)
)
RFID_BAUD = 115200  # recomendado pelo datasheet; a biblioteca detecta o baud atual do leitor
RFID_POTENCIA_DBM = 25  # PROPOSTO: potência de partida; confirmar com o limite de EIRP da Anatel

# ---------- sensores no servidor (integração; desligada até os sensores estarem no Pi) ----------

SENSORES_HABILITADOS = False  # liga o ciclo do lote alimentado por radar, LiDAR e RFID
SENSOR_PORTA_LIDAR = "/dev/ttyS0"  # PROPOSTO: UART do Pi (confirmar na montagem)
SENSOR_PORTA_RADAR = "/dev/ttyUSB0"  # PROPOSTO: adaptador USB-TTL do radar
SENSOR_PORTA_RFID = "/dev/ttyACM0"  # PROPOSTO: leitor FM-503 (padrão da biblioteca)
RFID_ANTENA = {"ganho_dbi": RFID_ANTENA_GANHO_DBI}

# ---------- estéreo GXIVISION (USB, 2560x720, duas lentes lado a lado) ----------

ESTEREO_LARGURA = 2560
ESTEREO_ALTURA = 720
ESTEREO_FPS = 30
ESTEREO_DEFASAGEM_MAX_MS = 20.0  # A-7: defasagem máxima para parear os quadros das duas lentes

# ---------- saúde dos sensores ----------

SENSOR_SEM_DADOS_S = 10.0  # alerta quando um sensor ligado fica este tempo sem enviar dados
ESTEREO_ARQ = "estereo.bin"  # quadros estéreo de uma passagem: registros JPEG com cabeçalho
ESTEREO_INDICE = "estereo_indice.json"  # posições, instantes e tamanhos (pode ser refeito do .bin)
TABULEIRO_CANTOS = (9, 6)  # cantos internos do tabuleiro de calibração GXIVISION (medido)
PESAGEM_ARQUIVO = os.path.join(
    RAIZ, "pesagens.csv"
)  # CSV da pesagem manual (dado de entrada, não alterado)
