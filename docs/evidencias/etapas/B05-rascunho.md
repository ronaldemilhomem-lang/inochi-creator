# B05 — desfazer/refazer (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A B05 continua `pendente`** no plano
  (depende da B02 e da P20). Rascunho: o levantamento do que falta, antes do código.
- Critério: comandos reversíveis, transações e limites de memória. U03: todo botão que altera o
  modelo pode ser desfeito.

## O que o editor já tem

Pilha de ações (`core/actionstack.d`) com grupos (`GroupAction`, transação), níveis (pilhas
aninhadas para o editor de malha) e mescla de ações seguidas. Ações para nós, parâmetros,
vínculos, malha e drawables em `source/creator/actions/`.

## As 12 lacunas do levantamento: corrigidas em 22/12/2026

O levantamento de 17/12 achou 12 ações que mudam o modelo sem entrar no histórico. A pedido do dono
(22/12/2026) elas foram corrigidas antes do G0, num PR separado que ele testa antes do merge. O resto
da B05 continua esperando a liberação da fase B.

Antes de mudar o código, cada uma foi repetida no editor antigo com mouse e teclado: o histórico
continuava vazio e o Ctrl+Z não fazia nada. Duas correções ao levantamento:

- **gerar mipmaps** não muda nada no projeto, então não precisava de desfazer;
- o trecho citado para mostrar/ocultar (`treeSetEnabled`) é código que ninguém chama; o defeito estava
  no menu e nos ícones.

O que mudou está em `corrigidas` de `docs/b05/lacunas.json`. As ações novas ficam em
`source/creator/actions/nodeedit.d`. Consequências que valem saber:

- num campo de texto, o Ctrl+Z desfaz o texto; fora dele, desfaz a última ação do projeto;
- o histórico tem dois limites: 100 ações e 512 MB de texturas guardadas. Passou do teto, saem as mais
  antigas; a última ação sempre pode ser desfeita;
- as ferramentas de textura e de reparo ficam desligadas enquanto a malha está em edição, porque ali o
  histórico é outro.

Também corrigido, achado no caminho e reproduzido no editor antigo: mexer na posição de um nó e
depois na de outro virava um passo só; o Ctrl+Z voltava só o primeiro, e o refazer dava a ele o valor do
segundo. Agora só se juntam mudanças do mesmo valor.

## Como foi testado

`tools/b05_editor.py testar` (passo no CI, Windows) faz 25 edições em sequência no editor de
automação, desfaz todas e refaz todas, salvando a cada passo, e compara o projeto salvo (JSON e
texturas) com o do mesmo ponto na ida. No Linux, 25 de 25 desfizeram e refizeram igual. Os mesmos
casos foram repetidos com cliques e teclado de verdade, comparando também com o resultado do editor
antigo: só mudam os IDs, que são sorteados. Na Aka (modelo grande), o histórico cortou as ações antigas ao
passar de 512 MB.

## O que sobrou (`lacunas`)

`tools/b05_desfazer.py` (passo no CI) confere que cada trecho citado ainda existe. Achados durante a
correção e **não corrigidos** aqui:

- limites de parâmetros e valores de vínculos ainda se juntam pelo nome, como os nós antes (visto no
  código, não reproduzido);
- cores, emissão, opacidade e limiar; máscaras do composite; área da câmera; informação de camadas
  falsa: vistos no código, não reproduzidos.

## Máscaras perdidas ao regenerar IDs: corrigido em 22/12/2026

A máscara guarda o ID do nó que recorta, separado do próprio nó. Regenerar IDs, reparo completo e
verificar INP trocavam só o ID do nó: na tela nada mudava, mas o projeto salvo reabria sem nenhuma
máscara. No editor antigo, a Aka perdeu as 22. Agora `NodeIDsAction` atualiza as máscaras de partes e de
composites ao trocar, desfazer e refazer; a Aka reabre com as 22. O teste do editor confere isso em todos
os arquivos salvos e reabre o projeto depois de cada troca de IDs. Um projeto já salvo sem as máscaras não
volta: o ID antigo não diz mais qual era o nó.
