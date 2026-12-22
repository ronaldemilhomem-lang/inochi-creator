# B02 — menus e atalhos (no editor)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A B02 continua `pendente`** no plano
  (depende da B01, que depende da P20). Rascunho do documento que a U02 pede, antes do código.
- Critério da U02: 100% dos itens documentados em `docs/ui/menus.md` (nome, atalho, quando fica
  habilitado, ação) e nenhum item sem ação.

## O que foi feito

- `docs/ui/menus.json` (fonte) e `docs/ui/menus.md` (gerado): os 10 menus do plano (Arquivo,
  Editar, Ver, Modelo, Rig, Física, Animação, Rastreamento, Exportar, Ajuda), **88 itens** e
  **37 atalhos**. 53 itens vêm do editor original (com o rótulo de lá) ou de atalhos que já existem
  sem item de menu; 35 são novos e citam a etapa que os entrega (B04, C01, C04, D02, D04, D06,
  F01–F04, G01–G06, H01–H04, I02–I06, J02, J03).
- `tools/b02_menus.py check` (passo no CI): menus na ordem do plano, ids únicos, todo item com
  nome/atalho/ativo/ação, **nenhum atalho repetido**, rótulo "existente" tem de existir em
  `mainmenu.d`, etapa "nova" tem de existir no plano, e **todo item do menu do editor original
  tem destino** (mapeado ou removido com motivo). O `.md` tem de estar em dia com o `.json`.

## Decisões do rascunho (para revisão do dono)

- Sai o item "Donate" (doação para o Inochi2D). O menu Tools é dividido entre Modelo e Ver.
- Configurações sai de Editar e vai para Arquivo (Ctrl+,).
- Quadro-chave passa a ser **K** e remover **Shift+K**; N/Insert e R/Delete do original continuam
  como alternativos.
- Recortar/Copiar/Colar estão desligados no original; aqui ganham ação (copiar nós).
- Fora do escopo: os menus de contexto dos painéis (B03).

## Falta (depois da P20 e da B01)

Trocar o `mainmenu.d` para seguir o mapa, com um teste na automação que abre cada menu e confere
que o item existe, o atalho funciona e o estado ativo bate com a coluna "Ativo quando".

## Aplicada no editor (22/12/2026)

O dono escolheu começar a fase B antes do G0, em PRs separados e sem merge. Este item vale sobre o
"Falta" acima.

- `source/creator/widgets/menuitems.d` tem o nome e o atalho de cada item. O menu (`mainmenu.d`), o
  teclado e a janela **Ajuda > Atalhos de teclado** leem a mesma tabela, e `tools/b02_menus.py check`
  compara a tabela com `docs/ui/menus.json` nos dois sentidos.
- Menus no editor: Arquivo, Editar, Ver, Modelo, Rig, Física, Animação, Exportar e Ajuda.
  **Rastreamento fica de fora até a fase I**: nenhum item dele funcionaria hoje. Itens de outras
  etapas também não aparecem.
- Funções novas: recortar, copiar, colar, duplicar e excluir nós (todas com desfazer), enquadrar o
  modelo (F), reiniciar a física, Ctrl+Y para refazer e K / Shift+K para keyframes.
- A cópia de um nó dividia malha e máscaras com o original em `recursiveDuplicate`; agora é
  independente. Vínculos de parâmetros não são copiados com o nó.
- Saíram: "Mesclar > Projeto" (não fazia nada), "Verificar arquivo INP" (só repetia o reparo
  completo) e "Donate". Relatar problema, sugerir função e Discord ficam escondidos porque
  apontavam para o Inochi2D e o repositório do fork está com Issues desligado.

### Conferido no container (Linux, build `linux-automacao`)

- Os 9 menus abertos e olhados em pt-BR.
- Com a Aka.inx: duplicar, desfazer, refazer e excluir, com a imagem do modelo sem mudança; Skirt
  duplicada e colada e o projeto salvo: 100 nós viram 116, nenhum UUID repetido nem máscara solta.
  Depois de desfazer tudo e salvar, voltam os 100 nós.
- Animação nova: quadros 0, 5, 6 e 7 com K e Shift+K no 6; o arquivo salvo tem as chaves 0, 5 e 7.
- Ctrl+Shift+P, Ctrl+A, Esc, F e Ctrl+/ usados pelo teclado.

Não testado: Windows com placa de vídeo real e cada atalho um a um em automação.

Achado antigo, não corrigido aqui: selecionar um nó no Inspetor grava um `\0` no fim do nome dele.
