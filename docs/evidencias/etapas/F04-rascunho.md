# F04 — Visualizar forças (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A F04 continua `pendente`** no plano
  (depende da F03 e da P20).
- Critério: vetores, pivôs e resposta.

## O que o editor mostra hoje

Do nó de física selecionado, só a linha da âncora até o bob (magenta). Não há forças, direção de
repouso nem gráfico de resposta (`docs/f04/lacunas.json`).

## O que o rascunho faz (`tools/f04_forcas.py`)

- **Forças no bob:** gravidade, vento (com a rajada), tração da corda, amortecimento e a
  resultante. Usa o modelo da F03.
- **A soma é a verdade:** em 600 passos com vento, rajada, gravidade inclinada e âncora
  balançando, a resultante desenhada é igual à aceleração real do bob.
- **Setas honestas:** o tamanho é proporcional (meia corda por g). Acima de 1,5 corda a seta para
  e fica marcada como "cortada". Seta menor que 2 px some. Cada força tem sua cor.
- **Pivô:** a âncora, a direção de repouso (para onde a corda aponta parada, com vento e
  gravidade) e o desvio atual em relação a ela.
- **Resposta:** a curva do ângulo depois de um degrau da âncora, com quanto passou do ponto e
  quando assentou, para um gráfico no inspetor. Ela bate com a conta da F02 em todas as
  predefinições de pêndulo (até 2,5 pontos percentuais).
- Prévia: `python tools/f04_forcas.py --previa arquivo.png`.

## Falta para fechar a F04 (depois da P20)

- Desenhar as setas e o pivô na camada de depuração do editor, com liga e desliga por tipo.
- O gráfico de resposta no inspetor, que muda junto com os campos.
- O mesmo para a mola e a corrente XPBD.

## Verificação

- `python tools/f04_forcas.py` (passo no CI da fundação) e `tests/foundation/test_f04_forcas.py`
  (6 testes).
