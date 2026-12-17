# B03/B04 — painéis e espaços de trabalho (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **B03 e B04 continuam `pendentes`**
  (dependem da B02, que depende da P20). Rascunho da especificação, antes do código.
- U04: árvore de nós à esquerda, visão no centro, propriedades e parâmetros à direita, linha do
  tempo embaixo só na Animação; quatro espaços (Modelagem, Rig, Animação, Ao vivo); "Restaurar
  layout" volta exatamente ao padrão em cada espaço.

## O que foi feito

- `docs/ui/layouts.json`: a árvore de divisões de cada espaço (lado, fração e painéis), no mesmo
  formato do `igDockBuilderSplitNode` que o editor já usa em `incSetDefaultLayout`. Prévia em
  `docs/ui/layouts-previa.png`.
- `tools/b03_layouts.py check` (passo no CI): os 11 painéis registrados no editor aparecem uma vez
  em cada espaço (encaixados ou ocultos), nenhum painel inventado, frações entre 0,05 e 0,95, e as
  regras da U04 conferidas pela posição calculada de cada painel.
- `retangulos()` dá a posição exata de cada painel para uma janela qualquer: é a referência do
  teste de "Restaurar layout" na automação.

## Diferenças do editor original

- O Inspector sai de baixo da árvore (esquerda) e vai para a direita, como a U04 pede.
- Ao vivo é novo: só visão, rastreamento e cena.
- A lista de animações vira aba junto da árvore de nós, só no espaço Animação.

## Falta (depois da P20)

Gerar o `incSetDefaultLayout` por espaço a partir do JSON, guardar o layout do usuário por espaço,
o item "Restaurar layout" e as capturas da U08 (1280×720 a 100%, 1920×1080 a 125%, 3840×2160 a
200%) na automação.
