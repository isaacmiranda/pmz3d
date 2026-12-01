# Backlog do PMZ3D

Base: documento de ideia (seções 8–14), pendências da memória de retomada e estado do código em 2026-12-01.

**Prioridade:** P0 bloqueia a coleta em campo; P1 necessário para o M1; P2 desejável; P3 do M2.
**Onde:** VM (código e testes, sem hardware) · Pi (precisa do Pi 3 B) · HW (sensor ou bancada) · Decisão (depende de pessoa ou equipe).

## 0. Feito (não commitado)

| Item | Entrega |
|---|---|
| Ciclo do lote com RFID, fila e fronteira | `pmz3d/ciclo.py`, `tests/test_ciclo.py` |
| Monitor de bateria e autonomia | `pmz3d/energia.py`, `tests/test_energia_pesagem.py` |
| Importação e associação da pesagem | `pmz3d/pesagem.py`, `tests/test_energia_pesagem.py` |
| Ensaio do provisionamento com comandos falsos | `tests/test_provisiona.py` |

## 1. Decisões que destravam o resto

| ID | Item | Prio | Onde |
|---|---|---|---|
| D-1 | Plataforma do M1: CLAUDE.md trata o Pi 3 B como auxiliar; ideia.md prevê Pi 4 para o coletor | P0 | Decisão |
| D-2 | Formato real do CSV de pesagens (hoje é suposição) | P1 | Decisão |
| D-3 | Papel do Arduino na arquitetura | P1 | Decisão |
| D-4 | Antecedência do radar: 2 s (A-2) é o mínimo? Tempo do radar à câmera | P1 | Decisão |
| D-5 | Rede da VM até o Pi na bancada e no campo (Ethernet, Wi-Fi ou VPN) | P2 | Decisão |
| D-6 | Bateria no M1 ou só no produto final | P2 | Decisão |
| D-7 | Pi 4 + Coral ou Pi 5 + Hailo no M2 | P3 | Decisão |
| D-8 | Jetson Nano + ZED: **fora do M1** (decidido pelo usuário, 2026-12-01) | — | Decidido |

## 2. Integração do gatilho e sensores

| ID | Item | Prio | Onde |
|---|---|---|---|
| G-1 | Ligar `ciclo.py` ao servidor por uma camada de eventos (radar, LiDAR, RFID → `Evento`) | P0 | VM, depois Pi |
| G-2 | Manifesto com origem do gatilho (C2) e campos `fila`, `passagem_anterior`, `passagem_seguinte` | P0 | VM |
| G-3 | Driver do leitor FM-503 (115200 baud, comandos, RSSI, modo gatilho) | P0 | HW (Q1) |
| G-4 | Driver do radar HLK-LD2450 (8 m; alvos, trajetória, filtro de curral vizinho; ajustado para corpo humano, validar com animais) | P0 | HW |
| G-5 | Driver do LiDAR TOFSense-F2 (piso e fronteira entre animais) | P1 | HW |
| G-6 | Driver da GXIVISION: USB 2.0, MJPEG, 30 fps, eixo de 90° (Q2), rolling shutter | P1 | HW |
| G-7 | Sincronização de relógio entre sensores, defasagem ≤ 20 ms (A-7) | P1 | Pi, HW |
| G-8 | Gerador de eventos simulados para testar o campo sem sensores | P1 | VM |
| G-9 | Gatilho sem RFID (radar/LiDAR/câmera) e saída por tempo, como exigência do projeto | P0 | VM, feito |
| G-10 | Arduino: integração conforme D-3 | P2 | Decisão |

## 3. Captura, armazenamento e formato

| ID | Item | Prio | Onde |
|---|---|---|---|
| C-1 | Pastas `AAAA-MM-DD/ID_<EPC\|UNKNOWN>_<T0>/` e índice diário (C9) | P1 | VM |
| C-2 | Medir o orçamento de A-3 (≤ 100 MB por passagem de 15 s) | P1 | Pi |
| C-3 | Exportar `.mp4` no PC a partir dos JPEG originais (C4) | P2 | VM |
| C-4 | Proteção do cartão SD: `fsync` ao fechar arquivos | P0 | VM, Pi |
| C-5 | SSD USB 3.0 para sessões longas e teste de escrita sustentada | P1 | HW |
| C-6 | Rotação do `servidor.log` | P1 | VM |
| C-7 | Retenção e limpeza com `tools/retencao.py` no fluxo de campo | P2 | VM |
| C-8 | Verificação periódica de integridade dos `.gz` (CRC32) | P2 | VM |

## 4. Calibração e qualidade dos dados

| ID | Item | Prio | Onde |
|---|---|---|---|
| Q-1 | Focal em duas distâncias, 180 e 280 mm (pendência 1) | P0 | Pi |
| Q-2 | Unidade da confiança e quantização uint16 (pendência 3) | P1 | Pi |
| Q-3 | Limiares PARADO e MOVIMENTO com gravações reais (pendência 2) | P1 | Pi |
| Q-4 | Indicador "animal inteiro no quadro" (A-13) e passagem válida (8.0) | P1 | VM, Pi |
| Q-5 | Baseline ajustável da GXIVISION: 160 mm decidido, registrado nos metadados (A-14) | P1 | HW |
| Q-6 | Gabarito geométrico com erro < 5 cm (TEST-VIS-02) | P1 | HW |
| Q-7 | Direção dos 90° da lente (Q2) com `v4l2-ctl` | P1 | Pi |
| Q-8 | Reaproveitar dados de 27 animais já coletados (Q6) | P2 | Decisão |

## 5. Pesagem e associação

| ID | Item | Prio | Onde |
|---|---|---|---|
| W-1 | Tela de conferência manual (`conferido_por`) | P1 | VM |
| W-2 | Relatório de passagens sem pesagem e pesagens sem passagem | P1 | VM |
| W-3 | Ligar `pesagem.associa` ao índice diário e ao manifesto | P1 | VM |
| W-4 | Intervalo máximo passagem × pesagem (Q5; hoje 24 h, suposição) | P1 | Decisão |
| W-5 | Dataset de 50 passagens válidas com peso e ID (P-1) | P1 | Campo |

## 6. Métricas de aceite (aceite | meta, decisões C6 e C7)

| ID | Métrica | Limite | Prio | Onde |
|---|---|---|---|---|
| M-1 | FPS estéreo | > 10 \| ≥ 15 | P1 | Pi |
| M-2 | FPS ToF | > 5 \| ≥ 10 | P1 | Pi |
| M-3 | Quadros perdidos em 30 min | ≤ 10% \| < 1% | P1 | Pi |
| M-4 | Latência gatilho → gravação | < 1,5 s | P1 | VM (simulada), Pi |
| M-5 | Arquivos e manifesto gravados | < 5 s após o evento | P1 | VM, Pi |
| M-6 | RAM em pico | ≤ 90% | P1 | Pi |
| M-7 | Boot operacional | ≤ 90 s | P1 | Pi |
| M-8 | Leitura do brinco na 1ª passagem | ≥ 80% | P1 | HW |
| M-9 | Autonomia em repouso | > 3 h | P2 | HW |
| M-10 | Queda de energia sem corromper SO nem sessões fechadas (A-10) | — | P1 | Pi |
| M-11 | Descarte de repetidos sem perda de captura (A-4) | — | P1 | VM |

## 7. Energia e robustez

| ID | Item | Prio | Onde |
|---|---|---|---|
| E-1 | Ligar `MonitorBateria` a leitura real de tensão (precisa de ADC) | P1 | HW, Decisão |
| E-2 | Rotina de desligamento seguro: suspender capturas, fechar arquivos, desligar | P0 | VM |
| E-3 | Chave MOSFET ou relé para as câmeras no repouso | P2 | HW |
| E-4 | Repouso com CPU em baixo clock | P2 | Pi |
| E-5 | Redimensionar energia para os cenários 2 e 3 (C13) | P2 | Decisão |

## 8. Provisionamento e operação

| ID | Item | Prio | Onde |
|---|---|---|---|
| O-1 | Rodar `provisionar.sh` num Pi recém-formatado | P1 | Pi |
| O-2 | `deploy/atualizar.sh` no lugar do scp manual | P2 | VM, Pi |
| O-3 | Fixar versões das dependências | P1 | VM |
| O-4 | `.gitignore` para `__pycache__` | P1 | VM |
| O-5 | Alertas de sensor ausente no painel | P2 | VM |
| O-6 | Conferir layout novo e transição do modo resumo (pendência 8) | P1 | Usuário |

## 9. Segurança, conformidade e ambiente

| ID | Item | Prio | Onde |
|---|---|---|---|
| S-1 | Trava de software: leitor UHF não inicia sem antena configurada | P0 | VM |
| S-2 | Notas de segurança do laser ToF (940 nm) e do LiDAR | P1 | VM |
| S-3 | Homologação Anatel para o produto final | P2 | Externo |
| S-4 | Invólucro contra poeira e chuva (TEST-ENV-01) | P2 | HW |
| S-5 | Faixa de temperatura 0–50 °C (C10) | P2 | HW |

## 10. Documentação

| ID | Item | Prio | Onde |
|---|---|---|---|
| X-1 | README com `ciclo`, `energia` e `pesagem` | P1 | VM |
| X-2 | Corrigir ideia.md: C5, C11, C14 | P2 | VM |
| X-3 | Manual de operação para o operador | P1 | VM |
| X-4 | Registro das decisões de campo (D-1 a D-8) | P1 | VM |

## 11. Qualidade e infraestrutura

| ID | Item | Prio | Onde |
|---|---|---|---|
| T-1 | Script único de verificação (testes, lint, JS) | P1 | VM |
| T-2 | Replay de passagens gravadas como regressão | P2 | VM |
| T-3 | Medir cobertura geral | P2 | VM |

## 12. M2

| ID | Item | Prio | Onde |
|---|---|---|---|
| M2-1 | Esquema JSON da API (`ID`, `Peso`, `Confiança`), P-7 | P2 | VM |
| M2-2 | Segmentação com YOLO, IoU ≥ 0,60 (P-3) | P3 | VM, Pi |
| M2-3 | Costura temporal, variação ≤ 15% (P-4) | P3 | VM |
| M2-4 | Peso com duas arquiteturas, erro ≤ 15% (P-5) | P3 | VM |
| M2-5 | Licença do modelo de profundidade (só Depth Anything V2 Small é Apache 2.0) | P3 | Decisão |
| M2-6 | Quantização FP16 e INT8 com verificação de precisão | P3 | VM |

## Estado após a segunda rodada (2026-12-01)

**Feito nesta rodada (VM, testado; ainda não commitado):**

- W-3 e W-1, em parte: `pesagem.py` alinhado ao formato de `tools/passagens.py` (`id_animal,data,hora`), com associação por EID e por horário. Falta ligar ao índice CSV de `passagens.py` e a tela de conferência.
- G-2: `ciclo.campos_para_manifesto` gera origem, fila, anterior, seguinte e EPCs. Falta gravar no `metadata.json` no servidor.
- S-1: `pmz3d/rfid.py`, que recusa ligar o leitor sem antena declarada.
- E-2: `pmz3d/desligamento.py`, ordem segura de encerramento. Falta chamar no caminho de desligamento do servidor.
- C-4: o `gravador` já faz `fsync` ao fechar (`_finaliza`); conferido, nada a mudar.
- C-6: `deploy/rotaciona_log.sh`, chamado por `deploy/iniciar.sh` a cada reinício (testado). Não aplicado no Pi.
- O-3 (parcial): `deploy/versoes-pi.txt` com as versões observadas no Pi.
- O-4: `.gitignore`.
- T-1: `tools/verifica.sh` (testes, JS, lint).
- S-2: `docs/seguranca.md`.
- M2-1: `docs/api_passagem.schema.json` (rascunho).
- X-1: seção de módulos novos no README.

**Ainda não feito, e por quê:**

- G-8 (gerador de eventos simulados): fica para a próxima rodada; o ciclo já é testado com eventos sintéticos.
- M-4, M-5 e M-11 (tempos simulados): dependem de instrumentar o gravador; fica para depois.
- X-3 (manual do operador) e X-4 (ata das decisões): texto que precisa da sua revisão.
- Qualquer item que mexa no Pi (O-1, C-6 aplicado, M-1 a M-3): precisa de você para executar.


## Exigência do projeto (2026-12-01): funcionar sem RFID

Os animais podem não ter brinco RFID UHF. O sistema tem de gravar e validar passagens sem leitura RFID.

- **R-1 (P0, feito na VM):** passagem aberta por radar, LiDAR ou câmera; fechada por fronteira ou pelo tempo de saída (`SAIDA_CICLO_S`, PROPOSTO); válida com `id_animal = UNKNOWN`. Testes em `tests/test_ciclo.py`.
- **R-2 (P0, VM):** conferir que o pareamento das câmeras, a validade e os nomes de pasta não dependem de EPC. Os nomes já usam `ID_UNKNOWN` (gravador) e o manifesto já grava `UNKNOWN`.
- **R-3 (P1, VM):** pesagem de animais sem brinco: só por horário, sempre com `conferido_por` do operador (W-1).
- **R-4 (P1, HW):** validar o LD2450 com animais, incluindo a separação do curral vizinho e o alcance útil de 8 m.
- **R-5 (P1, HW):** validar a saída por tempo em campo (valor de 3 s é provisório).


## Atualização 2026-12-01 (decisões e diagnóstico)

- **Antena FM-503:** 5 dBi (`RFID_ANTENA_GANHO_DBI`). Feito.
- **SSD USB:** detecção e fallback para cartão SD (`pmz3d/armazenamento.py`, `--out auto`). Feito e testado; falta verificar no Pi com SSD real.
- **Jetson:** fora do M1.
- **Lentes:** ao longo do eixo maior do pórtico, não longe do corredor.
- **Diagnóstico do Pi (novo, P0):** subtensão ativa (`throttled=0x50005`); "câmera parou" 18 vezes no log, sempre seguido de reinício. Trocar a fonte antes de qualquer ajuste de software.
- **Pi, pendente:** aplicar `pmz3d/` com `--out auto` (exige reinício do servidor, com coleta parada).

## Rodada final (2026-12-01): o que ficou pronto na VM

- **LiDAR TOFSense (G-5):** `pmz3d/lidar.py` decodifica o quadro (protocolo do exemplo do fabricante), classifica piso e animal e gera eventos do ciclo. Testes em `tests/test_lidar.py`. Falta testar com o sensor no Pi.
- **Bateria (E-1, E-2):** `pmz3d/adc.py` (ADS1115) e `pmz3d/bateria.py` (monitor em segundo plano, desligado até o divisor ser montado). `BATERIA_DESLIGA_SO` fica desligado.
- **Desligamento seguro (E-2):** `TofCamera.close()` agora usa `encerra_com_seguranca`, acionado pelo SIGTERM.
- **Diagnóstico do Pi:** o painel mostra subtensão (agora e já ocorrida) e a hora e o código da última queda da câmera.
- **Ciclo ligado aos registros (G-1, G-2):** `pmz3d/lote.py` abre e fecha as passagens do ciclo e grava os campos no manifesto; a ligação entre passagens é corrigida no arquivo quando a seguinte abre.
- **Simulador (G-8):** `pmz3d/simulador.py` com cinco cenários, inclusive dois animais sem brinco. Serve de regressão (T-2 parcial: não há replay de passagens reais).
- **Pesagem (W-1, W-2, W-3):** `tools/pesagem.py` com `indice`, `relatorio` e `conferir`. Horário do CSV é local do Pi (America/Sao_Paulo).
- **API de passagens (M2-1):** `/api/passagens`, registros validados contra o esquema (`pmz3d/esquema.py`). Confiança sai como null até ser medida.
- **Linha de base (Q-5):** 160 mm nos metadados de cada passagem.
- **Deploy (O-2):** `deploy/atualizar.sh` não para o servidor se houver gravação em curso; `--forcar` para forçar. Testado com comandos falsos.
- **Manual e ata (X-3, X-4):** `docs/operador.md` e `docs/ata_decisoes.md`.
- **README (X-1):** módulos novos listados.

**Não feito e por quê:**

- X-2 (correções no `ideia.md`): o arquivo é seu e não rastreado; não o alterei.
- T-3 (cobertura): o `coverage` não está instalado na VM.
- M-4, M-5, M-11 medidos no Pi: precisam do sensor e do equipamento.
- Parsers do LD2450 e da GXIVISION: sem protocolo do fabricante (o LD2450 e a GXIVISION não vieram com biblioteca).
- Integração de LiDAR, radar e RFID no servidor: os eventos existem, mas falta a fonte de sensores no Pi.
- Verificar o `atualizar.sh` no Pi real.

- **Radar HLK-LD2450 (G-4):** `pmz3d/radar.py` decodifica o relatório de alvos (30 bytes, convenção de sinal do fabricante), monta os comandos de configuração e gera eventos de alvo no corredor. Testes em `tests/test_radar.py`. Falta testar com o sensor no Pi e confirmar o sinal de y com um alvo conhecido.
- **Leitor RFID FM-503 (G-3):** `pmz3d/fm50x.py` implementa o protocolo ASCII (CRC GENIBUS, leitura única e múltipla, região, potência, baud). A trava de antena vale desde a construção. Testes em `tests/test_fm50x.py`. Novas decisões: região US (915–928 MHz), baud 115200 recomendado, potência de partida PROPOSTA (25 dBm) a confirmar com a Anatel. Sem RSSI no protocolo: RF-06 com filtro por RSSI não é possível. Falta testar com o leitor no Pi e avaliar o GPIO como gatilho (não testado pela biblioteca).
- **Integração sensores -> ciclo (G-1, G-8):** `pmz3d/sensores.py` com threads leitoras, consumidora e tick. Ligado no `server.py` atrás de `SENSORES_HABILITADOS` (desligado). Testes em `tests/test_sensores.py`. Falta ligar no Pi e confirmar as portas seriais (`SENSOR_PORTA_*`, propostas).
