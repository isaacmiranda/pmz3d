# Segurança do PMZ3D

Notas para quem monta, opera e manuseia o equipamento. Itens marcados como A CONFIRMAR dependem
dos datasheets, que ainda não foram conferidos nesta versão.

## Emissores ópticos
- **Câmera ToF (Arducam):** emite luz infravermelha de 940 nm. A classe do laser e o limite de
  exposição ocular devem ser confirmados no datasheet do módulo (A CONFIRMAR). Não olhar
  diretamente para a abertura emissora, nem com lente de aproximação.
- **LiDAR TOFSense-F2:** também emite laser. Confirmar a classe no datasheet (A CONFIRMAR).
  Não apontar para pessoas ou animais a distância curta.
- **Montagem:** os emissores ficam a 3,30 m do piso, apontados para baixo, sem alinhamento com a
  altura dos olhos de quem circula pelo curral.

## Radiofrequência
- **Leitor UHF (Fonkan FM-503):** opera em 915–928 MHz. **Nunca ligar sem antena**: o driver
  recusa iniciar sem a antena declarada (`pmz3d/rfid.py`). Sem antena, a potência reflete no
  amplificador e pode danificar o leitor.
- **Radar de 24 GHz (HLK-LD2450):** banda de 24,00–24,25 GHz. Produto final precisa de
  homologação da Anatel (ideia.md, seção 10).

## Energia
- **Bateria VRLA 12 V:** não curto-circuitar os terminais; usar fusível na saída.
- **Corte de subtensão:** 10,8 V por 60 s desligam as capturas com fechamento seguro
  (`pmz3d/energia.py`, `pmz3d/desligamento.py`).

## Operação
- Desligar a alimentação antes de trocar sensores ou cabos.
- Não usar o cartão SD como único armazenamento de passagens sem cópia confirmada
  (`tools/retencao.py` só apaga o que foi marcado como transferido).
