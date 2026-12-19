# D02 — espelhar deformações (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A D02 continua `pendente`** no plano
  (depende da D01 e da P20). Rascunho: o que o editor já faz, onde falha e a regra da R07.
- Critério: eixo ajustável, correspondência e tolerância. R07: pares por nome (_L/_R, _e/_d),
  eixo definido pelo usuário, coordenadas normalizadas pela caixa de cada peça em personagens
  assimétricos; peças sem par são listadas, não espelhadas. Aceite: olho esquerdo espelhado para o
  direito difere ≤ 2 px.

## O que já existe (e é bom)

Pares de espelho salvos no modelo (janela "Flip pairs"), "Set from mirror", "Mirrored autofill" e
"Copy/Swap" entre peças, todos com desfazer. A transferência segue triângulos (não copia por
índice), então funciona entre malhas diferentes.

## Lacunas (`docs/d02/espelhar.json`, conferidas no CI)

| Lacuna | Prioridade |
|---|---|
| Espelho sempre x → −x em volta da **origem local** de cada peça: peças de tamanho diferente ou com a origem fora do meio recebem a deformação no lugar errado | alta |
| A malha é sempre espelhada na horizontal, mesmo quando o espelho do parâmetro é vertical; não há eixo escolhido | média |
| Vértice que cai fora da malha de origem usa o triângulo mais perto sem aviso (extrapola) | média |
| O pareamento automático troca **todas** as ocorrências do padrão: com L → R, "Lid L" vira "Rid R" e o par não é achado | média |
| No preenchimento espelhado, peça sem par é espelhada nela mesma (certo para o rosto, errado em silêncio para um olho sem par) | baixa |

## Regra (oráculo em `tools/d02_espelhar.py`)

- Três referenciais para a mesma transferência por triângulos: **origem** (o de hoje), **caixa**
  (caixa de cada peça normalizada, R07, padrão para pares) e **eixo** (eixo vertical do modelo
  escolhido pelo usuário).
- Vértices fora da malha de origem são contados e mostrados antes de aplicar.
- Pares pelo papel e lado da D01; o que sobra vai para a lista "sem par" e as peças centrais
  (boca, rosto) espelham nelas mesmas.

Caso do aceite (olho direito 20% maior e com a origem fora do centro, deformação de piscar):

| Modo | Erro máximo | Vértices fora da malha |
|---|---|---|
| origem (hoje) | 3,5 px | 5 de 9 |
| caixa (R07) | 0 px | 0 |

O check do CI reprova se o modo caixa passar de 2 px nesse caso. Testes:
`tests/foundation/test_d02_espelhar.py` (7 casos).

## Proposta (depois da P20)

1. Na janela de espelho: modo (caixa, eixo, origem), eixo arrastável no viewport, tolerância e
   prévia com os vértices fora em destaque.
2. "Parear automaticamente" usa a D01; a lista "sem par" fica visível e editável.
3. Medir o aceite com modelos reais (olhos de artistas diferentes).
