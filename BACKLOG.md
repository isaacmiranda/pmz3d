# Backlog do PMZ3D

Revisado em 2026-12-01 contra o código e os commits (última revisão: commit do sensor de saúde e da GXIVISION).

**Status:** ✅ feito e testado na VM · 🟡 feito em parte · ⏳ depende do Raspberry · 🔧 depende de hardware · 🧑 depende de decisão ou de você · ⬜ não iniciado

**Prioridade:** P0 bloqueia a coleta em campo; P1 necessário para o M1; P2 desejável; P3 do M2.

Testes: `bash tools/verifica.sh` (suíte Python, teste JS e lint). Última execução: 221 testes, todos passando.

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
| G-12 | Fonte estéreo real (V4L2, JPEG bruto) | ⬜ | P1 | Depende de confirmar `CAP_PROP_CONVERT_RGB=0` com a câmera. Se não funcionar, ler o dispositivo direto ou recodificar a 95. |
| G-9 | Gatilho sem RFID e saída por tempo | ✅ | P0 | `SAIDA_CICLO_S` = 5 s, decidido. Testado com animal sem brinco. |
| G-10 | Arduino | ✅ | P2 | Decidido: não usado no M1. |
| G-11 | Alerta de sensor sem dados (O-5) | ✅ | P1 | `pmz3d/saude.py`, aparece no painel. Teste RFID: resposta sem tag conta como "vivo". |

## 3. Captura, armazenamento e formato

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| C-1 | Pasta `Data/ID_EPC_hora` (decisão 15) | ⬜ | P1 | Hoje o gravador sempre usa `ID_UNKNOWN_<hora>` (`gravador.py`). Falta usar o EPC quando houver leitura. |
| C-2 | Orçamento por passagem (≤ 100 MB, A-3) | ⏳ | P1 | Medir com dados reais no Pi. |
| C-3 | Exportar `.mp4` no PC | ⬜ | P2 | Os JPEG originais são o formato de gravação (decisão C4). |
| C-4 | `fsync` ao fechar arquivos | ✅ | P0 | `gravador._finaliza`. |
| C-5 | SSD USB com cartão SD de reserva | 🟡 | P1 | Código e testes: ✅. Falta testar com SSD real no Pi (⏳). Ao conectar com o servidor já ligado, só é usado depois de reiniciar. |
| C-6 | Rotação do `servidor.log` | ✅ | P1 | `deploy/rotaciona_log.sh`, aplicado no Pi. |
| C-7 | Retenção manual | ✅ | P2 | `tools/retencao.py`; sem apagar automático (decisão 16). |
| C-8 | Verificação periódica dos `.gz` | ⬜ | P2 | CRC32 já é conferido na compactação; falta rotina periódica. |
| C-9 | Índice diário | 🟡 | P1 | `tools/pesagem.py indice` cria o índice de pesagem; o índice geral de passagens não existe. |
| C-10 | Quadros estéreo no formato B | ✅ | P1 | Um `estereo.bin` por passagem, com índice. Sem recodificação. Testado com queda de energia simulada. |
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
| W-1 | Conferência do operador | 🟡 | P1 | Pela ferramenta `tools/pesagem.py conferir`. Não há tela na página. |
| W-2 | Relatório de pendências | ✅ | P1 | `tools/pesagem.py relatorio`. |
| W-3 | Associação no índice | 🟡 | P1 | `tools/pesagem.py indice` associa por brinco e por horário. `tools/passagens.py indice -p` ainda só associa por brinco. |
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
| X-2 | Correções no `ideia.md` (C5, C11, C14) | 🧑 | P1 | Arquivo seu, não rastreado. Não alterado sem autorização. |
| X-3 | Manual do operador | ✅ | P1 | `docs/operador.md`. Atualizar quando os sensores entrarem. |
| X-4 | Ata das decisões | ✅ | P1 | `docs/ata_decisoes.md`. |
| X-5 | Roteiro de bancada | ✅ | P1 | `docs/bancada.md` e `tools/sondagem.py`. |

## 11. Qualidade e infraestrutura

| ID | Item | Status | Prio | Observação |
|---|---|---|---|---|
| T-1 | Verificação única (`tools/verifica.sh`) | ✅ | P1 | |
| T-2 | Replay de passagens reais | 🟡 | P2 | Cenários simulados cobrem a regressão. Replay de dados reais depende de Q-8. |
| T-3 | Cobertura | ⬜ | P2 | `coverage` não está instalado na VM. |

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

1. **Na VM:** nada crítico pendente. Opcional: C-1 (nome da pasta com EPC), T-3 (cobertura) e a tela de conferência de pesagem.
2. **No Pi, com você:** Q-1 (focal), C-2 (orçamento por passagem), M-1 a M-3 (FPS e perdas), SSD real (C-5), fonte nova (E-6) e O-1.
3. **Na bancada, com os sensores:** `docs/bancada.md`, em ordem: LiDAR, radar (sinal de y), RFID (potência e Anatel).
4. **Decisões pendentes:** D-B, D-C e Q-2.

## Repositório de referência GXIVISION (estudo, 2026-12-01)

Fonte: github.com/Mike-chunsheng/GXIVISION-BinocularCamera, branch `master` (arquivos grandes em Git LFS, baixados pela API do LFS). Pontos que mudam o backlog:

- **Layout confirmado:** quadro 2560×720 lado a lado, lentes de 1280×720 (`StereoCapture/cap.py`).
- **Tamanho medido:** cada lente em JPEG pesa cerca de 198 kB (qualidade 95). Par de ~400 kB; o SSD recomendado passa a 512 GB para duas sessões (ver `docs/dimensionamento_ssd.md`).
- **Calibração é por unidade:** a matriz da câmera, a distorção e a translação `T` (baseline de cerca de 86 mm no exemplo) são do módulo deles. **A nossa unidade precisa de calibração própria** com o tabuleiro `02-Binocular camera calibration board.jpg`. A linha de base de 160 mm que gravamos só vale se a unidade estiver nessa configuração (Q-5 precisa de conferência, 🔧).
- **Dependência confirmada no Pi:** o OpenCV 4.10 do Pi tem `cv2.ximgproc` (filtro guiado e WLS do `DepthMap-SGBM/main.py`).
- **Parâmetros de referência para estudo:** SGBM com `numDisparities=128`, `blockSize=3`, filtro WLS com λ=80000, e filtro guiado (raio 8, eps 1000). Usar como ponto de partida, não como valor final.
- **Pendência nova (P1):** calibrar a unidade com o tabuleiro e conferir a linha de base (T) contra os 160 mm.

## Avanço sem hardware (2026-12-01, rodada estéreo)

- Formato B implementado (`pmz3d/estereo_arquivo.py`) e ligado à passagem (`pmz3d/estereo_gravacao.py`), com fonte de JPEG bruto ainda não verificada.
- Extração por lente para treino (`tools/estereo.py`), com PNG por padrão.
- Calibração por tabuleiro (`tools/calibra_estereo.py`), testada com tabuleiro sintético.
- Medido: sensibilidade do casamento estéreo à compressão JPEG (teste sintético, em `docs/dimensionamento_ssd.md`).
- Confirmado pelo repositório de referência: tabuleiro 9×6, layout lado a lado, OpenCV do Pi com `ximgproc`.
