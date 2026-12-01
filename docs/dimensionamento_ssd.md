# Dimensionamento do SSD: coleta contínua de 3 horas

Estimativa para gravação contínua a 30 fps, sem contar a redução do modo PARADO (que só diminui o total).
Revisado em 2026-12-01 com o tamanho medido nas capturas do repositório de referência GXIVISION.

## Premissas

- **ToF (medido no Pi):** 259 kB por quadro, 7,77 MB/s a 30 fps.
- **Compactação do ToF (medida):** reduz 46% (`.gz` com CRC32).
- **Estéreo GXIVISION:** cada lente 1280×720 em JPEG pesa **cerca de 198 kB** (mediana de 85 quadros
  do repositório de referência; salvos com qualidade 95, padrão do OpenCV). Um par lado a lado
  (2560×720) fica perto de **400 kB por quadro**. **Ainda não medido com a câmera no Pi:** o
  tamanho depende da qualidade do MJPEG que a câmera entrega.
- **Duração:** 3 h = 10 800 s. GB decimal, como o fabricante de SSD anuncia.
- **Margem:** 20% para sistema de arquivos, fragmentação e folga.

## Resultado

| Cenário | Dados em 3 h | Com margem de 20% | SSD mínimo para uma sessão |
|---|---|---|---|
| ToF compactado | 45 GB | 54 GB | 64 GB |
| ToF compactado + estéreo a 400 kB (medido) | 175 GB | 210 GB | **256 GB** |
| ToF compactado + estéreo a 300 kB | 143 GB | 171 GB | 256 GB |
| ToF compactado + estéreo a 150 kB (estimativa antiga) | 94 GB | 113 GB | 128 GB |

## Duas sessões antes de transferir

Com a retenção manual (decisão 16), o SSD acumula sessões. Com 400 kB por par:

- **Uma sessão de 3 h:** 210 GB com margem. Cabe em 256 GB.
- **Duas sessões de 3 h:** 420 GB com margem. Cabe em **512 GB**.

## Recomendação

- **Mínimo:** 256 GB para uma sessão com estéreo, sem folga para uma segunda.
- **Recomendado:** 512 GB, para guardar duas sessões antes de transferir.
- Medir o tamanho real do par com a câmera no Pi. Se o MJPEG da câmera for menor que o recodificado a 95, a conta melhora.

## Pontos a conferir no Pi

- **Barramento USB 2.0:** o Pi 3 B tem um único barramento USB 2.0, compartilhado com a rede. A taxa do estéreo a 400 kB é de cerca de 12 MB/s, com o ToF são cerca de 20 MB/s. Isso fica perto do limite prático do barramento, então medir a taxa sustentada com o SSD conectado é prioridade.
- **Modo PARADO:** reduz a gravação quando o animal fica imóvel; a conta acima é o pior caso.
- **Cartão SD:** serve só como reserva (`--out auto`, cai para o SD quando não há SSD).
