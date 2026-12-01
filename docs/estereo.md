# Câmera estéreo GXIVISION: do sensor ao treino

Visão geral do caminho dos quadros estéreo, do sensor até as imagens de treino. Cada etapa diz o
que já está pronto e o que depende da câmera.

## 1. Captura

- A câmera entrega um quadro de **2560×720** com as duas lentes lado a lado (confirmado pelo
  repositório de referência GXIVISION).
- A lente esquerda ocupa as colunas 0–1279, a direita 1280–2559.
- `pmz3d/estereo_gravacao.py` (`abre_captura_v4l2`) abre o dispositivo com
  `CAP_PROP_CONVERT_RGB = 0`. O dispositivo é `ESTEREO_DISPOSITIVO` (proposto: `/dev/video1`).
- **Pendente:** confirmar que essa flag entrega o JPEG bruto do MJPEG da câmera. Sem isso, o OpenCV
  decodifica e o formato B não preserva a qualidade original. Ver `docs/bancada.md`, item 4a.

## 2. Gravação (formato B)

- `pmz3d/estereo_gravacao.py`: grava enquanto a passagem está aberta; fecha o arquivo ao terminar.
  `FonteJpegBruto` só aceita quadros que começam com `FF D8` e terminam com `FF D9`; os outros são
  contados em `rejeitados`. Se esse número subir na bancada, a flag não entregou o JPEG bruto.
- `server.py` (`inicia_estereo`) liga a gravação só com `ESTEREO_HABILITADO = True` (desligado por
  padrão). Com a flag desligada, a câmera estéreo não é aberta.
- `pmz3d/estereo_arquivo.py`: um arquivo `estereo.bin` por passagem. Cada registro tem magia `EST1`,
  instante (float64), tamanho (uint32) e o JPEG sem recodificação.
- O índice `estereo_indice.json` é gravado ao fechar. Se a energia cair antes, o índice é refeito
  varrendo o `.bin`, e um registro cortado no fim é ignorado.
- O manifesto da passagem registra `estereo.quadros`, `estereo.formato` e `estereo.arquivo`.

## 3. Extração para treino (no PC)

```bash
python3 tools/estereo.py listar  PASTA_DA_PASSAGEM
python3 tools/estereo.py extrair PASTA_DA_PASSAGEM SAIDA --formato png --lente ambas
python3 tools/estereo.py video   PASTA_DA_PASSAGEM SAIDA.mp4 --lente esq   # só se precisar de vídeo
```

- PNG é o formato padrão para o treino (sem perda extra).
- O MP4 sai só no PC, com ffmpeg. Não é usado para treino, porque um quadro depende de outros.
- Os quadros de cada lente vão para `SAIDA/esq/` e `SAIDA/dir/`, com nome pelo instante.

## 4. Calibração (por unidade)

- `tools/calibra_estereo.py`: calibração com o tabuleiro de 9×6 cantos internos (confirmado na
  imagem de referência). Saída em JSON com as matrizes, a distorção, R, T e a linha de base.
- A linha de base de cada unidade precisa ser conferida contra `GXIVISION_BASELINE_MM` (160 mm).
- A calibração do repositório de referência é de outra unidade e não serve para a nossa.

## 5. Defasagem entre lentes

- `pmz3d/estereo.py`: `defasagem_ok` confere se os instantes das duas lentes estão dentro de
  `ESTEREO_DEFASAGEM_MAX_MS` (20 ms, critério A-7). Com quadro sincronizado de fábrica, a defasagem
  deve ser zero; a conferência pega problema de driver.

## 6. Tamanho e armazenamento

- Cada lente de 1280×720 pesa cerca de 198 kB em JPEG qualidade 95 (medido no repositório de
  referência). Um par fica perto de 400 kB.
- Uma sessão de 3 h com ToF e estéreo cabe em 256 GB com margem pequena; duas sessões pedem 512 GB.
  Ver `docs/dimensionamento_ssd.md`.

## O que ainda não está pronto

| Item | Por quê |
|---|---|
| Ligar `ESTEREO_HABILITADO` no Pi | Ligação feita (`server.py`), mas só depois de confirmar o JPEG bruto e o dispositivo |
| Confirmar o JPEG bruto (`CAP_PROP_CONVERT_RGB = 0`) | Depende da câmera |
| Calibração da unidade | Depende de fotos do tabuleiro com a câmera |
| Medir o tamanho real do par com a câmera | Depende da câmera |
