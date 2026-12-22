# E05 — Sobreposição (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A E05 continua `pendente`** no plano
  (depende da E04 e da P20).
- Critério: escala, opacidade, projeção e alinhamento 2D. L04: comparar o alinhamento por pontos
  anatômicos com os controles manuais; mínimos quadrados como candidato; erro medido em casos
  com resolução fixa, meta inicial de 3 px.

## O que o rascunho faz (`tools/e05_sobreposicao.py`)

- **Encaixe automático:** leva os pontos da referência (olhos, nariz, boca, queixo, topo e
  orelhas, os que estiverem à mostra na pose) para os pontos do desenho. Calcula escala, giro e
  deslocamento por mínimos quadrados.
- **Ponto errado:** cada par de pontos propõe um encaixe, e fica o que mais pontos aceitam (até
  10 px). Um ponto clicado errado sai do cálculo e aparece na lista, nunca some calado.
- **Ajuste manual:** os mesmos controles (escala, giro, posição, opacidade), com faixa. O encaixe
  automático só preenche esses controles, e a pessoa mexe por cima.
- **Opacidade:** a referência vai por cima do desenho, misturada.
- **Projeção:** o desenho é plano, então a sobreposição usa a vista ortográfica da E04. A
  perspectiva da P10 (câmera a 3 alturas de cabeça) desloca o nariz uns 44 px numa imagem de
  1024 px, muito acima da meta.

## Medido (24 casos, imagem de 1024 px)

Os casos usam os três manequins em 4 poses. Os pontos do desenho são os da referência levados por
um encaixe conhecido, com ruído de clique (σ 1,5 px), e em metade dos casos com um clique errado
(40 a 90 px fora).

| Método | Mediana | Pior | Acima de 3 px | Clique errado achado |
|---|---|---|---|---|
| Mínimos quadrados simples | 8,5 px | 49 px | 13 de 24 | — |
| **Com consenso** | **1,9 px** | **3,7 px** | 1 de 24 | **12 de 12** |

- O único caso acima da meta (3,7 px) não tem clique errado. É o ruído de clique, com só 5 pontos
  à mostra e a cabeça baixa.
- Régua do CI: mediana até 3 px, pior caso até 6 px e todo clique errado achado.
- **Achado:** de frente, o topo e as orelhas ficam exatamente na borda da cabeça e não contam
  como visíveis. Sobram os olhos e três pontos na linha do meio. Pôr as orelhas um pouco para a
  frente na E02 daria mais largura ao encaixe.

## Falta para fechar a E05 (depois da P20)

- A sobreposição no editor, com os controles na interface e o desenho real (Aka e Midori).
- Pontos do desenho vindos das camadas (D01) ou clicados pela pessoa.
- Comparar com o ajuste só manual, feito por uma pessoa.

## Verificação

- `python tools/e05_sobreposicao.py` (passo no CI da fundação) e
  `tests/foundation/test_e05_sobreposicao.py` (9 testes).
