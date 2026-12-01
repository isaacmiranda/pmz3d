# Hardware do PMZ3D (M1)

Dispositivos confirmados pelo usuário, com o papel de cada um no sistema.

| Dispositivo | Especificação informada | Papel | Estado |
|---|---|---|---|
| Arducam ToF (profundidade) | 3,5 W, modo 4 m | Nuvem de profundidade; gatilho por presença (`gatilho.py`) | Funcionando no Pi |
| GXIVISION estéreo | Módulo USB de visão estéreo 3D 720P, lente dupla, 2560×720 a 30 fps, mesmo quadro sincronizado, linha de base ajustável, lente 3 mm / 90° | Nuvem estéreo; referência geométrica | Driver pendente (G-6) |
| HLK-LD2450 | Radar de 24 GHz, detecção de corpo humano e trajetória, alcance de 8 m | Gatilho antecipado (aproximação) e trajetória; abre passagem | Driver pendente (G-4) |
| TOFSense-F2 | LiDAR | Detecta o piso entre animais (fronteira da fila) e confirma presença | Driver pendente (G-5) |
| Fonkan FM-503 | Leitor UHF, 915–928 MHz, com antena externa | Identificação por brinco RFID, quando o animal tem brinco | Driver pendente (G-3) |
| Jetson Nano + ZED | Referência paralela (decisão C1) | Comparação de rotas | Opcional no M1 |

## Exigência: funcionar sem RFID

O sistema precisa funcionar em locais onde os animais **não têm brinco RFID UHF**.

- O gatilho é o radar ou o LiDAR, e a câmera de presença também pode abrir a passagem. O RFID não é necessário para abrir nem para fechar uma passagem.
- Sem leitura RFID, a passagem é válida e recebe `id_animal = UNKNOWN` e `identificacao = NENHUMA` no manifesto.
- Sem LiDAR ou fronteira, a passagem fecha pelo **tempo de saída** (`SAIDA_CICLO_S`, PROPOSTO em 3 s).
- Sem RFID, dois animais seguidos sem fronteira entre eles **não podem ser separados** pelo sistema. Essa passagem fica como ambígua para conferência do operador, e a associação com a pesagem cai para o horário, sempre com conferência.
- Com RFID, a identificação é o EPC da primeira leitura. Leituras posteriores de outro EPC marcam `fila`.

## Pontos de atenção (a validar em campo)

- **HLK-LD2450:** é ajustado para corpo humano. Para animais, a detecção e o alcance útil precisam de validação; o risco de captar o animal do curral vizinho está no §11 do documento de ideia.
- **GXIVISION:** a linha de base é ajustável; o valor usado vai para os metadados da sessão (Q-5, faixa 120–200 mm).
- **Alcance:** o LD2450 detecta até 8 m, e o pórtico tem 3,30 m de altura. A geometria da montagem precisa ser confirmada para o radar cobrir o corredor sem captar o que está fora dele.
- **TOFSense-F2:** papel no M1 depende de a fronteira de piso ser confiável em campo.
