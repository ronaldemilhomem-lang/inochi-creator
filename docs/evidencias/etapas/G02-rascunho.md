# G02 — Quadros-chave (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A G02 continua `pendente`** no plano
  (depende da G01, da B05 e da P20).
- Critério: edição múltipla, copiar, colar e undo.

## O que o editor faz hoje (`docs/g02/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| Pôr, trocar e tirar chave não entra no histórico: **Ctrl+Z não desfaz nada** de animação | alta |
| No modo Animação, **R ou Delete apagam a chave do quadro atual em todas as trilhas** (N/Insert põem em todas), sem seleção | alta |
| Só uma chave por vez no quadro atual (duplo clique); sem mover, escalar, mudar valor, copiar ou colar | alta |
| Tirar a última chave deixa a trilha vazia, e o player do SDK empurra 0 para o parâmetro | média |

## O que o rascunho define (`tools/g02_chaves.py`)

- **Edição múltipla** sobre chaves de várias trilhas: mover, escalar no tempo em volta de um pivô,
  duplicar, somar ou definir valor, tensão, interpolação, apagar. **Tudo ou nada:** colisão com
  chave que fica, sair da animação, duas chaves no mesmo quadro ou trilha travada (G01) recusam
  a operação inteira, com mensagem que diz onde.
- **Copiar e colar** por texto (`inochivtuber.chaves` v1): tempo relativo, trilha pelo nome e eixo.
  Uma trilha copiada vai para a trilha selecionada, mesmo com outro nome. Taxa diferente (60 →
  23,976) prende ao quadro e conta o que andou ou se fundiu. Valor fora da faixa é preso e
  contado; chave no mesmo tique é substituída e listada; parâmetro que não existe vai para "sem
  destino" (nada é criado calado). Recorte que passaria do fim é recusado.
- **Desfazer:** cada operação é uma ação, com só as trilhas que mudaram; operação que não muda
  nada não vira ação; refazer some depois de uma ação nova. Histórico com **limite de memória**
  (proposta da B05): as ações velhas saem, a nova sempre fica.
- **Formato original:** quadros inteiros e nenhuma trilha vazia (com aviso).

## Conferência (CI: passo "G02 (rascunho)")

`python tools/g02_chaves.py`:
- 3 × 400 operações sorteadas (≈350 aceitas e ≈50 recusadas por sorteio). Cada uma vira 0 ou 1
  ação, e recusa não deixa rastro. Desfazer passo a passo volta a cada estado anterior até o
  início, e refazer tudo chega ao mesmo fim. Nenhuma chave repetida, fora de ordem ou fora da faixa;
- recusas por colisão, fim da animação, mesmo quadro e trilha travada;
- colar entre 60 e 23,976 FPS, trilha única em outra trilha, parâmetro inexistente e texto estranho;
- limite de memória e trilha vazia fora do arquivo.

Testes: `tests/foundation/test_g02_chaves.py` (10).

## Fica para depois

- Curvas e tangentes: G03 (com a P08).
- Arrastar com o mouse vira uma ação só no fim do gesto (o modelo já aceita: `mover` com o delta
  total ao soltar).
- Ligar no editor em D, trocando `incAnimationKeyframeAdd/Remove`, depois da P20.
