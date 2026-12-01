# PMZ3D: visualizador e gravador de passagens

Sistema de aquisição do projeto **PMZ3D** (Plataforma para Monitoramento Zootécnico baseada em Sensores 3D). Roda num Raspberry Pi com a câmera de profundidade **Arducam ToF** (240 × 180, CSI) e grava, sem contato, a passagem de bovinos pelo pórtico. Cada passagem vira uma pasta com os dados brutos, um manifesto e, depois, arquivos compactados.

Para o contexto científico e os requisitos, veja o documento de ideia (`ideia.md`).

> **Estado:** M1 (aquisição). Testado com a câmera ToF no Raspberry Pi 3 B. Os sensores (LiDAR, radar, RFID) e a câmera estéreo estão implementados e testados na VM, mas ainda não estão conectados ao Pi. Ainda não há gravações de animais reais, e a unidade da profundidade, a calibração de escala e os limiares do modo PARADO estão pendentes. Veja [Limitações conhecidas](#limitações-conhecidas) e `BACKLOG.md`.

## Sumário

- [Visão geral](#visão-geral)
- [Hardware](#hardware)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Instalação](#instalação)
- [Execução](#execução)
- [Página web](#página-web)
- [API HTTP](#api-http)
- [Gatilho e modos de captura](#gatilho-e-modos-de-captura)
- [Formato dos dados](#formato-dos-dados)
- [Ferramentas de dados](#ferramentas-de-dados)
- [Testes](#testes)
- [Como contribuir](#como-contribuir)
- [Desempenho medido](#desempenho-medido)
- [Limitações conhecidas](#limitações-conhecidas)

## Visão geral

O servidor (`server.py`) roda no Pi e faz três coisas:

1. **Visualiza** a profundidade ao vivo, com medição por toque, nuvem de pontos 3D, orientação e média temporal de quadros.
2. **Detecta passagens** por presença, comparando a cena com um piso vazio, e grava automaticamente cada passagem (gatilho).
3. **Grava** em arquivos sequenciais, sem perder quadros, mesmo com o disco mais lento que a câmera.

A câmera roda num processo próprio. Isso é necessário porque o SDK segura o GIL do Python enquanto espera cada quadro: com a captura no mesmo processo, a gravação perdia quase todos os quadros.

## Hardware

| Item | Situação |
|---|---|
| Raspberry Pi 3 B | Usado nos testes. O M1 prevê Pi 4 como coletor. |
| Arducam ToF (240 × 180, CSI) | Usada. Alcance de 4 m (ou 2 m com `--range 2000`). |
| Cartão SD | Usado nos testes. Insuficiente para a gravação contínua prevista; ver [Desempenho medido](#desempenho-medido). |
| SSD USB 3.0 | Previsto para o M1; ainda não testado. |
| GXIVISION (estéreo), radar, LiDAR, RFID | Protocolos e gravação prontos e testados na VM; ainda não integrados à câmera e aos sensores. |

## Estrutura do repositório

```
server.py                  ponto de entrada: monta os componentes e sobe o servidor HTTP
index.html                 página (estrutura); CSS e JavaScript ficam em static/
static/
  app.css                  estilos da página
  js/                      scripts da página, em ordem de dependência:
    estado.js              helpers, estado da câmera, sessões e ações de gravação
    vista.js               orientação, média temporal, referência e medição por toque
    calibracao.js          calibração com objeto (área, resultado, comparação)
    nuvem.js               nuvem de pontos 3D
    main.js                arraste da nuvem e inicialização
pmz3d/                     pacote com a lógica do sistema
  config.py                constantes e caminhos (todo valor ajustável está aqui)
  quadro.py                formato da mensagem de um quadro
  imagem.py                orientação, média, medição de ponto e cores
  camera_proc.py           processo dono da câmera (captura e envio dos quadros)
  gatilho.py               máquina de estados: início, modo e fim de cada passagem
  gravador.py              escrita em disco: fila, arquivos e manifesto
  compactacao.py           compressão das passagens fechadas, com verificação
  manifesto.py             metadados da passagem e listagem das sessões
  calibracao.py            análise de calibração com objeto de tamanho conhecido
  camera.py                fachada: junta os módulos e expõe a API
  rotas.py                 rotas HTTP (página, API JSON, arquivos)
deploy/
  iniciar.sh               mantém o servidor no ar (reinicia se sair); usado pelo cron
  provisionar.sh           prepara um Raspberry Pi recém-formatado
tools/
  passagens.py             lista passagens, gera índice CSV, nuvens e PNG por quadro
  retencao.py              situação do disco e limpeza segura (só passagens transferidas)
  calibra_objeto.py        calibração pela linha de comando
tests/
  test_gatilho.py          gatilho, modos, validade, compactação, codificação e manifesto
  test_calibra.py          análise de calibração em cenas sintéticas
dados/
  pesagens_modelo.csv      formato do arquivo de pesagens da balança
ideia.md                   documento de ideia do projeto
```

**Implantação no Pi:** copie `server.py`, `index.html`, `pmz3d/` e `static/` para `~/pmz3d/` (por exemplo, `scp -r pmz3d static server.py index.html pi@IP:~/pmz3d/`). O `deploy/iniciar.sh` não muda.

**Ferramentas:** `tools/passagens.py` e `tools/calibra_objeto.py` precisam de numpy. Rode-as com um Python que o tenha, como `/usr/bin/python3` no Pi ou no PC.

## Instalação

### Em um Pi recém-formatado

```bash
PMZ3D_REPO=https://github.com/isaacmiranda/pmz3d.git bash deploy/provisionar.sh
```

O script instala as dependências (`python3-opencv`, `python3-numpy`, `ArducamDepthCamera`), clona o repositório em `~/pmz3d`, cria `~/tof_capturas` e registra o `@reboot` no cron do usuário. Pede a senha do `sudo` quando precisa. Pode ser executado de novo sem duplicar a linha do cron.

Sem `PMZ3D_REPO`, copie a pasta do projeto para `~/pmz3d` antes.

### Dependências

- Python 3 do sistema: `/usr/bin/python3` (o `python3` padrão pode apontar para um venv).
- `python3-opencv`, `python3-numpy` (pacotes do apt).
- `ArducamDepthCamera`, instalado com `sudo /usr/bin/python3 -m pip install --no-deps ArducamDepthCamera --break-system-packages`.

Não instale `numpy<2` com pip por cima do numpy do apt.

## Execução

Pelo cron (recomendado), o servidor sobe na inicialização:

```
@reboot /home/pi/pmz3d/deploy/iniciar.sh
```

O `iniciar.sh` reinicia o servidor se ele sair e grava o log em `~/pmz3d/servidor.log`.

Manualmente, para testes:

```bash
cd ~/pmz3d && /usr/bin/python3 server.py --range 4000 --out ~/tof_capturas
```

Opções: `--port` (padrão 8000), `--range` (2000 ou 4000 mm), `--out` (pasta das passagens), `--png` (grava também um PNG colorido por quadro; mais lento no Pi).

Depois, abra `http://<ip-do-raspberry>:8000` no navegador da rede.

> **Atenção:** só um servidor pode usar a câmera por vez. Se houver dois processos, o segundo não consegue abri-la. Antes de subir uma nova versão, pare o `iniciar.sh` e o `server.py` juntos.

## Página web

- **Imagem:** profundidade colorida ao vivo. Toque em um ponto para ver a distância dele (mediana de 5 × 5 pixels).
- **Nuvem 3D:** a mesma cena como nuvem de pontos, com rotação por arraste e zoom pela roda ou pinça. Usa intrínsecas aproximadas.
- **Orientação:** girar 90° e espelhar. Vale para a imagem, a nuvem e as medições. A câmera está montada de cabeça para baixo, então o padrão é 180°. Isso afeta só a visualização: os dados gravados são sempre brutos.
- **Média temporal:** 1, 3, 5 ou 9 quadros, só para visualização.
- **Presença:** "definir piso vazio" guarda a cena vazia como referência. Com o piso definido, a página mostra se há objeto na cena.
- **Gravação automática por presença:** interruptor. Só liga com o piso vazio definido.
- **Foto / Gravar / Parar:** gravações manuais, com a mesma estrutura de passagem.
- **Calibração:** formulário com largura, altura e distância do objeto. Com a área desenhada na imagem, o objeto é medido dentro dela.
- **Sessões:** lista das passagens, com quadros, tamanho bruto (como o sensor entregou), tamanho em disco, redução pela compactação e link para baixar os arquivos.
- **Operação:** espaço em disco e estimativa de gravação restante, temperatura da CPU, memória livre, última passagem, quadros perdidos, compactações pendentes e alertas. A taxa atual de gravação aparece junto da passagem em curso: taxa cheia ou reduzida (animal parado).
- **Exibição:** *tempo real* (vídeo ao vivo e atualizações rápidas) ou *resumo* (uma imagem a cada 5 s e estado mais lento). O resumo basta para saber se está tudo funcionando e economiza a CPU do Raspberry. A escolha fica salva no navegador.

## API HTTP

| Método | Caminho | Função |
|---|---|---|
| GET | `/` | página |
| GET | `/stream.mjpg` | pré-visualização MJPEG (só gerada com um navegador vendo) |
| GET | `/api/status` | estado: fps, alcance, centro, gravação, gatilho, presença, configuração |
| GET | `/api/sessoes` | lista das passagens |
| GET | `/api/ponto?fx=&fy=` | distância (mm) de um ponto, em fração da imagem |
| GET | `/api/nuvem?passo=` | profundidade `uint16` subamostrada; intrínsecas no cabeçalho `X-Nuvem` |
| GET | `/api/legenda.png` | barra de cores da pré-visualização |
| GET | `/api/calibracao` | último resultado de calibração |
| GET | `/arquivos/<passagem>/` | arquivos da passagem (download) |
| POST | `/api/foto` | grava 1 quadro (origem `FOTO`) |
| POST | `/api/gravar/iniciar` | inicia gravação manual (origem `MANUAL`) |
| POST | `/api/gravar/parar` | para a gravação em curso |
| POST | `/api/gatilho?ativo=0\|1` | liga ou desliga o gatilho automático (exige piso vazio) |
| POST | `/api/referencia` | define o piso vazio |
| POST | `/api/config?rot=&fh=&fv=&filtro=` | orientação e média temporal da visualização |
| POST | `/api/calibracao?largura=&altura=&distancia=[&x0=&y0=&x1=&y1=]` | calibração com objeto |

Erros de estado (por exemplo, gravação já em curso) voltam com código 409 e a mensagem em `erro`.

## Gatilho e modos de captura

O gatilho é uma máquina de estados avaliada a ~10 Hz, sobre a máscara do animal (mediana de 5 quadros, para reduzir o ruído):

```
OCIOSO ──presença estável (2 avaliações)──▶ PASSAGEM ──sem presença por 2 s──▶ OCIOSO
                                              │  ▲
                 máscara estável por 3 s ─────┘  │ movimento (IoU < 0,8) por 2 avaliações
                                              ▼  │
                                        MODO PARADO (1 fps)
```

- **Pré-registro:** a passagem começa com 1,5 s de quadros anteriores ao gatilho, mantidos em RAM.
- **Modo PARADO:** com o animal imóvel, grava 1 quadro por segundo. Ao voltar o movimento, recupera os quadros descartados do último segundo.
- **Limite de segurança:** 60 s por passagem.
- **Validade:** o manifesto registra se o animal esteve inteiro na imagem (margem de 4 px) em alguma avaliação, e marca a passagem como válida nesse caso.

Os parâmetros estão no topo de `server.py` (`PRE_S`, `SAIDA_S`, `IOU_MOVIMENTO`, `PARADO_APOS_S`, `PARADO_FPS`, `HISTERESE_AVALIACOES`). Os de movimento são **provisórios**: ainda não foram calibrados com animais reais.

## Formato dos dados

Cada passagem é uma pasta `AAAA-MM-DD/ID_UNKNOWN_<AAAAMMDD_HHMMSS_mmm>/` com:

| Arquivo | Conteúdo |
|---|---|
| `profundidade_uint16.bin` | quadros sequenciais, cada um `h × w` valores `uint16` em mm (180 × 240 = 86 400 bytes) |
| `confianca_float32.bin` | quadros sequenciais, cada um `h × w` valores `float32` (172 800 bytes). Unidade não documentada. |
| `metadata.json` | manifesto da passagem |

O quadro *k* começa no byte *k* × 86 400 (profundidade) ou *k* × 172 800 (confiança). Os dados são **brutos**: orientação e média temporal não são aplicadas.

Depois que a passagem fecha, a thread de compactação gera `*.gz` (gzip nível 1), confere o CRC32 contra o original e só então remove o original. A compactação só roda quando não há gravação em curso.

O manifesto tem estes blocos (formato da seção 8.5 do documento de ideia):

- `evento`: `epc` (vazio), `id_animal` (`UNKNOWN`), `origem_gatilho` (`MANUAL`, `FOTO` ou `GATILHO_PRESENCA`), `inicio`, `fim` (ISO 8601 com fuso);
- `captura`: quadros salvos, perdidos (fila cheia), descartados por taxa (modo PARADO), fps gravado (quadros por duração, não a taxa da câmera), erro;
- `movimento`: modos com instantes, parâmetros usados e marcação de provisório;
- `sensor`: alcance, forma, arquivos e compactação;
- `calibracao`: campo de visão aproximado e marcação de intrínsecas não calibradas;
- `validade`: animal inteiro no quadro e passagem válida (com a observação de que a avaliação é sobre a máscara, não sobre cada quadro salvo);
- `associacao_peso`: vazio até a integração com a balança;
- `arquivos` e `frames` (índice e instante de cada quadro).

Sessões antigas, na raiz de `~/tof_capturas` com `sessao.json`, continuam listadas e legíveis pelas ferramentas.

## Ferramentas de dados

Rodam no PC, sobre uma cópia da pasta de passagens. Não dependem da câmera.

```bash
# lista as passagens e a quantidade de quadros
python3 tools/passagens.py listar RAIZ

# índice CSV, com associação de pesagens pelo id_animal (opcional)
python3 tools/passagens.py indice RAIZ -o indice.csv -p dados/pesagens.csv

# uma nuvem .npz por quadro (coordenadas XYZ e confiança; intrínsecas aproximadas)
python3 tools/passagens.py nuvens PASTA -o SAIDA [--passo 2]

# PNG de 16 bits por quadro, em mm (padrão para treino); --cor gera PNG colorido só para inspeção
python3 tools/passagens.py png PASTA -o SAIDA [--cor]

# situação do disco e limpeza segura
python3 tools/retencao.py situacao [RAIZ]
python3 tools/retencao.py marcar PASTA_DA_PASSAGEM      # depois de copiar e conferir
python3 tools/retencao.py apagar [RAIZ] [--mais-antigas-que DIAS] [--confirmar]
```

`retencao.py apagar` só remove passagens marcadas como transferidas e, sem `--confirmar`, não apaga nada.

O arquivo `dados/pesagens_modelo.csv` define as colunas da balança: `id_animal, data, hora, peso_kg, responsavel`. O sistema lê esse arquivo e nunca o escreve.

### Calibração com objeto

```bash
python3 tools/calibra_objeto.py --largura 42 --altura 28 --distancia 280 [--servidor http://IP:8000]
```

Estima a unidade da profundidade (esperado 1,0 para mm), a distância focal efetiva em cada eixo e a razão fx/fy. Na página, o mesmo cálculo está no bloco "Calibração", e a área do objeto pode ser desenhada na imagem.

## Módulos novos (sem hardware)

Estes módulos são funções puras, testadas sem câmera. Ainda não estão ligados ao servidor, porque
dependem de sensores que não foram integrados:

- `pmz3d/ciclo.py`: modos PRONTO e ECONOMIA LEVE, leitura RFID anexada à passagem, fila e fronteira
  entre animais (ideia.md, 8.1A). `campos_para_manifesto` gera os campos para o `metadata.json`.
- `pmz3d/energia.py`: monitor de bateria (corte em 10,8 V por 60 s) e cálculos de autonomia (8.7).
- `pmz3d/pesagem.py`: importa a pesagem manual (`id_animal,data,hora,peso_kg,responsavel`) e associa
  às passagens por EID ou por horário (8.4). `tools/passagens.py indice -p` ainda associa só por EID.
- `pmz3d/rfid.py`: trava que impede ligar o leitor sem antena declarada (S-1).
- `pmz3d/desligamento.py`: encerramento seguro das gravações (parada, fechamento, escrita, compactação).
- `deploy/rotaciona_log.sh`: gira o `servidor.log` (usado por `deploy/iniciar.sh`).
- `docs/api_passagem.schema.json`: esquema JSON da passagem para integração (P-7, rascunho).
- `docs/seguranca.md`: notas de segurança dos emissores ópticos e RF.
- `pmz3d/lidar.py`: decodificador do LiDAR TOFSense (quadro de 16 bytes, 921600 baud) e
  classificação em piso ou animal, que gera os eventos do ciclo.
- `pmz3d/fm50x.py`: protocolo do leitor RFID FM-503 (ASCII, CRC GENIBUS, região 915–928 MHz).
  Não liga sem antena declarada. Ver `docs/hardware.md` para os pontos de atenção.
- `pmz3d/sensores.py`: liga radar, LiDAR e RFID ao ciclo do lote, com threads leitoras e uma
  consumidora. Desligado por padrão (`SENSORES_HABILITADOS`): com a opção ligada, o gatilho visual
  é desligado, porque os dois abririam passagens em paralelo.
- `pmz3d/estereo.py`: captura da GXIVISION (2560×720, lentes lado a lado) e conferência da
  defasagem entre as lentes (A-7). Ver `docs/estereo.md` para o fluxo completo.
- `pmz3d/estereo_arquivo.py` e `pmz3d/estereo_gravacao.py`: gravação dos quadros estéreo em um
  arquivo por passagem (JPEG sem recodificar, índice recuperável). Ainda não ligado à câmera.
- `tools/estereo.py`: extrai os quadros por lente (PNG ou JPEG); MP4 só com ffmpeg no PC.
- `tools/calibra_estereo.py`: calibração do par com o tabuleiro 9×6.
- `pmz3d/saude.py`: alerta quando um sensor ligado fica sem dados (aparece no painel).
- `tools/sondagem.py`: lê um sensor isolado na bancada, sem o servidor.
- `pmz3d/radar.py`: relatório do radar HLK-LD2450 (30 bytes, 256000 baud), comandos de
  configuração e alvo no corredor. A convenção de sinal está em `docs/hardware.md`.
- `pmz3d/lote.py` e `pmz3d/simulador.py`: liga o ciclo aos registros de gravação e testa
  cenários do campo com eventos simulados (inclusive sem brinco).
- `pmz3d/adc.py` e `pmz3d/bateria.py`: leitura da bateria pelo ADS1115 (I2C) e monitor em segundo
  plano. Desligado até o divisor resistivo ser montado (`BATERIA_ADC_HABILITADA`).
- `pmz3d/esquema.py`: registros da passagem no formato do esquema JSON, na rota `/api/passagens`.
- `pmz3d/armazenamento.py`: escolhe o SSD USB, com cartão SD de reserva (`--out auto`).
- `pmz3d/conferencia.py`: cartão da página para o operador conferir a pesagem por horário (`/api/conferencia`).
- `tools/pesagem.py`: índice, relatório e conferência da pesagem manual (`docs/operador.md`).
- `deploy/atualizar.sh`: publica a versão no Pi, sem parar gravação em curso.

Bancada: `tools/sondagem.py` (testa cada sensor sozinho) e `docs/bancada.md` (roteiro).
Documentação:

- `docs/operador.md`: manual de quem opera a coleta.
- `docs/bancada.md`: roteiro de testes dos sensores e da câmera estéreo, na bancada.
- `docs/estereo.md`: fluxo da câmera estéreo, da captura ao treino.
- `docs/hardware.md`: sensores, protocolos e pontos de atenção.
- `docs/dimensionamento_ssd.md`: tamanho do SSD para uma e duas sessões.
- `docs/ata_decisoes.md`: decisões de campo tomadas em 2026-12-01.
- `docs/seguranca.md`: emissores ópticos e radiofrequência.
- `BACKLOG.md`: status de cada item, com retomada rápida no topo.

Versões observadas no Pi: `deploy/versoes-pi.txt`.

## Verificação antes de commitar

    bash tools/verifica.sh

Roda os testes Python, o teste dos módulos JS e o lint (ruff). Sai com código diferente de zero se
algo falhar.

## Testes

Rodam na VM, sem câmera (a câmera e o OpenCV são substituídos por dublês):

```bash
/usr/bin/python3 -m unittest discover -s tests -v   # 50 testes; o de JavaScript precisa de Node.js
ruff check . && ruff format --check .                # lint e formatação (configuração em pyproject.toml)
```

Os 50 testes cobrem: abertura e fechamento da passagem com pré-registro, presença curta, bloqueio pela gravação manual, passagens separadas, modo PARADO e volta ao movimento, ruído que não cria movimento falso, validade do animal inteiro, compactação com verificação, codificação de quadros, orientação, validação de parâmetros, análise de calibração, rotas HTTP (com servidor real) e o carregamento dos módulos JavaScript (com Node.js).

Com a câmera, os testes de desempenho e de gravação foram feitos à mão no Pi; os resultados estão em [Desempenho medido](#desempenho-medido).

## Como contribuir

Antes de mudar código:

1. **Constantes em `pmz3d/config.py`.** Nenhum valor de comportamento deve estar espalhado pelos módulos. Valores provisórios estão marcados como tal.
2. **Um módulo, uma responsabilidade.** O disco fica em `gravador.py`, a decisão de passagem em `gatilho.py`, o hardware em `camera_proc.py`. `camera.py` só junta as peças.
3. **Locks.** Um `threading.Lock` não é reentrante: nunca chame, com o lock tomado, um método que também o tome. Nos métodos de `camera.py` e `gravador.py`, o padrão é ler o estado dentro do lock e calcular fora dele.
4. **Testes sem hardware.** `TofCamera(..., iniciar_camera=False)` cria a câmera para os testes, e `_processa_quadro` alimenta quadros pelo mesmo caminho do Pi. Toda mudança de comportamento deve vir com teste.
5. **Página.** Cada módulo JavaScript importa o que usa (`import`/`export`), e a página carrega um único `main.js`. Depois de mudar a página, rode `node tests/js/teste_modulos.mjs`: ele pega nomes não declarados que só aparecem em tempo de execução.
6. **Formato dos dados é contrato.** Mudar o formato dos arquivos ou do manifesto exige atualizar `tools/passagens.py` e esta documentação, e subir `VERSAO_SOFTWARE`.

Antes de abrir uma mudança, rode os testes e o lint:

```bash
/usr/bin/python3 -m unittest discover -s tests -v
ruff check . && ruff format --check .
```

## Desempenho medido

Medidos no Raspberry Pi 3 B:

| Medida | Resultado |
|---|---|
| Taxa de captura da ToF | 30 fps |
| Gravação com a câmera em processo próprio | 151 quadros em ~5 s, 0 perdidos (antes: 52 perdidos) |
| Escrita sequencial no cartão SD | ~9,2–9,4 MB/s |
| Escrita de arquivos pequenos (dois por quadro) | ~4,7 MB/s |
| Volume por quadro | 259 kB (profundidade uint16 + confiança float32), ~7,8 MB/s a 30 fps |
| Compactação gzip nível 1 (teste com quadros reais) | profundidade a ~54% do tamanho, confiança a ~42% |
| Custo de CPU do processo da câmera | ~40–50% de um núcleo, mesmo sem copiar os quadros |
| Custo de CPU do servidor (gravando) | ~10–25% de um núcleo |

**Controle de taxa da câmera:** o SDK recusa `FRAME_RATE`, e `AUTO_FRAME_RATE` e `SKIP_FRAME_LOOP` não reduzem a taxa. Por isso o modo PARADO reduz só a **gravação em disco**, não a captura.

## Limitações conhecidas

- **Unidade da profundidade:** assumida em mm. Uma leitura de 282 mm para uma régua de 280 mm indica mm, mas a confirmação ainda depende de novas medições.
- **Calibração de escala:** a medição com o celular e com o carregador não fechou. A focal horizontal ficou abaixo do campo de visão do documento, e a causa não foi identificada (orientação do objeto, tamanho em pixels ou campo de visão real). O resultado de 280 mm foi descartado. Os valores de fx e fy do sistema são aproximados.
- **Modo PARADO e limiares:** os valores são provisórios. Precisam de gravações reais de animal parado e em movimento.
- **Captura não reduz:** a câmera segue a 30 fps no modo PARADO. Só a gravação é reduzida.
- **Cartão SD:** o volume de ~7,8 MB/s fica perto do limite de escrita do cartão. O SSD USB 3.0 é necessário para a operação contínua.
- **Sincronismo com outras câmeras:** não há disparo por hardware. Quando houver estéreo, a sincronização será por timestamp de software.
- **Sensores ausentes:** RFID, radar e LiDAR ainda não estão integrados, então `epc` e a origem de gatilho por radar não existem.
- **Systemd:** o serviço usa cron `@reboot` porque o `sudo` do Pi pede senha. Um serviço do sistema seria mais robusto.
