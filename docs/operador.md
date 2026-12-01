# Manual do operador: PMZ3D

Para quem opera a coleta no campo. O sistema grava as passagens; você liga, confere e entrega.

## Antes de começar

1. **Fonte de energia:** use fonte oficial de 5 V / 2,5 A ou mais. Se o painel mostrar "subtensão",
   troque a fonte antes de coletar: as quedas da câmera vêm daí.
2. **SSD:** conecte o SSD USB **antes de ligar o Raspberry**. O sistema escolhe o destino na
   inicialização: com SSD, grava nele; sem SSD, grava no cartão SD (espaço pequeno, só para
   testes). Para mudar de destino, reinicie o servidor.
3. **Pesagens:** o arquivo de pesagens (`id_animal,data,hora,peso_kg,responsavel`) fica com a
   equipe; o sistema nunca o altera.

## Ligar e desligar a câmera

- A câmera **inicia desligada** para economizar energia.
- No cartão **Câmera**, clique em **Ligar câmera**. Leva até 45 s.
- Com a câmera desligada, **Foto**, **Gravar**, **Parar**, **definir piso vazio** e a
  calibração ficam bloqueados.
- Para desligar, clique em **Desligar câmera**. Se houver gravação, ela é fechada antes.

## Gravar

- **Foto:** salva uma passagem de um quadro.
- **Gravar** / **Parar:** grava um lote contínuo. Confira o cartão **Captura** e o tempo restante
  no painel **Operação**.
- Com o gatilho automático ligado, a passagem começa quando um animal entra na área.

## Conferir os alertas

O painel **Operação** lista alertas. O que fazer:

| Alerta | O que fazer |
|---|---|
| Subtensão de alimentação agora | Troque a fonte (5 V / 2,5 A ou mais). Não continue coletando. |
| Subtensão ocorreu desde o último boot | Verifique a fonte e o cabo. |
| Câmera caiu às HH:MM | Veja o código de saída. Se houver subtensão recente, a fonte é a causa provável. |
| Pouco espaço em disco | Conecte um SSD ou apague passagens já transferidas (`tools/retencao.py`). |
| Raspberry quente | Melhore a ventilação do gabinete. |
| Câmera sem quadros | Confira o cabo da câmera e reinicie o servidor. |
| Sensor X sem dados há N s (ou não enviou dados) | O sensor parou de responder. Confira o cabo e a porta; sem o sensor, o ciclo do lote não abre passagens por ele. |
| Última passagem perdeu quadros | Confira o disco; se persistir, avise a equipe. |

## Conferir a pesagem na página

No cartão **Conferência da pesagem** aparecem as passagens cuja pesagem foi associada só pelo horário
(animal sem brinco ou brinco não lido). Para cada uma:

1. Confira o animal, o peso e o responsável mostrados na linha.
2. Digite o seu nome no campo e clique em **conferir**.

A conferência é gravada na pasta das capturas. O arquivo de pesagens não é alterado. Se o cartão mostrar
"Sem arquivo de pesagens", a equipe precisa colocar o `pesagens.csv` na pasta do sistema.

Pela linha de comando, o mesmo resultado sai com `tools/pesagem.py relatorio` e `conferir`, descritos abaixo.

## Conferir a pesagem

Com a pesagem manual associada às passagens:

```bash
python3 tools/pesagem.py relatorio /caminho/das/capturas pesagens.csv
python3 tools/pesagem.py conferir  /caminho/das/capturas 2026-12-01/ID_UNKNOWN_xxx --por "Seu nome"
```

- **relatório** mostra pesagens sem passagem, passagens sem pesagem e as associações por
  horário que ainda precisam de conferência.
- **conferir** registra o seu nome na passagem. Animal sem brinco RFID sempre precisa de
  conferência: a associação é só por horário.

## Câmera estéreo

A câmera estéreo grava os quadros para o treino. Não há nada para o operador ajustar: a gravação
acompanha a passagem e aparece no manifesto (`estereo.quadros`). Não desligue a câmera durante uma
passagem.

## Desligar com segurança

- Clique em **Desligar câmera** antes de desligar a energia.
- Se a bateria estiver baixa (quando o monitor estiver instalado), o sistema suspende as
  capturas sozinho e fecha os arquivos. Não corte a energia com gravação em curso.

## Quando algo não funciona

- Câmera não liga: veja o alerta; confira a fonte e o cabo; reinicie o servidor.
- Página não carrega: confira se o Raspberry está na rede e acesse `http://<endereço>:8000`.
- Dúvida sobre a coleta: avise a equipe antes de apagar qualquer passagem.
