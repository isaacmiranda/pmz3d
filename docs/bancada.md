# Roteiro de bancada: sensores (quando estiverem conectados)

Objetivo: confirmar porta, baud e formato de cada sensor, e medir os valores que hoje são
propostas. Nada aqui liga o servidor: use `tools/sondagem.py` sensor por sensor. Com
`SENSORES_HABILITADOS = False` (padrão), o servidor não abre as portas.

Antes de começar: confirme o cabeamento com o sensor desligado da energia, e confira as portas
com `ls /dev/ttyS0 /dev/ttyUSB* /dev/ttyACM*` depois de conectar.

## 1. LiDAR TOFSense (UART, 921600 baud)

```bash
python3 tools/sondagem.py lidar /dev/ttyS0 --segundos 15
```

- Aponte para o piso a 3,30 m. Esperado: distância perto de 3300 mm, válido=True, classe **piso**.
- Coloque um objeto plano (ex.: caixa) entre o sensor e o piso. Esperado: classe **animal**,
  distância menor que a do piso.
- **Medir:** a distância real do piso (se não for 3300 mm, ajustar `LIDAR_PISO_MM`) e a
  variação normal do piso (para escolher `LIDAR_TOLERANCIA_MM`, hoje 150 mm).
- Se "descartadas pela soma" for alto, a porta ou o baud estão errados.

## 2. Radar HLK-LD2450 (UART, 256000 baud)

```bash
python3 tools/sondagem.py radar /dev/ttyUSB0 --segundos 15
```

- Posicione um objeto à frente do sensor, a uns 2 m, na linha central. Esperado: alvo com **y
  positivo** e x perto de zero, marcado como **[no corredor]**.
- **Confirmar o sinal:** se o y sair negativo para um alvo à frente, a convenção de sinal do
  `pmz3d/radar.py` está invertida (ver `docs/hardware.md`). Corrigir antes de usar.
- Ande de lado: x deve mudar de sinal. Anote o alcance útil com um objeto de referência.
- **Medir:** o alcance real (a especificação é 8 m) e o que é detectado fora do corredor
  (curral vizinho). Isso define `RADAR_CORREDOR_MEIA_LARGURA_MM` e a validação R-4.

## 3. Leitor RFID FM-503 (ASCII, 115200 baud)

```bash
python3 tools/sondagem.py rfid /dev/ttyACM0 --segundos 20 --configura
```

- A primeira linha mostra a versão e o id do leitor. Se der erro de resposta, testar o baud
  38400 (padrão de fábrica) — a biblioteca de referência faz essa detecção automaticamente.
- `--configura` aplica a região US (915–928 MHz) e a potência de `RFID_POTENCIA_DBM`.
- Aproxime um brinco UHF da antena. Esperado: a tag aparece uma vez na lista.
- **Medir:** a distância de leitura com a antena de 5 dBi e a potência de 25 dBm. **Antes de
  operar com essa potência, confirmar o limite de EIRP da Anatel** (decisão pendente).
- Dois brincos juntos: anote se ambos são lidos (leitura multi-tag).
- **Não ligar o leitor sem antena conectada** (o driver recusa, mas confira o cabo).

## 4. Câmera estéreo GXIVISION

Duas tarefas, nesta ordem:

**a) Confirmar o JPEG bruto.** Com a câmera conectada, ler um quadro com
`cv2.CAP_PROP_CONVERT_RGB = 0` e verificar se o retorno começa com `FF D8` (SOI) e termina com `FF D9`
(EOI). Se sim, `pmz3d/estereo_gravacao.py` (FonteJpegBruto) está correto: anotar o tamanho médio de um
par e registrar a qualidade do MJPEG (tabela de quantização). Se não, a gravação precisa de ajuste
(ver `docs/estereo.md`). Para testar no Pi, ajustar `ESTEREO_DISPOSITIVO` e, depois, ligar
`ESTEREO_HABILITADO`; a contagem `rejeitados` de `FonteJpegBruto` mostra se os quadros foram aceitos.

**b) Calibrar a unidade.** Fotografar o tabuleiro de 9×6 cantos internos em várias posições, com as
duas lentes, em pastas `esq/` e `dir/` com os mesmos nomes de arquivo, e rodar:

```bash
python3 tools/calibra_estereo.py esq dir --quadrado-mm <lado real do quadrado> --saida calibracao_estereo.json
```

Conferir a linha de base (|T|) contra `GXIVISION_BASELINE_MM` (160 mm, decidido). Se não bater,
ajustar a linha de base do módulo ou corrigir a constante antes de gravar passagens.
Medir o RMS da calibração: valores acima de cerca de 1 px indicam fotos ruins ou tabuleiro torto.

## 5. Integração (depois dos três sensores)

Com cada sensor validado sozinho, ligar `SENSORES_HABILITADOS = True` no ambiente de teste,
sem gravação, e conferir pelo painel: alvo, piso e leitura RFID aparecem como eventos, e
a passagem abre e fecha no tempo esperado (5 s sem atividade, `SAIDA_CICLO_S`).

## O que cada resultado decide

| Medição | Parâmetro | Onde |
|---|---|---|
| Distância real do piso | `LIDAR_PISO_MM` | `pmz3d/config.py` |
| Variação do piso | `LIDAR_TOLERANCIA_MM` | `pmz3d/config.py` |
| Sinal de y do radar | convenção em `pmz3d/radar.py` | `docs/hardware.md` |
| Alcance útil e curral vizinho | `RADAR_CORREDOR_MEIA_LARGURA_MM` | `pmz3d/config.py` |
| Alcance de leitura RFID e EIRP | `RFID_POTENCIA_DBM` | `pmz3d/config.py` |
| Tempo de saída sem atividade | `SAIDA_CICLO_S` | `pmz3d/config.py` |
| Linha de base real da unidade | `GXIVISION_BASELINE_MM` | `pmz3d/config.py` |
| Formato do JPEG bruto da câmera | `FonteJpegBruto` | `docs/estereo.md` |
