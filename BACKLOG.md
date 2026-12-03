# Backlog do PMZ3D

Revisado em 2026-12-02, último commit `0c1eae4`, branch `trabalho/ciclo-sem-rfid` (PR #1 aberto contra `main`). Pi com esse código (deploy feito via `deploy/atualizar.sh`).

## Retomada rápida (estado em 2026-12-02)

- **Verificação:** `bash tools/verifica.sh` → 257 testes Python, teste JS e lint, todos passando.
- **Branch:** `trabalho/ciclo-sem-rfid`, último commit `0c1eae4`. Publicado no Pi com `deploy/atualizar.sh`.
- **Pi (192.168.0.16):** servidor normal no ar, câmera ToF **desligada** por padrão, sensores **desligados**, gravação estéreo **desligada** (`ESTEREO_HABILITADO = False`). Visão da GXIVISION no painel: sob demanda, funciona.
- **ToF:** funcionando desde 2026-12-02 (faltava o módulo `i2c-dev`, carregado e persistido). Linha de base: 30,1 fps, 0 perdidos.
- **GXIVISION:** caminho estável `/dev/v4l/by-id/usb-VNV_USB_Camera-video-index0`. Captura MJPG 2560×720 sem recodificação, 0 quadros rejeitados. Taxa depende da luz: ~15 fps no escuro, ~22 fps medidos em outro momento; ao sol ainda não medido. Exposição automática (a manual foi removida). Reconexão automática implementada, sem queda real testada.
- **Ensaios simultâneos (ToF + GXIVISION):** 1º: estéreo sem quadros (câmera caindo). 2º: estéreo com 471 quadros, mas ToF com 252 perdidos. Causa provável: alimentação. Ver a seção de alimentação em `docs/hardware.md`.
- **Decisão de alimentação (2026-12-02):** a ToF é alimentada pelos pinos de 5 V e GND do Raspberry. Ela puxa ~0,7 A (3,5 W) direto da entrada do Pi. Pedido: fonte oficial de 3 A para o conjunto, e para o campo, **fonte separada de 5 V para a ToF com GND comum**, isolando o 5 V da ToF do cabeçalho do Pi.
- **Armazenamento:** `ESTEREO_HABILITADO` continua `False`. O cartão SD tem ~1,4 GB livres (enche em ~4 passagens de 300 MB). Ligar a gravação estéreo depende do SSD (C-5) e da fonte nova.
- **Wi-Fi do Pi:** `AlertAlergo` e `pmz3d` cadastradas com autoconexão (além da rede atual `ACESSEWEB_LAN_323`). A troca automática entre redes ainda não foi testada.

### Checklist para depois da troca de fonte
1. Medir a tensão no pino 2 (5 V) e no pino 6 (GND) com a ToF ligada e a gravação rodando: mínimo ~4,8 V. Se cair, a fonte separada da ToF é necessária.
2. `vcgencmd get_throttled` deve ficar em `0x0` durante o ensaio.
3. Ensaio simultâneo com `tools/ensaio_simultaneo.py` e `--sem-estereo` antes (linha de base): comparar perdidos da ToF com e sem estéreo.
4. Medir o estéreo ao sol e nublado com `tools/mede_estereo.py`.
5. Só então decidir `ESTEREO_HABILITADO = True` (com SSD conectado ou ciente do limite do cartão SD).

### Decisões que continuam abertas (pedem o usuário)
- Economia do estéreo no modo PARADO (hoje só a ToF reduz a taxa).
- Potência do RFID (D-C) e eixo da lente (D-B), ver seção 1.

**Status:** ✅ feito e testado na VM · 🟡 feito em parte · ⏳ depende do Raspberry · 🔧 depende de hardware · 🧑 depende de decisão ou de você · ⬜ não iniciado

**Prioridade:** P0 bloqueia a coleta em campo; P1 necessário para o M1; P2 desejável; P3 do M2.

Testes: `bash tools/verifica.sh` (suíte Python, teste JS e lint). Última execução: 240 testes, todos passando.

## 1. Decisões (todas as perguntas de 2026-12-01 foram respondidas)

Registro completo em `docs/ata_decisoes.md`. Ainda abertas:

| ID | Decisão | Status | Prio |
|---|---|---|---|
| D-A | Valor exato do ganho da antena (usado: 5 dBi) | 🟡 confirmar | P1 |
| D-B | Eixo da lente GXIVISION alinhado ao eixo maior do pórtico (Q2) | 🧑 confirmar | P1 |
| D-C | Potência do RFID (25 dBm proposta) dentro do limite de EIRP da Anatel | 🧑 | P0 |
| D-D | Plataforma do M2 (Pi 4 + Coral ou Pi 5 + Hailo) | 🧑 depois | P3 |
| D-E | Homologação Anatel | 🧑 mais tarde | P2 |
| D-F | Desligar o SO com bateria baixa (`BATERIA_DESLIGA_SO`, desligado) | 🧑 | P2 |

## 2. Sensores e integração

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| G-1 | Ciclo do lote ligado ao servidor | 🟡 | P0 | `pmz3d/sensores.py` + `server.py`, atrás de `SENSORES_HABILITADOS` (desligado). Não testado com sensores. |
| G-2 | Campos do ciclo no manifesto | ✅ | P0 | `campos_para_manifesto`; ligação anterior/seguinte corrigida no arquivo (`pmz3d/lote.py`). |
| G-3 | Leitor FM-503 | 🟡 | P0 | Protocolo, CRC, região US e trava de antena: ✅. Falta testar no Pi (🔧). GPIO como gatilho: ⬜ (biblioteca não testou). |
| G-4 | Radar HLK-LD2450 | 🟡 | P0 | Decodificador e comandos: ✅. Sinal de y a confirmar na bancada (🔧). |
| G-5 | LiDAR TOFSense-F2 | 🟡 | P1 | Decodificador e classificação: ✅. Modelo a confirmar na etiqueta (🔧). |
| G-6 | Estéreo GXIVISION | 🟡 | P1 | `pmz3d/estereo.py` (separa lentes, defasagem), `pmz3d/estereo_arquivo.py` (formato B: registros JPEG com índice, recuperável após queda de energia), `pmz3d/estereo_gravacao.py` (grava durante a passagem): ✅. Ferramenta `tools/estereo.py` extrai PNG/JPEG por lente: ✅. **Não ligado à câmera**: falta a fonte real (⬜) e confirmar que o OpenCV entrega o JPEG bruto com `CAP_PROP_CONVERT_RGB=0` (🔧). |
| G-7 | Sincronia entre sensores (≤ 20 ms, A-7) | 🟡 | P1 | Conferência dentro do estéreo: ✅. Entre sensores diferentes: 🔧. |
| G-8 | Eventos simulados | ✅ | P1 | `pmz3d/simulador.py`, cinco cenários. |
| G-12 | Fonte estéreo real (V4L2, JPEG bruto) | 🟡 | P1 | Ligada ao servidor atrás de `ESTEREO_HABILITADO = False` (`server.inicia_estereo`), com `abre_captura_v4l2` e validação SOI/EOI (quadros recusados ficam em `rejeitados`). Testada com dublês. Confirmado no Pi (2026-12-02): MJPG + 2560x720 + `CONVERT_RGB=0` entrega JPEG válido (0 rejeitados), dispositivo `/dev/video0`. Falta: ligar `ESTEREO_HABILITADO` com autorização e medir o servidor com a gravação ligada. |
| G-9 | Gatilho sem RFID e saída por tempo | ✅ | P0 | `SAIDA_CICLO_S` = 5 s, decidido. Testado com animal sem brinco. |
| G-10 | Arduino | ✅ | P2 | Decidido: não usado no M1. |
| G-11 | Alerta de sensor sem dados (O-5) | ✅ | P1 | `pmz3d/saude.py`, aparece no painel. Teste RFID: resposta sem tag conta como "vivo". |

## 3. Captura, armazenamento e formato

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| C-1 | Pasta `Data/ID_EPC_hora` (decisão 15) | ⬜ | P1 | Hoje o gravador sempre usa `ID_UNKNOWN_<hora>` (`gravador.py`). Falta usar o EPC quando houver leitura. |
| C-2 | Orçamento por passagem: **decidido 2026-12-02: ~300 MB** (antes 100 MB, A-3 de `ideia.md`) | 🟡 | P1 | Medido: ~530 kB/quadro a 2560x720, ~21 fps (~11 MB/s). 300 MB ≈ 27 s. Limite aplicado e testado no Pi (`ESTEREO_LIMITE_PASSAGEM_MB = 300`; corte com 2 MB confirmado: arquivo fica abaixo do limite). Falta: medir passagem real. |
| C-3 | Exportar `.mp4` no PC | ⬜ | P2 | Os JPEG originais são o formato de gravação (decisão C4). |
| C-4 | `fsync` ao fechar arquivos | ✅ | P0 | `gravador._finaliza`. |
| C-5 | SSD USB com cartão SD de reserva | 🟡 | P1 | Código e testes: ✅. Falta testar com SSD real no Pi (⏳). Ao conectar com o servidor já ligado, só é usado depois de reiniciar. |
| C-6 | Rotação do `servidor.log` | ✅ | P1 | `deploy/rotaciona_log.sh`, aplicado no Pi. |
| C-7 | Retenção manual | ✅ | P2 | `tools/retencao.py`; sem apagar automático (decisão 16). |
| C-8 | Verificação periódica dos `.gz` | ⬜ | P2 | CRC32 já é conferido na compactação; falta rotina periódica. |
| C-9 | Índice diário | 🟡 | P1 | `tools/passagens.py indice -p` agora cruza pesagem por brinco ou por horário, com conferência. Índice diário por data ainda não existe. |
| C-10 | Quadros estéreo no formato B | ✅ | P1 | Um `estereo.bin` por passagem, com índice. Sem recodificação. Testado com queda de energia simulada. Contagem registrada no manifesto (`estereo.quadros`). |
| C-11 | Extração dos quadros no PC | ✅ | P2 | `tools/estereo.py listar/extrair/video`. MP4 só no PC, com ffmpeg. |

## 4. Calibração e qualidade dos dados

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| Q-1 | Focal em duas distâncias (180 e 280 mm) | ⏳ | P0 | Medição sua no Pi. Ferramenta pronta (`calibracao.comparar`). |
| Q-2 | Unidade da confiança e quantização | 🧑 | P1 | Sem unidade documentada. |
| Q-3 | Limiares PARADO e MOVIMENTO | ⏳ | P1 | Precisa de gravações reais. |
| Q-4 | "Animal inteiro no quadro" (A-13) | 🟡 | P1 | Indicador existe no manifesto (`validade`). Calibração com dados reais: ⏳. |
| Q-5 | Linha de base da GXIVISION (160 mm) | ✅ | P1 | Gravada em cada manifesto (`estereo.baseline_mm`). |
| Q-6 | Gabarito geométrico (erro < 5 cm) | 🔧 | P1 | Precisa de gabarito físico. |
| Q-9 | Calibração da unidade GXIVISION com o tabuleiro 9×6 | 🔧 | P1 | `tools/calibra_estereo.py` pronto e testado com tabuleiro sintético. Tabuleiro de 9×6 cantos internos confirmado na imagem de referência. Falta fotografar o tabuleiro com a unidade e conferir |T| contra os 160 mm. |
| Q-7 | Direção dos 90° da lente | 🧑 | P1 | Ver D-B. |
| Q-8 | Reaproveitar dados dos 27 animais | 🧑 | P2 | Aguarda acesso aos arquivos. |

## 5. Pesagem e associação

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| W-1 | Conferência do operador | ✅ | P1 | Cartão **Conferência da pesagem** na página (`pmz3d/conferencia.py`, `static/js/conferencia.js`) e `tools/pesagem.py conferir`. Depende do arquivo `pesagens.csv` na pasta do sistema. |
| W-2 | Relatório de pendências | ✅ | P1 | `tools/pesagem.py relatorio`. |
| W-3 | Associação no índice | ✅ | P1 | `tools/passagens.py indice -p` e `tools/pesagem.py indice` usam a mesma regra (`pmz3d/pesagem.py`). |
| W-4 | Janela de mesmo dia | ✅ | P1 | Decisão 9. |
| W-5 | Dataset de 50 passagens válidas | ⬜ | P1 | Depende da coleta em campo. |

## 6. Métricas de aceite (aceite | meta, decisões C6 e C7)

| ID | Métrica | Limite | Status | Observação |
|---|---|---|---|---|
| M-1 | FPS estéreo | > 10 \| ≥ 15 | ⏳ | Estéreo não está gravando (G-6). |
| M-2 | FPS ToF | > 5 \| ≥ 10 | ⏳ | Medição no Pi. |
| M-3 | Quadros perdidos em 30 min | ≤ 10% \| < 1% | ⏳ | Medição no Pi. |
| M-4 | Latência gatilho → gravação | < 1,5 s | ⏳ | Medir no Pi. |
| M-5 | Arquivos gravados em < 5 s | — | ⏳ | Medir no Pi. |
| M-6 | RAM em pico ≤ 90% | — | ⏳ | Medir no Pi. |
| M-7 | Boot ≤ 90 s | — | ⏳ | Medir no Pi. |
| M-8 | Leitura do brinco na 1ª passagem ≥ 80% | — | 🔧 | Precisa do leitor. |
| M-9 | Autonomia em repouso > 3 h | — | 🔧 | Precisa da bateria. |
| M-10 | Queda de energia sem corromper o SO | — | ⏳ | Teste de bancada no Pi. |
| M-11 | Descarte de repetidos sem perda de captura | — | ⏳ | Cobertura parcial nos testes do gatilho; medir no Pi. |

## 7. Energia e robustez

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| E-1 | Leitura da bateria (ADS1115) | 🟡 | P1 | Driver e monitor: ✅. Divisor resistivo e teste: 🔧. Desligado (`BATERIA_ADC_HABILITADA`). |
| E-2 | Desligamento seguro | ✅ | P0 | `encerra_com_seguranca` no `TofCamera.close()` (SIGTERM e Ctrl+C). |
| E-3 | Corte das câmeras no repouso (MOSFET/relé) | 🔧 | P2 | Não iniciado. |
| E-4 | CPU em baixo clock no repouso | ⏳ | P2 | `cpufreq` no Pi. |
| E-5 | Energia para os cenários 2 e 3 | 🧑 | P2 | Decisão C13. |
| E-6 | Alerta de subtensão e causa das quedas | ✅ | P0 | Painel mostra subtensão (agora e já ocorrida) e a última queda da câmera. Causa provável: fonte. |

## 8. Provisionamento e operação

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| O-1 | Provisionar um Pi recém-formatado | ⏳ | P1 | `tests/test_provisiona.py` valida a sequência com comandos falsos. |
| O-2 | `deploy/atualizar.sh` | ✅ | P2 | Testado com comandos falsos e usado no Pi. Não checa se a câmera estava ligada: o reinício a desliga. |
| O-3 | Versões fixadas | 🟡 | P1 | `deploy/versoes-pi.txt` (Python, numpy, OpenCV, Arducam). Sem `pyproject` de dependências. |
| O-4 | `.gitignore` | ✅ | P1 | |
| O-5 | Alerta de sensor sem dados | ✅ | P1 | Ver G-11. |
| O-6 | Conferir layout e transição do modo resumo | 🧑 | P1 | Pelo navegador. |
| O-7 | Câmera nasce desligada; botão Ligar/Desligar | ✅ | P0 | Testado no Pi. |
| O-8 | Botões de captura habilitados depois de ligar a câmera | ✅ | P0 | Corrigido em `ab2c124`; regra testada em JS. |
| O-9 | Aviso no lugar da imagem com a câmera desligada | ✅ | P0 | Antes, quadro quebrado. Agora "Câmera desligada" e nenhuma imagem pedida. Publicado no Pi. |
| O-10 | Alerta "câmera sem quadros" só com a câmera ligada | ✅ | P0 | Antes aparecia com a câmera desligada. Publicado no Pi. |
| O-11 | Tabela de passagens com rolagem no celular | ✅ | P1 | Antes cortava colunas. Verificado só pelo HTML servido; falta conferir no celular (🧑). |

## 9. Segurança, conformidade e ambiente

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| S-1 | Trava: sem antena não liga o RFID | ✅ | P0 | `rfid.exige_antena` e `FM50x`. |
| S-2 | Notas de segurança dos emissores ópticos | 🟡 | P1 | `docs/seguranca.md`. Classe do laser a confirmar no datasheet (🔧). |
| S-3 | Homologação Anatel | 🧑 | P2 | Ver D-E. |
| S-4 | Invólucro contra poeira e chuva | 🔧 | P2 | |
| S-5 | Faixa de temperatura 0–50 °C | 🔧 | P2 | |

## 10. Documentação

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| X-1 | README com os módulos novos | ✅ | P1 | |
| X-2 | Correções no `ideia.md` (C5, C11, C14) | ✅ | P1 | As três já estão registradas na tabela de conflitos (seção 14) como correções de fato. Nenhuma alteração no arquivo foi necessária. |
| X-3 | Manual do operador | ✅ | P1 | `docs/operador.md`. Atualizar quando os sensores entrarem. |
| X-4 | Ata das decisões | ✅ | P1 | `docs/ata_decisoes.md`. |
| X-5 | Roteiro de bancada | ✅ | P1 | `docs/bancada.md` e `tools/sondagem.py`. |

## 11. Qualidade e infraestrutura

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| T-1 | Verificação única (`tools/verifica.sh`) | ✅ | P1 | |
| T-2 | Replay de passagens reais | 🟡 | P2 | Cenários simulados cobrem a regressão. Replay de dados reais depende de Q-8. |
| T-3 | Cobertura | ✅ | P2 | 77% do código (`pmz3d` e `tools`, medido antes dos 6 testes de retenção incluídos depois). Medido com `coverage` num ambiente virtual fora do repositório. Módulos com menos cobertura: `camera.py` (67%, o caminho da câmera), `rotas.py` (63%), `gravador.py` (76%), `tools/calibra_objeto.py` (0%). |

## 12. M2

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| M2-1 | Esquema JSON da passagem (P-7) | ✅ | P2 | `/api/passagens` valida contra o esquema. Confiança sai `null` até ser medida. |
| M2-2 | Segmentação com YOLO (IoU ≥ 0,60) | ⬜ | P3 | Depende de dados. |
| M2-3 | Costura temporal (≤ 15%) | ⬜ | P3 | |
| M2-4 | Estimativa de peso (erro ≤ 15%) | ⬜ | P3 | |
| M2-5 | Licença do modelo de profundidade | 🧑 | P3 | Só o Depth Anything V2 Small é Apache 2.0. |
| M2-6 | Quantização com verificação de precisão | ⬜ | P3 | |

## Próximos passos

### Feito nesta rodada (2026-12-01, última)

- Associação por horário unificada em `tools/passagens.py` (W-3).
- Conferência da pesagem na página, com rota e teste (W-1).
- Cobertura medida: 77% (T-3).
- Testes de segurança da retenção (`tools/retencao.py`).
- Quadros estéreo no manifesto (`estereo.quadros`).
- Não feito por decisão: nome da pasta com o EPC (C-1). A abertura da passagem acontece antes da leitura RFID, e renomear depois conflita com a escrita. O EPC já vai para o manifesto.

### Depende da câmera ou dos sensores

- Confirmar `CAP_PROP_CONVERT_RGB = 0` (bancada 4a) e ligar a gravação estéreo ao servidor.
- Calibrar a unidade GXIVISION (bancada 4b) e conferir a linha de base.
- Medir tamanho do par, FPS e perdas no Pi (M-1 a M-3, C-2).
- Sensores: `docs/bancada.md`, na ordem: LiDAR, radar (sinal de y), RFID (potência e Anatel).
- Provisionamento num cartão novo (O-1) e SSD real (C-5).

### Decisões que são suas

- D-B e D-C (eixo da lente e potência do RFID).
- Q-2 (unidade da confiança).
- D-F (desligar o SO com bateria baixa).
