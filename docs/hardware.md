# Hardware do PMZ3D (M1)

Dispositivos confirmados pelo usuário, com o papel de cada um no sistema.

| Dispositivo | Especificação informada | Papel | Estado |
|---|---|---|---|
| Arducam ToF (profundidade) | 3,5 W, modo 4 m | Nuvem de profundidade; gatilho por presença (`gatilho.py`) | Funcionando no Pi |
| GXIVISION estéreo | Módulo USB de visão estéreo 3D 720P, lente dupla, 2560×720 a 30 fps, mesmo quadro sincronizado, linha de base ajustável, lente 3 mm / 90° | Nuvem estéreo; referência geométrica; quadros para treino | Captura, gravação em formato B e extração prontas (`pmz3d/estereo*.py`, `tools/estereo.py`). Ligado ao servidor atrás de `ESTEREO_HABILITADO` (desligado). Falta confirmar o JPEG bruto com a câmera (ver abaixo) |
| HLK-LD2450 | Radar de 24 GHz, detecção de corpo humano e trajetória, alcance de 8 m, 256000 baud | Gatilho antecipado (aproximação); abre passagem quando há alvo no corredor | Decodificador e comandos prontos (`pmz3d/radar.py`), testados com o protocolo da documentação; falta testar com o sensor no Pi |
| TOFSense-F2 | LiDAR, UART a 921600 baud | Detecta o piso entre animais (fronteira da fila) e confirma presença | Decodificador pronto (`pmz3d/lidar.py`), testado com o protocolo do exemplo do fabricante; falta testar com o sensor no Pi |
| Fonkan FM-503 | Leitor UHF, antena externa de 5 dBi (decidido) | Identificação por brinco RFID, quando o animal tem brinco | Protocolo pronto (`pmz3d/fm50x.py`), testado com a documentação da biblioteca; falta testar com o leitor no Pi |
| Jetson Nano + ZED | — | Fora do M1 (adiado pelo usuário em 2026-12-01; muda a decisão C1 da equipe) | Fora do M1 |

## Posição das lentes

As duas lentes da GXIVISION ficam ao longo do eixo maior do pórtico, não longe do corredor
(decisão do usuário, 2026-12-01). A direção exata do eixo de visão (90° horizontal ou diagonal)
ainda deve ser confirmada com `v4l2-ctl` (Q2).

## Armazenamento

SSD USB quando montado e gravável (`/dev/sdX`); sem SSD, grava no cartão SD. Um SSD montado só
como leitura cai para o cartão. Ver `pmz3d/armazenamento.py` e `--out auto` (padrão do `iniciar.sh`).

## Alimentação

**Ligação medida e relatada pelo usuário (2026-12-02):** a Arducam ToF recebe energia por um cabo
ligado aos pinos de 5 V e GND do cabeçalho do Raspberry. Não há regulador entre esse pino e a
entrada de energia do Pi: a corrente da ToF (3,5 W, ~0,7 A a 5 V) passa pelo mesmo caminho que
alimenta o Pi e pelo cabo da fonte.

**Sintomas medidos:**
- 2026-12-01: `vcgencmd get_throttled` = `0x50005` (subtensão ativa), com quedas da câmera no log.
- 2026-12-02, com ToF e GXIVISION juntas: `throttled = 0x50000` (subtensão desde o boot), a
  GXIVISION reenumerou 154 vezes, e a ToF perdeu 252 quadros numa gravação com estéreo.
- Só a GXIVISION, sem a ToF ligada: `throttled = 0x0`. A subtensão aparece com a ToF ligada.

**Decisão (2026-12-02):**
1. Fonte oficial de 5 V / 3 A para o conjunto, com cabo curto e grosso.
2. Para o campo: **fonte separada de 5 V só para a ToF**, com GND em comum com o Raspberry.
   O 5 V da ToF sai do cabeçalho do Pi (não se liga duas fontes de 5 V no mesmo ponto).

**Teste de aceitação antes de gravar em campo:**
- Tensão no pino 2 (5 V) e pino 6 (GND), com a ToF ligada e a gravação rodando: ≥ 4,8 V (medir
  com multímetro, o Pi não expõe esse trilho por software).
- `vcgencmd get_throttled` = `0x0` durante o ensaio.
- Ensaio simultâneo: perdidos da ToF iguais aos da linha de base (`--sem-estereo`).

## Exigência: funcionar sem RFID

O sistema precisa funcionar em locais onde os animais **não têm brinco RFID UHF**.

- O gatilho é o radar ou o LiDAR, e a câmera de presença também pode abrir a passagem. O RFID não é necessário para abrir nem para fechar uma passagem.
- Sem leitura RFID, a passagem é válida e recebe `id_animal = UNKNOWN` e `identificacao = NENHUMA` no manifesto.
- Sem LiDAR ou fronteira, a passagem fecha pelo **tempo de saída** (`SAIDA_CICLO_S`, 5 s, decidido).
- Sem RFID, dois animais seguidos sem fronteira entre eles **não podem ser separados** pelo sistema. Essa passagem fica como ambígua para conferência do operador, e a associação com a pesagem cai para o horário, sempre com conferência.
- Com RFID, a identificação é o EPC da primeira leitura. Leituras posteriores de outro EPC marcam `fila`.

## Pontos de atenção (a validar em campo)

- **HLK-LD2450:** é ajustado para corpo humano. Para animais, a detecção e o alcance útil precisam de validação; o risco de captar o animal do curral vizinho está no §11 do documento de ideia.
- **GXIVISION:** a linha de base é ajustável; o valor usado vai para os metadados da sessão (Q-5, faixa 120–200 mm).
- **Alcance:** o LD2450 detecta até 8 m, e o pórtico tem 3,30 m de altura. A geometria da montagem precisa ser confirmada para o radar cobrir o corredor sem captar o que está fora dele.
- **TOFSense-F2:** papel no M1 depende de a fronteira de piso ser confiável em campo.


## LiDAR: protocolo

O decodificador segue o exemplo Raspberry Pi/UART do pacote TOF_Laser_Range_Sensor_demo
(quadro de 16 bytes, cabeçalho 0x57, soma de verificação). O pacote não entra no repositório
(código de terceiros). Confirmar que o modelo é o TOFSense-F2 antes de usar em campo.


## Radar HLK-LD2450: convenção de sinal

Coordenadas e velocidades são magnitude com sinal: bit 15 ligado = positivo. A biblioteca
csRon/HLK-LD2450 converte esse bit ao contrário; `pmz3d/radar.py` segue a convenção do fabricante
(conferida em guias de protocolo, pois o PDF do fabricante não pôde ser lido aqui). Antes de
usar em campo, confirmar com um alvo conhecido à frente do sensor: y deve sair positivo.


## Leitor RFID FM-503: protocolo e pontos de atenção

Protocolo ASCII sobre UART (fonte: biblioteca CircularLuxury/fonkanFM50x, engenharia reversa).
Pontos que mudam o projeto:

- **Região:** a biblioteca usa EU (865–868 MHz) por padrão. O projeto usa 915–928 MHz: região
  `US` (código 01). Configurado em `RFID_REGIAO`.
- **Baud:** o datasheet recomenda 115200; o padrão de fábrica é 38400. A biblioteca detecta o
  baud atual e depois o ajusta. Configurado em `RFID_BAUD`.
- **RSSI:** o protocolo não informa RSSI. O filtro por RSSI do requisito RF-06 não é possível
  com este leitor; a separação de dois brincos depende da fila e das fronteiras do LiDAR.
- **Potência:** a partida em 25 dBm é PROPOSTA; confirmar o limite de EIRP da Anatel com a
  antena de 5 dBi antes de operar.
- **Modo gatilho por GPIO:** o leitor tem entradas/saídas GPIO (comandos N6–N9), mas a biblioteca
  os marca como não testados. Ainda não implementado.

## Estéreo GXIVISION: captura do JPEG bruto (verificado)

O formato de gravação (B) copia os bytes JPEG que a câmera entrega, sem recodificar. Verificado no
Pi em 2026-12-02:
- Sem pedir MJPG, o OpenCV entrega pixels crus (480×640×2), e não JPEG.
- Pedindo MJPG e 2560×720 com `CAP_PROP_CONVERT_RGB = 0`: 90 quadros JPEG válidos, 0 rejeitados,
  ~530 kB por quadro.
- Dispositivo estável: `/dev/v4l/by-id/usb-VNV_USB_Camera-video-index0` (o número `/dev/videoN`
  muda quando a câmera reconecta).
- A exposição é automática. Medido: a câmera reduz o fps quando a luz cai (~15 fps no escuro).
