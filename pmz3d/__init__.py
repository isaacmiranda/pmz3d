"""PMZ3D: aquisição de dados de passagens de bovinos com câmera ToF (Arducam).

Módulos:
  config        constantes e caminhos
  quadro        formato da mensagem de um quadro (câmera -> servidor)
  imagem        orientação, média temporal, medição de ponto e cores
  camera_proc   processo dono da câmera (captura e envio de quadros)
  gatilho       máquina de estados: quando uma passagem começa e termina
  gravador      escrita em disco: fila, arquivos e manifesto
  compactacao   compressão das passagens fechadas
  manifesto     metadados da passagem e listagem das sessões
  calibracao    análise de calibração com objeto de tamanho conhecido
  camera        fachada: junta os módulos e expõe a API ao servidor HTTP
  rotas         rotas do servidor HTTP (página, API JSON, arquivos)
"""
