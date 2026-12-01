# Dimensionamento do SSD: coleta contínua de 3 horas

Estimativa para gravação contínua a 30 fps, sem contar a redução do modo PARADO (que só diminui o total).

## Premissas

- **ToF (medido no Pi):** 259 kB por quadro, 7,77 MB/s a 30 fps.
- **Compactação (medido):** reduz 46% (`.gz` com CRC32).
- **Estéreo GXIVISION (NÃO medido):** supõe-se JPEG de 150 kB por quadro (2560×720, 30 fps). Faixa testada: 100 a 250 kB. Medir antes de comprar.
- **Duração:** 3 h = 10 800 s. Decimal (GB = 10⁹ bytes), como o fabricante de SSD anuncia.
- **Margem:** 20% para sistema de arquivos, fragmentação e folga.

## Resultado

| Cenário | Dados em 3 h | Com margem de 20% | SSD mínimo |
|---|---|---|---|
| ToF bruto (sem compactar) | 83,9 GB | 101 GB | 128 GB |
| ToF compactado | 45,3 GB | 54 GB | 64 GB |
| ToF compactado + estéreo a 100 kB | 77,7 GB | 93 GB | 128 GB |
| **ToF compactado + estéreo a 150 kB (referência)** | **93,9 GB** | **113 GB** | **128 GB** |
| ToF compactado + estéreo a 250 kB | 126,3 GB | 152 GB | 256 GB |

## Recomendação

- **Mínimo para uma sessão de 3 h com ToF e estéreo:** 128 GB, se o estéreo ficar perto de 150 kB por quadro.
- **Recomendado: 256 GB.** A retenção é manual (decisão 16): as passagens só saem do SSD quando você apaga. Um SSD de 256 GB guarda duas sessões de 3 h com estéreo, sem apagar nada.
- Antes de comprar, medir o tamanho real do JPEG estéreo. Se passar de 250 kB, a conta sobe para 256 GB com folga pequena.

## Pontos a conferir no Pi

- **Barramento USB 2.0:** o Pi 3 B tem um único barramento USB 2.0, compartilhado com a rede (o Ethernet do Pi 3 B também passa por ele). Os 12 MB/s de ToF + estéreo cabem no limite prático, mas deve-se medir a taxa sustentada com o SSD conectado.
- **Modo PARADO:** reduz a gravação quando o animal fica imóvel; a conta acima é o pior caso.
- **Cartão SD:** serve só como reserva (`--out auto`, cai para o SD quando não há SSD).
