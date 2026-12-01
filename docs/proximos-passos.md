# Sequência concreta A02–A06

| Etapa | Trabalho imediato | Evidência necessária para concluir |
|---|---|---|
| A02 | Concluída: reproduções e correções de save, erro de imagem e configuração de tracking; ver relatório | Suíte de 14 blocos D e evidências; integração gráfica/dispositivos fica nas etapas próprias. |
| A03 | Concluída: 35 commits inventariados; quatro patches de PRs e três forks avaliados no escopo documentado | CSV por commit, snapshots com hashes, ADR-001 e relatório A03; aprovação de build permanece pendente. |
| A04 | Concluída: 38 dependências fixadas por SHA sem registro DUB; original e fork compilados em Windows x64 (CI) e Linux; ADR-002 | BASE.lock schema 2, `dub.selections.json` versionado, relatório A04 e anotações do CI; combinação selecionada, não aprovada. |
| A05 | Concluída: dois builds limpos por execução; Windows idêntico bit a bit com `/Brepro` (ADR-003); `.exe` executado no runner com Mesa llvmpipe; logs integrais retidos | Relatório A05, `dados/a05/`, runs 46561867987 e 46563899349. |
| A06 | Depende de A05 (concluída), Q01 e P01. Executar casos de abrir/salvar/exportar e recuperação; empacotar referência | Fixtures autorizadas, comparação de arquivos/render e pacote de referência; instalação testada. |

Q01, P01/P02 e análise de CI podem avançar sem adicionar recursos dependentes ao aplicativo. Não tratar a versão escolhida automaticamente pelo resolvedor DUB como aprovada. A escolha de runtime para ossos/física permanece em P06 antes de D04–D06.

## Próximas entregas após P01

P01 concluída. O grafo libera P03 e mantém P02, Q02, Q07 e Q01 (em andamento). A06 espera a Q01.

1. **Decisões do dono (ADR-004):** aprovar FTL, Bitstream-Vera e SunPro como permissivas; escolher como entregar o runtime Visual C++; definir a identidade visual. Não bloqueiam P03/Q02, mas bloqueiam qualquer distribuição.
2. **Q01:** fixar os perfis de hardware e as fixtures. Aka/Midori estão autorizados (CC BY 4.0), baixados e conferidos por SHA-256; as três fixtures procedurais (30/150/400 camadas) e sete entradas inválidas foram geradas; roundtrips SDK e downloads oficiais foram conferidos. Faltam registrar/revisar os perfis reais Windows mínimo/recomendado e suas condições de ensaio.
3. **P03:** ABI C versionada D/C++ com teste de ida e volta, sobre o build fixado.
4. **Q02:** testes unitários de geometria, parâmetros, física e serialização.
5. **A06**, quando liberada: reobter/conferir Aka/Midori e corpus Q01, abrir/salvar/exportar no `.exe` reproduzível e empacotar com `THIRD-PARTY-NOTICES.txt`.

Decisões dos PRs #471/#423/#438 ficam ligadas a B05/B02/C04–C06. O #402 requer redesenho. Ver A03 e ADR-001.
