# Q09 — Concorrência (rascunho)

- Data: 22/12/2026. Branch `claude/project-thread-477o7t`. **A Q09 continua `pendente`** no plano
  (depende da Q03, em andamento, e da P20/G0). Pedida pelo dono em 21/12 ("Próxima"); não está com
  o Codex.
- Critério: "Workers, cancelamento, filas, corridas e encerramento".
- Ferramenta: `tools/q09_concorrencia.py` (testes em `tests/foundation/test_q09_concorrencia.py`),
  passo na fundação (Linux e Windows).

## O editor de hoje

Não tem linhas: as tarefas em segundo plano são fibras no laço principal
(`source/creator/core/tasks.d`). Lacunas em `docs/q09/lacunas.json`:

- **uma exceção dentro de uma tarefa derruba o editor** (alta): o `call()` da fibra joga a
  exceção no laço principal;
- não há como cancelar uma tarefa nem limpar a fila ao trocar de projeto (média);
- o Rebleed relia o projeto ativo a cada passo (baixa; **corrigido em 22/12/2026**);
- a fila de tarefas é compartilhada sem trava; vira problema quando o rastreamento e a exportação
  tiverem linhas próprias (média).

## Os contratos com linhas (rascunhos I01, I06 e J01)

O teste roda com linhas de verdade, troca de linha a cada microssegundo
(`sys.setswitchinterval`) e sementes fixas.

| Contrato | O que é martelado | Antes | Depois da correção |
|---|---|---|---|
| Gerente de provedores (I01) | trocar de app 200 vezes enquanto a saída lê sem parar | **~1 milhão de leituras de app já desligado por rodada**, e a lista de eventos crescia sem limite (1 milhão de linhas) | 0 leituras de app desligado; eventos limitados a 200 |
| Fila de exportação (J01) | 2 produtores, cancelamentos ao acaso, fechar no meio | fechar() deixava os pedidos em "esperando" para sempre (47 em 12 rodadas) e não parava o que exportava | fechar cancela o que espera e o que exporta e só volta com a linha encerrada (≤ 2 ms) |
| Supervisor do rastreamento (I06) | um rastreador que falha sempre, um que trava uma vez, leitura a 240 Hz | parar() não esperava as linhas nem dizia qual ficou presa | parar() espera e aponta a linha presa no rastreador; as outras terminam |

Rodada no CI (fundação, Linux e Windows, commit `c74af32`): 192 pedidos na fila, 6 fechadas no
meio, ~645 mil quadros do Gerente, nenhum erro.

## Falta (para a etapa real)

- Repetir no código D quando o rastreamento (I06) e a exportação (J01) entrarem no editor, com
  ThreadSanitizer no Linux (a Q08 já tem os sanitizers).
- Corrigir as tarefas do editor (exceção isolada, cancelar por projeto).
