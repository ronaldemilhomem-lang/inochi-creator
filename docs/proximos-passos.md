# Sequência concreta A02–A06

| Etapa | Trabalho imediato | Evidência necessária para concluir |
|---|---|---|
| A02 | Concluída: reproduções e correções de save, erro de imagem e configuração de tracking; ver relatório | Suíte de 14 blocos D e evidências; integração gráfica/dispositivos fica nas etapas próprias. |
| A03 | Concluída: 35 commits inventariados; quatro patches de PRs e três forks avaliados no escopo documentado | CSV por commit, snapshots com hashes, ADR-001 e relatório A03; aprovação de build permanece pendente. |
| A04 | Liberada: fixar a combinação candidata; conferir resolução DUB; obter SDK/binding/DCV e submódulos por SHA | BASE.lock com revisões/hashes e resolução rastreada; toolchain Windows e inventário de ativos/DLLs; aprovação da combinação sustentada pelos pilotos reais. |
| A05 | Compilar original em Windows x64, sem mudanças de arquitetura; repetir em ambiente limpo | Logs completos com exit code e versões, executável e hash, dois builds verificáveis e CI funcional. |
| A06 | Executar casos de abrir/salvar/exportar e recuperação; empacotar referência | Fixtures autorizadas, comparação de arquivos/render e pacote de referência; instalação testada. |

Q01, P01/P02 e análise de CI podem avançar sem adicionar recursos dependentes ao aplicativo. Não tratar a versão escolhida automaticamente pelo resolvedor DUB como aprovada. A escolha de runtime para ossos/física permanece em P06 antes de D04–D06.

## Tentativa inicial de compilação

Com o source original intacto e LDC 1.40.0, foi executado `dub build --compiler=ldc2 --config=linux-full --yes`. O resolvedor iniciou downloads de i2d-imgui 0.8.1, mir-core 1.7.4, SDK 0.8.7, inmath 1.3.2 e dcv 0.3.0. A tentativa inicial atingiu o limite diagnóstico de 180 s, exit code 124, sem chegar à compilação. Isso identifica resolução aberta; não comprova incompatibilidade dessas versões.

A tentativa adicional no working tree com a correção A02 aproveitou o cache e continuou a obter dependências, mas também atingiu o limite de 600 s (exit 124), sem compilação do editor. Os logs e os resultados das duas tentativas estão em `docs/evidencias/etapas/dados/`. O CI inclui um diagnóstico separado do original Windows para obter um resultado na plataforma-alvo. O aplicativo, o instalador e o uso offline continuam sem validação nesta entrega de auditoria.

O diagnóstico Windows foi executado: recursos Win32 e várias dependências D compilaram; o build falhou ao configurar cimgui/FreeType no i2d-imgui 0.8.1. A próxima ação nativa é obter a revisão compatível do binding com os gitlinks/submódulos fixados, registrar suas licenças e repetir o build. Não resolver copiando DLLs de origem desconhecida ou trocando versões sem registrar a combinação. Ver relatório A05.

## Entrada concreta em A04 após A03

1. Partir do Creator `dba60811cff224f8cc9ce367b1d9291bfa5f7640` e manter separada a referência original dos ajustes A02. Conferir o manifesto SDK `~>0.8.7` e a tag comparativa `~>0.8.6`; as mudanças de API de `7d94731…` precisam acompanhar o SDK.
2. Comparar i2d-imgui 0.8.0/0.8.1 em checkouts reais com submódulos nos gitlinks, usando o registro já existente em `evidencias/etapas/dados/i2d-imgui-081-gitlinks.json`. Conter downloads implícitos de branches de dependências no CMake.
3. Fixar a resolução DUB completa e as revisões SDK/Session/DCV; conferir fonte, licença, hashes e dependências dos componentes escolhidos. Não migrar para nijilive/nijigenerate sem o piloto de runtime P06.
4. Preparar recursos Win32 sem resolver o binding em configuração diferente da usada pelo build principal; registrar MSVC/Windows SDK/LDC/CMake e a configuração CRT selecionada. Essa diferença foi observada no diagnóstico anterior e precisa de repetição controlada.
5. Repetir o build diagnóstico e registrar o primeiro erro real ou os artefatos gerados. A05/A06 exigem compilação e execução próprias; teste isolado de contratos não substitui abrir/salvar/exportar.

Decisões dos PRs #471/#423/#438 ficam ligadas a B05/B02/C04–C06, respectivamente. #402 requer redesenho para preservar a confirmação de saída e o trabalho em segundo plano. Ver A03 e ADR-001 para critérios e revisões exatas.
