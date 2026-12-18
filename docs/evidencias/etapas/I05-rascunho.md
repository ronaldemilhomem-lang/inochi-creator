# I05 — Mãos (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A I05 continua `pendente`** no plano
  (depende da I04, da P20 e do G0).
- Critério: rastreamento de mãos e dedos, lateralidade, oclusão e limites.
- Base: o que a P12 decidiu e mediu.
  - Hand Landmarker na **imagem crua**. Nela, o lado vem certo em 99,4% das mãos; na espelhada, sai
    trocado em 100%.
  - **Curva dos dedos** pelos pontos da imagem com o z, calibrada com a mão aberta e a fechada.
  - **Não há visibilidade por ponto:** um dedo tampado sai adivinhado.
  - Uma mão com menos de 40 px só foi achada em 74% das vezes.
  - O tempo de rosto, corpo e mãos juntos é 36 ms, mais que os 33 ms de um quadro a 30 qps.

## Lacunas (`docs/i05/lacunas.json`)

1. **Um osso, um eixo** (alta). A curva de um dedo é a soma de três juntas, e o editor liga um
   eixo de um osso a cada parâmetro. Também não há calibração, e o valor entra em radianos preso
   em 0..1.
2. **Mão sem lado nem confiança** (alta). Não dá para escolher o espelho, ninguém confere qual mão
   é qual, e a mão que some fica congelada.
3. **O catálogo da H01 não tem mãos** (média). Proposta: `rig.dedo_<dedo>_<lado>` e o gesto, numa
   versão nova.

## O que foi feito (`tools/i05_maos.py`)

**Lado de cada mão, com três pistas:**
- o rótulo do MediaPipe, trocado se a imagem vier espelhada;
- o pulso do corpo da I04, quando existe;
- a continuidade com o quadro anterior.

Um rótulo que troca num quadro só é ignorado: a troca só vale depois de 3 quadros seguidos. Se as
duas mãos vierem com o mesmo rótulo, a posição na imagem decide.

**Confiança por dedo**, já que não há visibilidade:
- os pontos do dedo estão dentro da imagem;
- os ossos do dedo têm o comprimento da calibração (contado em palmos, com 30% de tolerância);
- a curva não pulou mais de 2.400° por segundo (fechar a mão rápido dá uns 1.700°/s).

Depois de qualquer falha, o dedo só volta com 3 quadros bons seguidos. Se as caixas das duas mãos
se sobrepõem (mãos cruzadas), as duas seguram.

**Calibração** com a mão aberta (1 s) e fechada (1 s). Recusa com o motivo e o que fazer:
- a mão sumiu: "mostre a mão inteira com a palma virada para a câmera";
- a mão está pequena: "levante a mão até o peito ou chegue mais perto";
- mexeu: "fique parado 1 s em cada parte";
- um dedo não dobrou: "feche a mão toda".

**Curva** de 0 (aberta) a 1 (fechada), por dedo. **Gestos:** aberta, joinha, aponta, paz e punho.
Têm histerese (dedo esticado abaixo de 0,3, dobrado acima de 0,7) e só mudam depois de 4 quadros.

**Perda e volta** iguais às da I02, dedo a dedo. A mão segura 0,3 s, volta à mão relaxada (0,15) e
entra de novo numa rampa de 0,2 s.

**Meia taxa:** um quadro sem leitura nova das mãos só segura o valor. Assim as mãos podem rodar a
15 qps.

## Conferência (mão sintética de 21 pontos, 640 × 480, palmo de 70 px)

- **Calibração:** as quatro recusas acontecem.
- **Meia mão** lida como 0,5 ± 0,1 em pelo menos 3 dos 5 dedos.
- **Gestos nas duas mãos ao mesmo tempo:** aberta/punho, aponta/paz e joinha/aberta, todos certos.
- **Lados:**
  - na imagem espelhada, o lado continua certo;
  - um rótulo trocado num quadro só não muda o lado;
  - duas mãos com o mesmo rótulo são separadas pela posição;
  - um rótulo errado é corrigido pelo pulso do corpo.
- **Cartão sobre quatro dedos** (pontos adivinhados com erro de 12% do palmo, a cada quadro):
  - em 30 sementes, só 0,14% das leituras adivinhadas entraram;
  - nenhum gesto falso apareceu;
  - quem pegou foi a prova do comprimento dos ossos.
- **A mão sai por 2 s:** vai para a mão relaxada. Na volta, nenhum salto e nenhum NaN.
- **Dedos cortados pela borda** de cima seguram, e o polegar continua.
- **Mão pequena** (30 px) dá aviso.
- **Mãos cruzadas** seguram.
- **Meia taxa:** o punho aparece 0,3 s depois de a mão começar a fechar, igual à taxa cheia.
- **Espelho:** a mão esquerda da pessoa mexe a mão direita do personagem.

## Orçamento de tempo (dados da P12, Windows do CI)

| Opção | Pior quadro | Cabe em 33 ms? |
|---|---|---|
| Tudo no mesmo quadro, uma linha | 35,8 ms | não |
| Mãos a meia taxa, uma linha | 35,8 ms (média 27,6) | não, o quadro com mãos estoura |
| Mãos numa linha própria | 19,4 ms | sim, com até 1 quadro de atraso nas mãos |
| Mãos numa linha própria a meia taxa | 19,4 ms | sim, com metade da CPU das mãos |

A decisão e a medida no notebook do dono ficam para a I06.

## Limites e o que falta

- **Um dedo adivinhado com o comprimento certo passa.** O teste só cobre adivinhações que mexem nos
  ossos ou que pulam. Se o MediaPipe adivinhar um dedo inteiro e coerente, nada aqui percebe. Só
  com a webcam do dono dá para saber quanto isso acontece.
- A mão sintética é lisa, de frente e sem unhas. Mão de lado e luz ruim não foram testadas aqui
  (a P12 mediu pouca luz: 97% dos dedos certos).
- O gesto leva 0,3 s para aparecer: são 0,2 s fechando a mão, mais o filtro e 4 quadros de
  confirmação.
- Em D, no editor: o provedor de mãos atrás da interface da I01, a tela de calibração e os
  parâmetros novos no catálogo da H01.

Testes: `tests/foundation/test_i05_maos.py` (7). CI: passo "I05 (rascunho)" na fundação.
