# ADR-007 — Corrigir no SDK as três falhas S1 da Q02

Data: 02/12/2026. Estado: **adotada** por decisão do dono do projeto e **implementada** na
branch `inochivtuber/adr007-sdk` (commits `79ff6b5` e `cb2390a`; CI 46998890926 verde).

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

## Implementação

| Patch | Achado | Mudança | Casos |
|---|---|---|---|
| `patches/inochi2d/0001-q02-ser-modo.patch` | `Q02-SER-MODO` | `inIsBindingInterpolateMode`: só `Nearest`, `Linear` e `Cubic`. O carregamento e o setter recusam os outros modos; o `assert(0)` fica inalcançável. | SER-06, ISO-01, ISO-02 |
| `patches/inochi2d/0002-q02-ser-limites.patch` | `Q02-SER-LIMITES` | `inLoadINPPuppet` lê tudo por `take()`, que recusa tamanho além do fim do arquivo. | ISO-09, ISO-11 |
| `patches/inochi2d/0003-q02-ser-tipo.patch` | `Q02-SER-TIPO` | Nó de tipo desconhecido devolve `SerdeException` com o nome do tipo, e o carregamento falha. | SER-09 |

O editor só oferece `Nearest`, `Linear` e `Cubic` para vínculos (`panels/parameters.d`), então o
setter mais rígido não muda a interface. A linha do tempo de animações continua com `Stepped`.

Mecanismo (`tools/pinned_deps.py`):
- `BASE.lock` declara `patches` (arquivo, SHA-256 e achado) e `patch_decision`;
- `load_lock` confere cada hash;
- `fetch_one` verifica o checkout do upstream e só então aplica os patches;
- `checkout_matches` aceita o checkout só se os arquivos rastreados forem iguais ao commit
  fixado com exatamente esses patches; Q03, Q07 e Q08 usam essa conferência no lugar do
  antigo "sem diferenças".

Resultados:
- Linux local, com os patches: 77/77, cobertura acima da linha de base (`binding.d` 85,2%) e 16
  casos de achado em vez de 22 (`dados/adr007/local-linux-corrigido/`).
- Controle local, mesmos testes sem os patches: 71 aprovados e os 6 casos acima reprovados
  (`dados/adr007/local-linux-controle-sem-patches/`). Ou seja, os testes detectam as falhas.
- CI 46998890926 (`cb2390a`), resumo em `dados/adr007/ci-46998890926-resumo.json`:
  - Q02 Linux 77/0, com mutações 16/16;
  - Q02 Windows 69/0 (o ISO-11 precisa de OpenGL e é pulado no Windows);
  - A04: os quatro builds verificados com 38 pacotes;
  - A05 Windows idêntico bit a bit; no Linux, o executável já diferia antes desta mudança;
  - Q08: só o `ISO-03` (`Q02-GEO-QUAD`) continua como diagnóstico conhecido;
  - Q01: ida e volta no SDK aprovada nos 5 modelos, incluindo Aka e Midori.
- A primeira execução (46997443931) reprovou os quatro builds da A04. O `--deps-dir ./.deps`
  relativo fazia o índice temporário apontar para dentro do checkout de novo. Corrigido em
  `cb2390a`, com um teste que reprova sem a correção.

## Fora desta decisão

Os achados S2 e S3 da Q02 (`Q02-SER-VALIDA`, `Q02-PAR-CONTAGEM` e `Q02-GEO-UV`) não estão
cobertos aqui e continuam aguardando decisão própria. O mesmo vale para a automação de tipo
desconhecido, que `Puppet` também descarta em silêncio (`puppet.d`, laço de `automation`). A
Q02 não registrou esse caso como achado.

## Consequências

- A04/A05 (build fixado e reprodutível) precisam continuar verdes com os patches aplicados.
- Enviar as correções ao upstream é opcional e não bloqueia o projeto.
