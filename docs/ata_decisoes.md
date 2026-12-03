# Ata das decisões de campo (2026-12-01)

Decisões tomadas pelo usuário, com a pergunta e a resposta registrada. Quando a decisão muda
algo já aprovado pela equipe, isso está indicado.

| # | Tema | Decisão |
|---|---|---|
| 1 | Plataforma do coletor no M1 | Pi 4 no campo |
| 2 | Antena do leitor FM-503 | 5 dBi (`RFID_ANTENA_GANHO_DBI`) |
| 3 | Deploy no Pi (rotação de log e iniciar.sh) | Feito, com reinício do servidor |
| 4 | Branch e PR | Branch `trabalho/ciclo-sem-rfid`, PR #1 |
| 5 | Saída sem fronteira (`SAIDA_CICLO_S`) | 5 s |
| 6 | Fila sem RFID e sem fronteira | Marcar ambígua para conferência |
| 7 | Gatilho | Radar, LiDAR e câmera juntos, se for plausível (validar em campo) |
| 8 | Radar HLK-LD2450 | Usar e validar com animais |
| 9 | Janela da pesagem | Mesmo dia |
| 10 | Linha de base GXIVISION | 160 mm |
| 11 | Jetson Nano + ZED | **Adiado para depois do M1** (muda a decisão C1 da equipe) |
| 12 | Arduino | Não usar no M1; bateria por ADC I2C (ADS1115) |
| 13 | Energia | Bateria de backup (decisão C13 da equipe) |
| 14 | Armazenamento | SSD USB quando conectado; sem SSD, cartão SD |
| 15 | Pastas das passagens | `Data/ID_EPC_hora` |
| 16 | Retenção | Sem apagar automático |
| 17 | Dados dos 27 animais | Reaproveitar (aguarda acesso aos arquivos) |
| 18 | Plataforma do M2 | Decidir depois |
| 19 | Homologação Anatel | Mais tarde |
| 20 | Lentes da GXIVISION | Ao longo do eixo maior do pórtico, não longe do corredor |

## Decisões que ainda dependem de você

- Valor exato do ganho da antena: a faixa era 2 a 5 dBi; usado 5 dBi.
- Confirmar que a dupla de lentes fica alinhada ao eixo maior do pórtico (Q2 do ideia.md).
- Validar em campo: radar com animais, tempo de saída de 5 s, gatilho combinado.
- Fonte de energia do Pi (causa provável das quedas da câmera).
