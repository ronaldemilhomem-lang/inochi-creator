# ADR-001 — base candidata para o piloto da fundação

Data: 30/11/2026. Estado: **seleção estática concluída em A03; aprovação de build pendente**.

## Decisão

Usar o Creator de `dba60811cff224f8cc9ce367b1d9291bfa5f7640`, preservando as correções locais verificadas na A02, como candidato ao piloto A04–A06. O conjunto de alterações de implementação disponível na decisão está no commit `ceec86fafd1f1ed7a7f97c2359bb37aea908e6af`. A branch original `v0_8` continua preservada; o trabalho ocorre em `codex/a01-fundacao`.

Manter a tag v0.8.6, commit `371e5f4e21117102dbecc82371bfd9a6e2f5df02`, como referência de comparação. A03 não aprova nenhuma combinação Creator/SDK/Session/binding, nem substitui a compilação por uma preferência de versão. `BASE.lock` continua com `candidate_not_approved` e `approved_combination: null`.

## Razões verificadas

- A branch `v0_8` do upstream consultada aponta para o mesmo commit do fork auditado. O histórico local recuperado confirma 35 commits posteriores à tag, alterando 53 arquivos.
- Os commits incluem tratamento de erro de abertura, proteção de crashdump, confirmação antes de fechar, validação de parâmetros, inicialização SDL e correção do atalho MSI. Estão presentes no histórico; reaplicá-los criaria duplicação desnecessária.
- O commit `7d947311a458efcecd0378ab474e384e10cf5066` altera conjuntamente o requisito SDK para `~>0.8.7`, o construtor de Shader, SerdeException, o serializador e os controles de luz. Misturar esse Creator com o SDK da tag anterior exige um teste próprio; trocar somente o número do manifesto não é uma correção demonstrada.
- A02 já corrigiu o retorno de falha do salvamento, o predicado de erro de imagem, a configuração de tracking e o parser FFmpeg. A confirmação de fechamento herdada depende da correção SAVE-01 para não fechar após erro de escrita.
- O build Windows já tentou compilar o upstream original e parou no FreeType/cimgui. Nenhum fork avaliado forneceu evidência executada nesta sessão de que substituir integralmente a base resolveria esse bloqueio.

## Alternativas avaliadas

| Alternativa fixada | Inspeção e dependências | Decisão |
|---|---|---|
| Creator v0.8.6, `371e5f4…` | Manifesto `inochi2d ~>0.8.6`, SDL_208; diff até o candidato | Referência comparativa; piloto separado se a combinação atual falhar após fixar dependências. |
| Hakazaba/inochi-creator, `dc186fc…` | Patch PR #471, manifesto `inochi2d ~>0.8.7`, i2d-imgui `~>0.8.0`; LICENSE BSD-2-Clause | Selecionar a ideia de duplicação com histórico e z relativo para adaptação em B05. Excluir do piloto a mudança de zoom e separar a colagem de parâmetros. |
| r888800009/inochi-creator, `a5e5214…` e `3f4e0e1…` | Patches PRs #402/#423; ambos ainda declaram SDK `~>0.8.5` e SDL_208; LICENSE BSD-2-Clause | #402 requer redesenho antes de qualquer adoção. #423 pode ser adaptado em B02 com a API de teclado/foco atual. Não substituir a base pelo fork antigo. |
| nijigenerate/nijigenerate, `4fcb5e1…` | Manifesto e LICENSE, sem auditar o motor: depende de `nijilive ~>0.0.1`, inmath `1.0.6`, psd-d local, OSQP nativo, MCP e vibe-d HTTP | Manter como fonte de pesquisa em P03/P06/P08. Migrar o projeto inteiro mudaria runtime, módulos e dependências antes dos pilotos exigidos. |

SHAs completos, manifestos, licenças e hashes estão em [fontes-externas.json](../evidencias/etapas/dados/a03/fontes-externas.json) e [base-manifestos.json](../evidencias/etapas/dados/a03/base-manifestos.json). Nenhum patch externo foi aplicado nesta etapa. Os avisos originais permanecem; a licença do código não aprova automaticamente ativos de marca ou todas as dependências transitivas.

## Consequências e liberação

A04 deve fixar SDK, Session, i2d-imgui, DCV e dependências transitivas por revisão, obter os gitlinks nativos compatíveis e registrar a toolchain. Os candidatos i2d-imgui 0.8.0 e 0.8.1 devem ser comparados por build real. A seleção nesta ADR pode ser revista com resultados reproduzíveis.

A05 deve obter builds reais e A06 deve abrir, salvar e exportar fixtures autorizadas. A aprovação final depende dessas evidências, da revisão de licenças/ativos e dos testes de fidelidade no Session. A03 libera A04, mantendo A05/A06 e o marco G0 sem aprovação.
