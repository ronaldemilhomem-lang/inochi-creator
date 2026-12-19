# C03 — extrair contornos (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A C03 continua `pendente`** no plano
  (depende da B06, da P04 e da P20). Rascunho: o que falha no gerador de hoje, o contrato do shim e
  um oráculo para testar a integração.
- Critério: alfa, ilhas, buracos e simplificação. A P04 já escolheu o pipeline: marching squares,
  filtro de área de 4 px², margem de 1 px, Douglas–Peucker de 1 px e interseção com a imagem, com o
  Clipper2 em 1/1024 px (C++). Falta levar isso para dentro do editor.

## Lacunas do gerador de contorno original (`docs/c03/contornos.json`, conferidas no CI)

| Lacuna | Prioridade |
|---|---|
| As ilhas nunca são separadas: o laço por ilha só marca rótulos de pixels transparentes, e o `bwlabel` do dcv dá rótulo 0 a todo o fundo; o laço roda uma vez, sobre a área transparente | alta |
| Delaunay sem restrição cobre o fecho convexo: buracos e concavidades entram na malha | alta |
| Contorno com menos de 10 pontos é descartado sem aviso (provável causa da cobertura zero em 8 peças reais na P04) | alta |
| Cópias do contorno escaladas em volta do centro (0,1 a 1,1) põem vértices fora da peça | média |
| O espelho vertical chega na reamostragem mas não é usado | média |
| Pontos escolhidos só por distância, sem olhar a curvatura: cantos e pontas cortados | média |

A primeira lacuna foi conferida no código do dcv fixado (`measure/label.d`: o fundo recebe
`background_label = 0`). Ela explica as sobreposições que a P04 mediu em ilhas, ruído e côncavo.

## Contrato do shim (`contrato_shim` no JSON)

`extern "C"` em C++17 (`/MT` no Windows, como o piloto da P03), sobre o Clipper2 fixado na P04:
`ivt_contornos_extrair(alfa, largura, altura, passo_linha, params, &saida)` devolve anéis com tipo
(externo ou buraco), pai, área e pontos em 1/1024 px; `ivt_aneis_liberar` libera. Nenhuma exceção
atravessa a fronteira. Imagem vazia dá 0 anéis, e o editor cai no quad, como hoje. O editor converte
para coordenadas centradas na textura.

Predefinições: **Normal** (margem 1, eps 1, medida na P04), **Menos triângulos finos** (2 e 2,
medida na P04: finos 19% → 7%, sobra 2,8% → 5,4%) e **Peças finas** (limiar 1, eps 0,5; ainda sem
medida, calibrar com cílios e pálpebras). O check reprova `eps > margem`, a regra da P04 que mantém
todo centro opaco dentro.

## Oráculo de topologia (`tools/c03_contornos.py`)

Versão curta em Python, sem dependências: bordas entre pixel opaco e transparente com o opaco à
esquerda, anéis com pixels diagonais unidos (como na P04), filtro de área, Douglas–Peucker,
externo/buraco pelo sinal da área, pai e nível de cada anel. O shim tem de concordar com ele nas
contagens e na hierarquia; a geometria exata continua sendo a do pipeline da P04.

No corpus da P04: anel = 1 ilha e 1 buraco; ilhas = 3; buraco com ilha = 2 ilhas e 1 buraco, com a
ilha de nível 2 dentro do buraco; borda fina = moldura com furo e a diagonal dentro; vazio = nada.
Nenhum anel simplificado se cruza. Testes: `tests/foundation/test_c03_contornos.py` (9 casos,
menos de 2 s).

## Proposta (depois da P20)

1. Shim `ivt_contorno` com o código do harness da P04 (marching squares + Clipper2), compilado no
   build fixado, com o teste de concordância contra o oráculo no corpus.
2. O gerador novo entra ao lado do original na lista de geradores; o original fica como alternativa
   (C04).
3. Avisar quantos anéis o filtro de área tirou, em vez de sumir com peças pequenas em silêncio.
