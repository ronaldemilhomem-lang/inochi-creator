# C06 — editor e validador de malha (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A C06 continua `pendente`** no plano
  (depende da C05, da B05 e da P20). Rascunho: o validador (regra e oráculo) e as lacunas do
  caminho que aplica a malha.
- Critério: edição, winding, área, índices e triângulos inválidos.

## Lacunas (`docs/c06/validador.json`, conferidas no CI)

| Lacuna | Prioridade |
|---|---|
| A malha é aplicada sem nenhuma conferência (degenerado, sobreposto, índice inválido vão direto para o modelo e as deformações) | alta |
| O `fixWinding` do Inochi2D só olha o sinal da área: triângulo de área zero passa e some na tela, mas fica no modelo | média |
| Mudar o número de vértices recalcula as deformações de todos os parâmetros sem mostrar o que mudou | média |
| Vértice sem triângulo vai para o modelo e ocupa chave de deformação | baixa |

Relacionadas, já listadas antes: o filtro de interseção quebrado e os triângulos fantasma (C04), o
limite de 16 bits (C05) e o desfazer da malha (B05).

## Validador (`tools/c06_malha.py`)

| Tipo | O que confere |
|---|---|
| Erro | índices fora ou não múltiplos de 3; mais de 65.535 vértices; triângulo degenerado; sobreposição (arestas que se cruzam ou vértice dentro de outro triângulo); aresta usada por mais de 2 triângulos |
| Aviso | winding misto (o editor já vira); triângulo repetido; vértice solto; dois vértices na mesma posição |

Erro: não aplica sem o usuário confirmar, e os triângulos ficam marcados no viewport. Aviso:
aplica e mostra. A lista em `regras` do JSON tem de ser igual à do validador (o check confere).

`corrigir` resolve o que dá sem decidir pelo usuário: vira o winding, tira degenerados, repetidos
e vértices soltos e devolve o mapa antigo → novo para remapear as deformações. Sobreposição e aresta
não manifold ficam com o usuário (ou gerar de novo).

Conferência: as 9 malhas do CDT da P04 (corpus, harness compilado na C04) passam sem erro nem
aviso. Testes: `tests/foundation/test_c06_malha.py` (11 casos).

## Proposta (depois da P20)

1. Validador em D com as mesmas regras, rodando antes do `rebuffer`; o oráculo em Python fica como
   teste de concordância.
2. Painel "Problemas da malha" com a lista e botão "Corrigir o que dá", num só passo de desfazer.
3. Resumo antes de aplicar: vértices +/−, triângulos e chaves de deformação recalculadas.
