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

## Aplicada no editor (22/12/2026)

Vale sobre o "Falta" acima. O dono escolheu começar a fase B antes do G0, sem merge.

- `source/creator/core/workspace.d` tem as quatro árvores; `tools/b03_layouts.py check` compara cada
  uma com `docs/ui/layouts.json`.
- Troca pelos botões no canto direito da barra, por **Ver > Área de Trabalho** ou por Ctrl+1 a Ctrl+4.
  Durante a edição de malha a troca fica desligada, para não perder a malha.
- Cada área guarda o próprio arranjo (`layout-<id>.ini`) e quais painéis estão abertos. "Resetar
  Layout" volta ao padrão só na área atual.
- Quem já usava o editor recebe o arranjo novo uma vez; o arranjo antigo não é aproveitado.
- Abrir ou criar projeto volta para a última área de edição (Modelagem ou Rig).
- Na Animação a árvore de nós e o Inspector não aparecem, porque o editor só os desenha no modo de
  edição do modelo. Ao Vivo mostra a visão e a cena; o painel de rastreamento só existe na
  configuração experimental até a fase I.

### Conferido no container (Linux, 1280×800, build `linux-automacao`)

As quatro áreas abertas com a Aka; divisória da Rig movida, trocada de área e de volta, editor
fechado e aberto: o arranjo ficou. "Resetar Layout" voltou ao padrão. Configuração antiga e
`imgui.ini` com lixo: abre no arranjo novo. Animação criada e salva a partir da Modelagem.

Não testado: as três resoluções da U08 e o Windows com placa de vídeo real.

### Testes de imagem (23/12/2026)

A Q04 e a Q05 comparavam a janela no arranjo padrão, e por isso reprovaram no CI 51188772487: a visão
ficou com 595 pixels de largura em vez de 687. As referências e as tolerâncias não mudaram. O fork agora
abre nesses testes com o arranjo de painéis do upstream (`docs/q04/visual.json`), e a Q04 ignora só o
pedaço da barra de cima onde ficam os quatro botões (1,4% da janela, vazio no upstream). O relatório da
Q04 traz também o número sem a máscara. No container, a cena da Aka saiu igual, byte a byte, antes e
depois das áreas de trabalho.
