# Sequência concreta A02–A06

| Etapa | Trabalho imediato | Evidência necessária para concluir |
|---|---|---|
| A02 | Reproduzir SAVE-01 em cópia descartável; testar mensagens curtas em importação/FFmpeg; pesquisar issues relacionadas | Casos, revisão, resultados reais e regressão; distinguir suspeitas estáticas de reprodução. |
| A03 | Examinar os 35 commits entre tag e fork e PRs/issues correspondentes | Registro por correção: problema, SHA/PR, licença, benefício, teste e decisão de reaproveitamento. |
| A04 | Escolher base; conferir resolução DUB completa; obter SDK/binding/DCV e submódulos por SHA | BASE.lock aprovado, resolução DUB rastreada, toolchain Windows e inventário de ativos/DLLs. |
| A05 | Compilar original em Windows x64, sem mudanças de arquitetura; repetir em ambiente limpo | Logs completos com exit code e versões, executável e hash, dois builds verificáveis e CI funcional. |
| A06 | Executar casos de abrir/salvar/exportar e recuperação; empacotar referência | Fixtures autorizadas, comparação de arquivos/render e pacote de referência; instalação testada. |

Q01, P01/P02 e análise de CI podem avançar sem adicionar recursos dependentes ao aplicativo. Não tratar a versão escolhida automaticamente pelo resolvedor DUB como aprovada. A escolha de runtime para ossos/física permanece em P06 antes de D04–D06.

## Tentativa inicial de compilação

Com o source original intacto e LDC 1.40.0, foi executado `dub build --compiler=ldc2 --config=linux-full --yes`. O resolvedor iniciou downloads de i2d-imgui 0.8.1, mir-core 1.7.4, SDK 0.8.7, inmath 1.3.2 e dcv 0.3.0. A tentativa inicial atingiu o limite diagnóstico de 180 s, exit code 124, sem chegar à compilação. Isso identifica resolução aberta; não comprova incompatibilidade dessas versões.

A tentativa adicional no working tree com a correção A02 aproveitou o cache e continuou a obter dependências, mas também atingiu o limite de 600 s (exit 124), sem compilação do editor. Os logs e os resultados das duas tentativas estão em `docs/evidencias/etapas/dados/`. O CI inclui um diagnóstico separado do original Windows para obter um resultado na plataforma-alvo. O aplicativo, o instalador e o uso offline continuam sem validação nesta entrega de auditoria.

O diagnóstico Windows foi executado: recursos Win32 e várias dependências D compilaram; o build falhou ao configurar cimgui/FreeType no i2d-imgui 0.8.1. A próxima ação nativa é obter a revisão compatível do binding com os gitlinks/submódulos fixados, registrar suas licenças e repetir o build. Não resolver copiando DLLs de origem desconhecida ou trocando versões sem registrar a combinação. Ver relatório A05.
