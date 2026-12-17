# B02 — menus e atalhos (rascunho)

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
