# Sequência concreta A02–A06

| Etapa | Trabalho imediato | Evidência necessária para concluir |
|---|---|---|
| A02 | Concluída: reproduções e correções de save, erro de imagem e configuração de tracking; ver relatório | Suíte de 14 blocos D e evidências; integração gráfica/dispositivos fica nas etapas próprias. |
| A03 | Concluída: 35 commits inventariados; quatro patches de PRs e três forks avaliados no escopo documentado | CSV por commit, snapshots com hashes, ADR-001 e relatório A03; aprovação de build permanece pendente. |
| A04 | Concluída: 38 dependências fixadas por SHA sem registro DUB; original e fork compilados em Windows x64 (CI) e Linux; ADR-002 | BASE.lock schema 2, `dub.selections.json` versionado, relatório A04 e anotações do CI; combinação selecionada, não aprovada. |
| A05 | Liberada. Reter logs integrais do job `pinned-build`; repetir dois builds Windows; investigar A04-REPRO-01; acompanhar o inventário PE/CRT já publicado (A04-CRT-01: VCRUNTIME140/_1); executar o `.exe` (fumaça) | Logs completos com exit code e versões, executável e hash, dois builds verificáveis, critério de reprodutibilidade definido e CI funcional. |
| A06 | Executar casos de abrir/salvar/exportar e recuperação; empacotar referência | Fixtures autorizadas, comparação de arquivos/render e pacote de referência; instalação testada. |

Q01, P01/P02 e análise de CI podem avançar sem adicionar recursos dependentes ao aplicativo. Não tratar a versão escolhida automaticamente pelo resolvedor DUB como aprovada. A escolha de runtime para ossos/física permanece em P06 antes de D04–D06.

## Entrada concreta em A05 após A04

1. Usar o job `pinned-build`. O original `dba6081` e o fork já compilam no Windows com o `BASE.lock` atual, e o diagnóstico antigo não fixado continua só para comparação.
2. Repetir a cópia dos logs integrais (como em `dados/a04/ci-46554958165-*-build.log`) para `dados/a05/`. Os artefatos do CI expiram em 14 dias, e os logs dos jobs expiram conforme a retenção do repositório.
3. Definir o critério de reprodutibilidade: bit a bit, que exigiria investigar a ordem de módulos no LDC e usar `/Brepro` no MSVC, ou equivalência documentada.
4. Executar o `.exe` em Windows. O runner não tem GPU, então usar OpenGL por software (Mesa) apenas como fumaça. Registrar a validação em GPU real e em Windows 10/11 limpo separadamente (Q09/Q14).
5. Não alterar `source/` em A05, exceto correções de build documentadas. A04-DBUS-01, A04-DUMP-01 e A04-VER-01 seguem para as etapas próprias.

Decisões dos PRs #471/#423/#438 ficam ligadas a B05/B02/C04–C06. O #402 requer redesenho para preservar a confirmação de saída e o trabalho em segundo plano. Ver A03 e ADR-001.
