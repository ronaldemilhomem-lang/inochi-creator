# B05 — desfazer/refazer (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A B05 continua `pendente`** no plano
  (depende da B02 e da P20). Rascunho: o levantamento do que falta, antes do código.
- Critério: comandos reversíveis, transações e limites de memória. U03: todo botão que altera o
  modelo pode ser desfeito.

## O que o editor já tem

Pilha de ações (`core/actionstack.d`) com grupos (`GroupAction`, transação), níveis (pilhas
aninhadas para o editor de malha) e mescla de ações seguidas. Ações para nós, parâmetros,
vínculos, malha e drawables em `source/creator/actions/`.

## Lacunas encontradas (`docs/b05/lacunas.json`)

Busca no código por tudo que muda o modelo fora das ações, depois leitura caso a caso: 153
trechos, 98 sem ação por perto; a maioria é carregar imagens da interface, importar (que cria um
projeto novo) ou ferramenta de malha que grava a ação ao aplicar. Sobram **12 lacunas reais, 7 de
prioridade alta**:

- renomear nó; modo de mistura (parte e composite); trocar/tirar textura de slot; centralizar nó;
  duplicar nó; mesclar PSD; mesclar KRA (alta);
- propagar MeshGroup; mostrar/ocultar (árvore e rótulo); ferramentas de textura do menu;
  reparo e regenerar IDs (média).

E o **limite é de 100 ações, não de memória** (`MaxUndoHistory`): trocar uma textura grande conta
igual a trocar um nome.

`tools/b05_desfazer.py` (passo no CI) confere que cada trecho citado ainda existe: quando a lacuna
for corrigida ou o código mudar, o CI avisa para revisar a lista.

## Proposta para a B05 (depois da P20)

1. Uma ação para cada lacuna alta (as propostas estão no JSON), com teste na automação: fazer,
   desfazer, refazer e comparar o projeto salvo byte a byte.
2. Limite por bytes além do número: cada ação informa quanto guarda; acima do teto (padrão
   512 MB), as mais antigas saem.
3. Operações em massa (mesclar, ferramentas de textura, reparo): ponto de restauração do projeto
   (B06) em vez de guardar tudo na pilha.
