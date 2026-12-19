# C04 — integrar triangulação (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A C04 continua `pendente`** no plano
  (depende da C03 e da P20). Rascunho: como a malha gerada entra no editor e uma medição que muda o
  plano da integração.
- Critério: usar o vencedor da P04 (CDT com pontos internos) e preservar a alternativa original.

## Achado principal: o editor refaz os triângulos a partir das arestas

O `IncMesh` não guarda triângulos, só vértices e ligações. Ao aplicar a malha, o `mExport` procura
três vértices ligados dois a dois e faz deles um triângulo. Uma malha válida pode voltar diferente:

- **buraco triangular** volta preenchido (a malha cobre o transparente);
- **triângulo grande com vértices dentro** volta por cima das faces (sobreposição).

Medição (`tools/c04_triangulacao.py ida-e-volta`, harness da P04 compilado aqui com g++ nos commits
fixados do CDT e do Clipper2):

| Entrada | Malhas com fantasma | Fantasmas |
|---|---|---|
| Corpus da P04 (9 imagens; ruído e grande ficaram fora por lentidão do gerador em Python) | 0 | 0 |
| Fuzz da P04, 200 manchas com buracos | 16 | — |
| Fuzz da P04, 200 ruídos | 123 | — |
| Total do fuzz (400, semente 20261204), cdt e cdt-interno iguais | 139 | 840: 760 buracos triangulares e 80 com vértices dentro |

A P04 mediu a malha na saída do harness, antes do editor. Ligar o CDT direto no `IncMesh` traria
esses defeitos de volta. As 157 texturas reais da P04 não estão aqui (vêm dos modelos no CI); a
medição nelas fica para quando a C04 começar.

## Outras lacunas (`docs/c04/triangulacao.json`, conferidas no CI)

| Lacuna | Prioridade |
|---|---|
| O filtro que deveria recusar triângulo cruzado usa o mesmo vértice três vezes (`+0` nos três) e nunca recusa nada | alta |
| O Delaunay próprio depende de números mágicos ("fudge factors") e cobre buracos | média |
| O gerador ativo começa sempre no primeiro da lista e não é lembrado | baixa |

## Proposta (depois da P20)

1. O `IncMesh` passa a guardar a lista de faces; o `mExport` usa essa lista. As ligações continuam
   para a edição à mão. Corrigir também o filtro (`+0`, `+1`, `+2`).
2. Gerador "CDT (P04)" primeiro na lista, com as predefinições da C03; o de hoje continua como
   "Contorno (antigo)", com o mesmo resultado (régua da P04).
3. Aceite: 0 fantasmas e 0 faces perdidas na ida e volta (corpus, fuzz e texturas reais); a ação
   `automalha` com o tipo `cdt` dá as métricas do harness; desfazer volta a malha anterior (B05).

Testes: `tests/foundation/test_c04_triangulacao.py` (7 casos: quadrado sem fantasma, triângulo com
ponto dentro, buraco triangular, saída do comando e a lista de lacunas).
