# Q13 — Estresse de 24 h (rascunho)

- Data: 21/12/2026. Branch `claude/project-thread-477o7t`. **A Q13 continua `pendente`** no plano
  (depende da J06 e da Q12, e da P20/G0). Pedida pelo dono em 21/12 (opção "2": Q17 e Q13); não
  está com o Codex.
- Critério: "24 h de estresse com logs, sem travamento/perda; memória, FPS e latência medidos".
- Ferramenta: `tools/q13_estresse.py` (vai no pacote como `estressar.py`, com `LEIA-ME.txt`);
  testes em `tests/foundation/test_q13_estresse.py`.

## Como funciona

Um único editor (o de automação, o mesmo da P19) fica aberto o tempo todo com o boneco mais
pesado (Midori; sem internet, o boneco de teste). São 24 blocos de 1 hora. Em cada bloco:

1. liga a saída Spout2 em 1280×720, como para o OBS;
2. mexe todos os parâmetros sem parar;
3. minimiza e restaura a janela no meio do bloco (o caso da P15);
4. salva o projeto num arquivo novo e lê o estado (nós, parâmetros, texturas);
5. fecha a saída Spout2 (o editor guarda o tempo de cada quadro até fechar; reabrir a cada hora
   evita que a própria medição cresça).

No fim, reabre o último arquivo salvo e compara com o original.

Fora do editor, a cada 5 s, só com o Windows (ctypes, sem instalar nada): memória privada e
working set, handles, objetos GDI e USER, CPU e se a janela está "Não está respondendo"
(`IsHungAppWindow`). Um receptor Spout2 mede os quadros que chegam. O PC não dorme
(`SetThreadExecutionState`). O resultado é gravado a cada minuto (parcial) e no fim.

## Critérios (provisórios até calibrar no PC do dono)

| Critério | Reprova se |
|---|---|
| Sem queda | código de saída ≠ 0, crash dump novo ou roteiro incompleto |
| Sem travamento | alguma amostra com a janela sem responder |
| Sem perda | algum salvamento falhar ou o reaberto ter outros nós, parâmetros ou texturas |
| Memória | memória privada crescer mais de 50 MB/h depois do aquecimento (meta M03) |
| Recursos do Windows | GDI ou USER ≥ 9000 (o limite é 10000), ou handles/GDI/USER crescendo > 500/h em 24 h |
| Desempenho | FPS do último bloco < 90% do primeiro |

Com menos de 23,5 h medidas, o geral é "inconclusiva", nunca "aprovada".

## Rodada curta (CI windows-2022, commit `5cb1fe4`, Mesa, Midori)

3 blocos de 2 min (0,1 h). Serve para conferir o caminho inteiro, não para aprovar.

| Medida | Valor |
|---|---|
| Queda | nenhuma (código 0, roteiro completo, sem dump) |
| Travamento | nenhuma das 191 amostras sem responder |
| Salvamentos | 3/3 (20 MB cada); reaberto igual: 126 nós, 35 parâmetros, 81 texturas |
| FPS por bloco (Mesa) | 12,4, 12,1 e 12,8 |
| Intervalo entre quadros p95 | 90–96 ms (Mesa por software) |
| Memória privada | 639 → 770 MB, pico 790 MB |
| Handles / GDI / USER (máximo) | 446 / 20 / 70 |
| Geral | inconclusiva (só 0,1 h), como esperado |

A memória subiu em degraus logo depois de cada salvamento (+87 MB no 1º, +35 MB no 2º, +4 MB no
3º) e ficou parada dentro de cada bloco. Parece cache do alocador que se acomoda, mas só as 24 h
dizem se é vazamento. O receptor Spout2 não gravou o relatório nessa rodada (o teste o fechava
antes do tempo dele); corrigido no commit `0e4a8da`, em que a rodada curta gravou o relatório do
receptor sem nenhum buraco acima de 100 ms (maior intervalo 39 ms).

## Falta (para a etapa real)

- Rodar as 24 h no PC do dono (pasta `InochiVTuber-q13-<commit>`) e calibrar os critérios.
- Rastreamento pela webcam durante as 24 h (hoje o boneco é mexido pelo próprio editor) e a
  latência ponta a ponta (a P19 mede em sessões de 10 min).
- Repetir com a versão instalada pela J06 em vez do editor de automação, quando o editor tiver o
  modo ao vivo de produção (I06).
