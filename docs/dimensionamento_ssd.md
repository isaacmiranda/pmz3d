# Dimensionamento do SSD: coleta contínua de 3 horas

Estimativa para gravação contínua a 30 fps, sem contar a redução do modo PARADO (que só diminui o total).
Revisado em 2026-12-01 com o tamanho medido nas capturas do repositório de referência GXIVISION.

## Premissas

- **ToF (medido no Pi):** 259 kB por quadro, 7,77 MB/s a 30 fps.
- **Compactação do ToF (medida):** reduz 46% (`.gz` com CRC32).
- **Estéreo GXIVISION (medido no Pi, 2026-12-02):** o par lado a lado (2560×720) sai como MJPG da
  própria câmera, sem recodificar. Medido: **~530 a 550 kB por quadro** (cena escura, a mesma que a
  câmera entrega na coleta de teste). A estimativa antiga de 400 kB era do repositório de referência
  e ficou abaixo do medido. Em campo, com mais luz, o quadro tende a ficar maior: recalibrar com
  `tools/mede_estereo.py` ao sol.
- **Taxa do estéreo:** a câmera anuncia 30 fps em 2560×720. Medido no escuro: ~15 fps, porque a
  exposição automática alonga o tempo com pouca luz. Ao sol a taxa deve se aproximar de 30 fps; isso
  ainda não foi medido. As contas abaixo mostram as duas taxas.
- **Duração:** 3 h = 10 800 s. GB decimal, como o fabricante de SSD anuncia.
- **Margem:** 20% para sistema de arquivos, fragmentação e folga.

## Resultado

| Cenário | Dados em 3 h | Com margem de 20% | SSD mínimo para uma sessão |
|---|---|---|---|
| ToF compactado | 45 GB | 54 GB | 64 GB |
| ToF compactado + estéreo a 550 kB, 15 fps (medido no escuro) | 134 GB | 161 GB | 256 GB |
| ToF compactado + estéreo a 550 kB, 30 fps (anunciado pela câmera) | 223 GB | 268 GB | **512 GB** |
| ToF compactado + estéreo a 400 kB, 30 fps (estimativa antiga) | 175 GB | 210 GB | 256 GB |
| ToF compactado + estéreo a 150 kB (estimativa antiga) | 94 GB | 113 GB | 128 GB |

Taxa estéreo a 30 fps com 550 kB: ~16,5 MB/s; a 15 fps: ~8,3 MB/s.

## Duas sessões antes de transferir

Com a retenção manual (decisão 16), o SSD acumula sessões. Com 550 kB por par a 30 fps:

- **Uma sessão de 3 h:** 268 GB com margem. Não cabe em 256 GB: precisa de 512 GB.
- **Duas sessões de 3 h:** ~536 GB com margem. Não cabe em 512 GB. Para duas sessões a 30 fps, use
  1 TB ou transfira entre as sessões. A 15 fps, uma sessão cabe em 256 GB e duas em 512 GB.

## Recomendação

- **Mínimo:** 256 GB para uma sessão com estéreo, sem folga para uma segunda.
- **Recomendado:** 512 GB, para guardar duas sessões antes de transferir.
- Medir o tamanho real do par com a câmera no Pi. Se o MJPEG da câmera for menor que o recodificado a 95, a conta melhora.

## Pontos a conferir no Pi

- **Barramento USB 2.0:** o Pi 3 B tem um único barramento USB 2.0, compartilhado com a rede. O estéreo a 30 fps com 550 kB dá ~16,5 MB/s; com o ToF (sem compactação, ~7,8 MB/s) somam ~24 MB/s, perto do limite prático. **Não medido junto:** a ToF não abriu no Pi em 2026-12-02 (ver `BACKLOG.md`). Medir a taxa sustentada com o SSD conectado é prioridade.
- **Modo PARADO:** reduz a gravação quando o animal fica imóvel; a conta acima é o pior caso.
- **Cartão SD:** serve só como reserva (`--out auto`, cai para o SD quando não há SSD).
