# Backlog do PMZ3D

Revisado em 2026-12-01, último commit `de7e7b5`, branch `trabalho/ciclo-sem-rfid` (PR #1 aberto contra `main`). Pi com esse código (deploy feito via `deploy/atualizar.sh`).

## Retomada rápida

- **Verificação:** `bash tools/verifica.sh` → 240 testes Python, teste JS e lint, todos passando.
- **Cobertura:** 77% (medido em 2026-12-01 com `coverage` num venv fora do repositório).
- **Pi (192.168.0.16):** servidor no ar com a câmera **desligada** por padrão; sensores **desligados** (`SENSORES_HABILITADOS = False`); gravação estéreo ligada ao servidor mas **desligada** (`ESTEREO_HABILITADO = False`). Código do Pi está em `c6e11a8`; `de7e7b5` ainda não foi publicado no Pi.
- **GXIVISION no Pi (2026-12-02):** câmera USB (`1bcf:c001`, VNV). Caminho estável `/dev/v4l/by-id/usb-VNV_USB_Camera-video-index0` (o `/dev/videoN` muda ao reconectar). Com MJPG + 2560x720 + `CONVERT_RGB=0`: 90 quadros JPEG válidos, 0 rejeitados, ~21 fps, ~530 kB por quadro. Fonte do Pi OK (`throttled=0x0`). Publicado no Pi (commit `a714a1d` + caminho estável). Ensaio ponta a ponta no Pi: gravação, índice, corte no limite e decodificação 2560×720 ✅. Gravação real a ~15 fps. Causa medida: a exposição automática da GXIVISION reduz o fps (leitura sozinha ~15 fps, CPU 3%; gravar no SD não muda o fps). Exposição manual testada e removida (não confiável; imagem quase preta). A captura usa exposição automática. A taxa de quadros é uma questão de luz: o teste de 15 fps foi no escuro. Falta: medir ao ar livre com `tools/mede_estereo.py` (ao sol e nublado), e reconexão automática da câmera.
- **Próximo passo:** `ESTEREO_HABILITADO` continua `False`. Ligar no cartão SD (1,4 GB livres) enche o disco em ~4 passagens de 300 MB. Ligar depois de montar o SSD (C-5). Nesse meio tempo, medir o SSD com gravação estéreo.
- **ToF resolvida (2026-12-02):** faltava o módulo `i2c-dev` (sem `/dev/i2c-10`, o SDK falha). Carregado com `modprobe i2c-dev` e persistido em `/etc/modules-load.d/i2c-dev.conf`. Baseline: ToF sozinha 30,1 fps, 0 perdidos.
- **Ensaio simultâneo (2026-12-02): ToF 30,0 fps, 0 perdidos, mas o estéreo gravou 0 quadros.** A GXIVISION reenumerou 154 vezes desde o boot (`throttled=0x50000`: subtensão desde o boot). Com só a GXIVISION o `throttled` era 0x0. Suspeita forte: fonte insuficiente para ToF (3,5 W) + GXIVISION + Pi. Trocar a fonte (5 V / 3 A) e repetir o ensaio. Também: o log do ensaio não mostrou a falha de abertura do estéreo; investigar.
- **Ensaio simultâneo, 2º (2026-12-02, após reconectar a GXIVISION):** estéreo gravou 471 quadros em 39,4 s (11,9 fps, 490 kB por quadro, índice e metadata conferem). ToF 30,0 fps, mas **252 quadros perdidos** (antes 0). Com `throttled=0x50000`, o estéreo e a ToF competem por CPU, USB e SD. Repetir após trocar a fonte.
- **Visão da GXIVISION no painel (2026-12-02):** imagem reduzida 640x180 (`/api/estereo.jpg`), sob demanda: a câmera abre quando a página pede e fecha após 15 s sem pedidos (medido no Pi). Modo tempo real a 400 ms, resumo a 3 s. Com a gravação estéreo ligada, a visão reaproveita os quadros da gravação durante a passagem (não testado: depende da fonte nova).
- **Câmera GXIVISION:** 9 desconexões USB desde o boot (4 no início da tarde). A fonte estéreo agora reabre a câmera sozinha (`FonteReconectavel`, testada com câmera falsa e 90 s no Pi sem queda). Falta testar a reabertura com queda real.
- **Ensaio simultâneo:** `tools/ensaio_simultaneo.py` liga o estéreo só nessa execução (`--sem-estereo` para a linha de base). Pronto para rodar quando a ToF abrir.
- **Não fazer sem autorização:** alterar `ideia.md` (arquivo do usuário, não rastreado); commitar `CLAUDE.md`.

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
