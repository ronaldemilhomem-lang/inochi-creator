# Coordenação de desenvolvimento — InochiVTuber

**Versão:** 1.0 | **Data:** 14/12/2026
**Responsável final:** proprietário do projeto.
**Estado:** divisão inicial definida a pedido do proprietário; Claude precisa tomar ciência antes de iniciar qualquer tarefa reservada ao Codex.

Este documento complementa o Plano Mestre e `docs/proximos-passos.md`. Não altera requisitos, dependências, critérios de aprovação ou o percentual de conclusão. É o registro compartilhado de responsáveis e de limites de edição. A cópia canônica fica na branch `coordenacao/claude-codex`, arquivo `COORDENACAO-IA.md`.

## 1. Divisão inicial

| Etapa / área | Responsável | Estado de coordenação | Limite do trabalho |
|---|---|---|---|
| P14 — receptor de celular | Claude | Em continuidade; teste real já entregue pelo proprietário | Validar evidências e critérios, concluir ou corrigir o receptor. Codex pode revisar sem editar. |
| P15 — integração de captura/OBS | Claude | Reservada, sujeita ao grafo de dependências | Comparar captura/Spout2/OBS e registrar evidências. |
| P16 — sincronização labial | Codex | Primeira tarefa reservada; início após checagem de conflitos | Comparar Rhubarb Lip Sync e método de energia/formantes, protótipo isolado, visemas editáveis e testes PT-BR. Não alterar rastreamento ou runtime. |
| P17 — PSD | Codex | Reservada para depois de P16, se dependências atendidas | Comparar PhotoshopAPI, ag-psd e PSD SDK; validar camadas, nomes, ordem, offsets, opacidade e visibilidade. Não alterar importador principal. |
| P18 — exportação de mídia | Codex | Reservada para depois de P17, se dependências atendidas | Piloto MP4/GIF, FFmpeg redistribuível, testes de qualidade e consumo. Não alterar exportador principal ou instalador. |
| Q15 — política de segurança | Codex | Reservada; documentação e procedimento independentes | Proposta de SECURITY.md, canal privado e procedimento de resposta. Não divulgar vulnerabilidades não corrigidas. |
| P19/P20 — desempenho e seleção final | Claude | Reservadas; conforme dependências | Consolidar medições, dependências, licenças e aprovações; usar os resultados dos pilotos Codex. |
| Integração B–J, demais Q e decisões de arquitetura | Claude, por padrão | Não atribuídas para execução imediata; respeitar ordem e dependências do plano | Codex só assume uma etapa adicional mediante nova reserva no registro. |

As reservas não significam etapa iniciada ou concluída. Etapas já concluídas não devem ser reabertas sem motivo e autorização. O proprietário pode alterar a divisão. Nenhum dos agentes pode alegar que o outro aceitou a divisão sem confirmação.

## 2. Isolamento de código

- Codex trabalha somente em branches novas `codex/<etapa>-<tema>`, com base SHA explicitada; Claude mantém suas branches `inochivtuber/<etapa>-<tema>` ou outra já acordada.
- Não editar, reescrever, excluir, dar force-push, rebase remoto ou integrar branches do outro agente.
- Antes de iniciar: ler este arquivo na branch canônica, consultar branches, PRs, histórico recente e dependências no Plano Mestre; verificar se a etapa já foi assumida ou implementada.
- Os PRs Codex existentes #7–#19 e #1 e os PRs inochivtuber existentes #2–#6 permanecem intactos; em particular, há cadeias de PRs dependentes. Não abrir trabalho duplicado sobre elas.
- Uma etapa possui um único responsável por implementação. Revisões independentes são permitidas sem alteração de código. Se houver conflito de escopo ou trabalho ainda não publicado, suspender a tarefa em disputa e comunicar o proprietário; não assumir que ausência no GitHub prova ausência de trabalho.
- Usar diretórios de piloto exclusivos, por exemplo `tools/p16/`, `tests/p16/`, `docs/p16/`, quando não conflitarem com a estrutura real. Definir caminhos exatos na reserva antes da edição.
- Arquivos compartilhados (manifestos, BASE.lock, dub.sdl, submódulos, workflows, ABI, runtime, formatos, documentação de estado global e instalador) só podem ser alterados por um responsável designado e em mudança separada, após acordo.
- Não introduzir dependências obrigatórias, trocar bibliotecas ou alterar contratos globais sem a decisão prevista no plano; os pilotos não aprovam automaticamente uma biblioteca para distribuição.
- Não mesclar PRs automaticamente. Entregar uma proposta isolada, com evidências, para revisão e autorização do proprietário. O Claude permanece responsável pela integração dos pilotos, salvo nova atribuição.

## 3. Registro e comunicação

Antes de editar código, atualizar este registro por mudança pequena e verificável (consultar a versão atual e evitar sobrescrita concorrente). Se houver alteração concorrente, reler e reconciliar; não forçar a escrita. Registrar a reserva antes do primeiro commit de implementação.

| Etapa | Agente | Estado | Branch de trabalho | SHA-base | Caminhos reservados | PR/evidência |
|---|---|---|---|---|---|---|
| P14 | Claude | Continuidade informada pelo proprietário | inochivtuber/p14-celular | A confirmar pelo Claude | Receptor e evidências P14 | A confirmar |
| P16 | Codex | Piloto pronto para revisão em 14/12/2026 | `codex/p16-sincronizacao-labial` | `33b1dff86969dde367d6c8a77c0d57258673a3b5` | `tools/p16/`, `tests/p16/`, `docs/p16/` | [PR #20](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/20), commit `b9288f73`. Linux: 40 clipes PT-BR sintéticos, 80 trilhas válidas, 5 testes aprovados. Pendem Windows e avaliação do AN07 com duas vozes reais e três avaliadores. Ciência do Claude sem confirmação registrada. |
| P17 | Codex | Piloto pronto para revisão em 14/12/2026 | `codex/p17-piloto-psd` | `33b1dff86969dde367d6c8a77c0d57258673a3b5` | `tools/p17/`, `tests/p17/`, `docs/p17/` | [PR #21](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/21), commit `1fce819f`. Linux: 24 leituras, inclusive GIMP 3, e três testes aprovados. ag-psd é candidato para camadas raster. Pendem avaliação com documentos reais, decisão sobre composição e integração. |
| P18 | Codex | Piloto pronto para revisão em 14/12/2026 | `codex/p18-exportacao-midia` | `33b1dff86969dde367d6c8a77c0d57258673a3b5` | `tools/p18/`, `tests/p18/`, `docs/p18/` | [PR #22](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/22), commit `7f523b3b`. Linux: 4 MP4 e 2 GIF, 4 testes aprovados, 6 hashes repetidos; build mínimo FFmpeg 7.1.5 LGPL 2.1+. Pendem Windows, projetos reais e revisão de distribuição na P20. |
| Q15 | Codex | Proposta pronta para revisão em 14/12/2026 | `codex/q15-politica-seguranca` | `dba60811cff224f8cc9ce367b1d9291bfa5f7640` | `SECURITY.md`, `docs/q15/` | [PR #23](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/23), commit `56892402`. Canal privado desativado segundo API. Pendem ativação, teste de ponta a ponta e publicação na branch padrão. |

Estados permitidos: reservada, em andamento, bloqueada, pronta para revisão, integrada, concluída segundo critérios do plano, liberada. Registrar data, decisões, arquivos, testes executados (Windows/Linux quando exigidos), resultados reais, limitações e próximo passo. Nenhum teste não executado pode ser marcado aprovado.

Ao entregar: fornecer resumo, commit, PR se aplicável, evidências, impactos, dependências, riscos e instruções de integração. Atualizar este arquivo sem alterar o percentual oficial; o responsável pela etapa valida seus critérios e o proprietário autoriza a integração. Se os dois agentes não tiverem acesso de escrita ao registro, o proprietário coordena as reservas e repassa o estado antes do início.

## 4. Prioridade e confirmação

1. Claude continua P14 e os trabalhos já em andamento; não precisa esperar pelos pilotos Codex.
2. Codex começa apenas P16 após conferir que não há trabalho concorrente e que as dependências necessárias estão satisfeitas.
3. P17, P18 e Q15 são reservas para trabalho posterior, não execução simultânea obrigatória.
4. O proprietário deve compartilhar este arquivo com o Claude e pedir que ele respeite as reservas; o documento não sincroniza sessões automaticamente.

**Referências:** Plano Mestre R3; `docs/plano/auditoria.json` e `docs/proximos-passos.md` consultados na revisão P14 `33b1dff86969dde367d6c8a77c0d57258673a3b5`; lista de branches e PRs abertos consultada em 14/12/2026. A branch de coordenação parte de `v0_8` exclusivamente para isolar este documento, não como base técnica recomendada para os pilotos.
