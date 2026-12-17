# D04 — hierarquia esquelética (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A D04 continua `pendente`** no plano
  (depende da D01, da P06 e da P20). Rascunho: o formato `rig.ivt.json` versão 1 e a referência
  em Python para validar e editar a hierarquia.
- Critério: IDs, pose neutra, ciclos e articulações. Auditoria C05: ossos, pesos, pose neutra e
  limites num `rig.ivt.json` versionado; round-trip preserva os dados.

## Ponto de partida

O editor e o Inochi2D 0.8 não têm ossos. A P06 decidiu avaliar os ossos no runtime estendido (FK,
IK e skinning a cada quadro) e usar o bake só como exportação legada com lista de perdas. Ela também
disse o que o formato guarda por osso. Este rascunho segue isso e a convenção do protótipo
`tools/p06/ivt_ossos.d`: origem no quadro do pai e limite sobre o desvio da pose neutra, em (−π, π].

## Formato (`docs/d04/exemplo.rig.ivt.json`: tronco, cabeça, dois braços e uma mecha, 12 ossos)

- `formato: "rig.ivt"`, `versao: 1`.
- Por osso: `id` (texto estável, não muda ao renomear), `nome`, `pai` (id ou nulo), `origem`
  [x, y] no quadro do pai, `angulo_repouso` (pose neutra), `comprimento`, `limite` [mín, máx] ou
  nulo.
- Por malha: número de vértices e, por vértice, até 4 pares [osso, peso].
- A ordem dos ossos no arquivo não importa: o canônico põe pai antes do filho, e essa é a ordem de
  índices do runtime.

## Regras (`tools/d04_esqueleto.py`)

| Confere | Como |
|---|---|
| IDs | sem id vazio nem repetido |
| Pais e ciclos | pai existe; ciclo é recusado mostrando o caminho (ex.: corpo → pescoço → cabeça → corpo) |
| Números | origem, ângulo e comprimento finitos; comprimento ≥ 0; limite em (−π, π] com mín ≤ máx |
| Articulação | filho que não nasce na ponta do pai é permitido (ombro, mecha), mas sai como aviso |
| Pesos (R08) | ≤ 4 influências, nenhum negativo, soma 1 ± 0,001, osso existente, nenhum vértice sem influência |
| Round-trip | ler e escrever o canônico dá os mesmos bytes, em qualquer ordem de entrada |

Edição sem mudar a pose neutra no mundo:
- **reparentar** recalcula a origem e o ângulo no quadro do novo pai e recusa ciclo;
- **remover** passa os filhos para o avô e os pesos do osso para o avô, e devolve um relatório do
  que mudou. Se o osso era raiz, as influências ficam sem dono e a validação reprova. O peso nunca é
  zerado em silêncio.

Testes: `tests/foundation/test_d04_esqueleto.py` (12 casos: exemplo, ciclo, IDs/pais/números,
pesos, round-trip, ordem, FK, reparentar, recusar ciclo, remover osso do meio e remover raiz). O
exemplo é validado no CI.

## Proposta (depois da P20)

1. Nó "Esqueleto" no editor com o painel de hierarquia (arrastar para reparentar, com a recusa de
   ciclo), pose neutra editável e limites por articulação (R11).
2. Gravar o `rig.ivt.json` dentro do projeto (formato da C09) e conferir o round-trip a cada
   salvamento.
3. FK/IK na D05 e pesos/runtime na D06, sobre este formato.
