# Sequência concreta A02–A06

| Etapa | Trabalho imediato | Evidência necessária para concluir |
|---|---|---|
| A02 | Concluída: reproduções e correções de save, erro de imagem e configuração de tracking; ver relatório | Suíte de 14 blocos D e evidências; integração gráfica/dispositivos fica nas etapas próprias. |
| A03 | Concluída: 35 commits inventariados; quatro patches de PRs e três forks avaliados no escopo documentado | CSV por commit, snapshots com hashes, ADR-001 e relatório A03; aprovação de build permanece pendente. |
| A04 | Concluída: 38 dependências fixadas por SHA sem registro DUB; original e fork compilados em Windows x64 (CI) e Linux; ADR-002 | BASE.lock schema 2, `dub.selections.json` versionado, relatório A04 e anotações do CI; combinação selecionada, não aprovada. |
| A05 | Concluída: dois builds limpos por execução; Windows idêntico bit a bit com `/Brepro` (ADR-003); `.exe` executado no runner com Mesa llvmpipe; logs integrais retidos | Relatório A05, `dados/a05/`, runs 46561867987 e 46563899349. |
| A06 | Depende de A05 (concluída), Q01 e P01. Executar casos de abrir/salvar/exportar e recuperação; empacotar referência | Fixtures autorizadas, comparação de arquivos/render e pacote de referência; instalação testada. |

Q01, P01/P02 e análise de CI podem avançar sem adicionar recursos dependentes ao aplicativo. Não tratar a versão escolhida automaticamente pelo resolvedor DUB como aprovada. A escolha de runtime para ossos/física permanece em P06 antes de D04–D06.

## Próximas entregas após A05

O grafo libera Q02 e mantém P01, P02, Q07 e Q01 (em andamento). A06 espera Q01 e P01.

1. **P01, caminho crítico:** inventário SPDX dos 38 pacotes e 7 submódulos a partir do `BASE.lock`, incluindo os oito pacotes sem arquivo de licença na raiz (A04-LIC-01) e o `silly`, cuja licença só pode ser conferida pelo CI. Também os avisos de fontes/ícones em `res/` e as obrigações do runtime Visual C++ e do FreeType (FTL/GPL-2).
2. **Q01:** fixtures autorizadas (modelos de 30/150/400 camadas, próprios ou licenciados) e perfis de hardware; necessárias para A06.
3. **Q02:** testes unitários de geometria, parâmetros, física e serialização sobre o build fixado; usar o CI existente.
4. **A06**, quando liberada: abrir/salvar/exportar no `.exe` reproduzível, usando a fumaça Windows como base de automação.

Decisões dos PRs #471/#423/#438 ficam ligadas a B05/B02/C04–C06. O #402 requer redesenho. Ver A03 e ADR-001.
