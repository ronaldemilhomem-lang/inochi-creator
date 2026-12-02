# ADR-007 — Corrigir no SDK as três falhas S1 da Q02

Data: 02/12/2026. Estado: **adotada** por decisão do dono do projeto; implementação
pendente, antes da A06.

## Contexto

A Q02 testou o SDK Inochi2D fixado (0.8.7, `e2235f6f29688d4013a0eec116a37ec8af8f1fb5`)
e registrou três achados S1 (`docs/evidencias/etapas/Q02.md`, seção "Achados"):

| ID | Efeito | Casos da Q02 |
|---|---|---|
| `Q02-SER-MODO` | `Stepped` e `Bezier` são aceitos ao carregar um vínculo, mas caem em `assert(0)` ao aplicar; em release, o processo cai. | SER-06, ISO-01, ISO-02 |
| `Q02-SER-LIMITES` | O leitor INP não confere os tamanhos declarados contra o arquivo: JSON maior que o arquivo derruba o processo, e textura truncada é lida além do fim. | ISO-09, ISO-11 |
| `Q02-SER-TIPO` | Nó de tipo desconhecido é descartado em silêncio com a subárvore; salvar de novo perde os dados. | SER-09 |

A Q02 deixou em aberto corrigir no SDK ou proteger no editor.

## Decisão

1. **Corrigir no SDK.** Proteger só no editor não evita a perda de dados do
   `Q02-SER-TIPO`, que acontece dentro do SDK ao carregar e salvar.
2. **O pino do upstream não muda.** O commit fixado em `BASE.lock` continua o mesmo. As
   correções ficam como patches versionados neste repositório. `tools/pinned_deps.py` os
   aplica depois do checkout do SHA, e o relatório registra o hash de cada patch, para que
   qualquer build mostre exatamente o que mudou em relação ao upstream. Não é preciso um
   fork do SDK no GitHub.
3. **Os testes da Q02 viram regressão.** Os casos que hoje documentam a falha (`Tipo.achado`)
   passam a exigir o comportamento correto: recusar com erro o arquivo inválido, sem
   derrubar o processo e sem ler além do fim, e preservar ou recusar explicitamente o nó
   desconhecido, nunca descartar em silêncio.
4. **Licença.** O SDK é BSD-2-Clause. Patches são permitidos, com o aviso mantido; o
   inventário de licenças passa a registrar que o SDK distribuído está modificado.

## Fora desta decisão

Os achados S2 e S3 da Q02 (`Q02-SER-VALIDA`, `Q02-PAR-CONTAGEM` e `Q02-GEO-UV`) não estão
cobertos aqui e continuam aguardando decisão própria.

## Consequências

- A04/A05 (build fixado e reprodutível) precisam continuar verdes com os patches aplicados.
- Enviar as correções ao upstream é opcional e não bloqueia o projeto.
