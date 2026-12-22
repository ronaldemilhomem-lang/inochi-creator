# F05 — Ajustar solver (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A F05 continua `pendente`** no plano
  (depende da F04 e da P20).
- Critério: elasticidade, amortecimento e estabilidade.
- Regra da P09 mantida: o modo compatível fica bit a bit igual ao Inochi2D. Tudo abaixo vale para o
  runtime estendido (passo fixo de 1/240 s) e para avisos/sugestões no editor.

## Achados (`docs/f05/lacunas.json`)

1. **Mola com repouso negativo.** O SDK usa repouso = L − g/k. Se a mola é mais mole que o balanço
   (menos de √(g/L)/2π, ~1,3 Hz com L = 150 px), o repouso fica negativo e a mola puxa o bob
   através da âncora. O inspetor aceita frequência até 0,01 Hz.
2. **O amortecimento da mola original injeta energia.** Em `simplephysics.d`, a volta do
   amortecimento para x/y usa a velocidade (`dBobRot`) onde deveria usar a aceleração
   (`ddBobRot`). Sobra uma força com potência n_x²·|v|² ≥ 0 **mesmo com amortecimento 0**. Isso
   explica o "mola sem amortecimento ganha energia" da P09. Com ζ = 0,5, o amortecimento ainda
   empurra em vez de frear em 62 de 400 estados sorteados.
3. **Sem sugestão de ajuste.** Quando a F01 acusa instabilidade, o editor não diz o que mudar.

A transcrição em Python da mola original bate com a réplica bit a bit da P09 (diferença abaixo
de 0,05 px em 120 quadros; `docs/f05/referencia_original.json`).

## O que o rascunho faz (`tools/f05_solver.py`)

- **Elasticidade:** a pessoa diz o quanto a peça estica parada com o peso (4% a 44% do
  comprimento). A frequência da mola sai disso e fica sempre pelo menos 1,5 vez a do balanço, então
  o repouso nunca fica negativo.
- **Amortecimento:** a pessoa diz o quanto a peça passa do ponto (%), e o ζ sai da fórmula do
  segundo grau (confere com a resposta da F02). A mola usa o amortecimento corrigido
  (radial/tangencial), que nunca injeta energia, com mínimo ζ = 0,05.
- **Estabilidade:** o passo de 1/240 s é dividido em 1 a 16 subpassos iguais, o menor número em que
  todo modo do nó é estável no RK4. Depende só dos parâmetros, então continua determinístico.
  Todas as predefinições da F02 precisam de 1 subpasso. Valor fora da faixa é preso **com aviso**.
- **Sugestão no modo compatível:** para os 125 nós que a F01 marca instáveis na linha de base, a
  sugestão (maior amortecimento, e na mola a maior frequência, que fica estável) existe e é estável
  nos 125.

## Conferência (CI: passo "F05 (rascunho)")

`python tools/f05_solver.py` reprova se a mola original deixa de bater com a réplica, se a corrigida
injeta ou ganha energia, se o repouso proposto fica negativo, se o ζ não bate com a % pedida, se
alguma predefinição ou extremo precisa de mais de 16 subpassos, fica não finito ou passa da energia
inicial em 4 s, ou se uma sugestão do modo compatível fica instável. Testes:
`tests/foundation/test_f05_solver.py` (8).

## Fica para depois

- A mola com vento (F03 deixou para o D) e a corrente XPBD com estes ajustes.
- Decidir na F06 os FPS e pausas de teste do runtime estendido com subpassos.
