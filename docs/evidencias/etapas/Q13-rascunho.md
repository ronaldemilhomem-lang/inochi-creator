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

## Primeira rodada no notebook do dono (21/12) e registro de queda

- Pacote usado: o antigo (`5cb1fe4`), Midori, Intel UHD (Gen12), Windows 11 25H2.
- **O editor caiu aos 53 min** (0,878 h), antes do primeiro salvamento: código 0xC0000005, endereço
  0. O registro do Windows (evento 1000) diz só "módulo unknown, deslocamento 0": uma chamada por um
  ponteiro de função nulo, sem dizer quem chamou. Sem saída do editor e sem crash dump. Nada foi
  salvo nem perdido.
- Até a queda: sem travamento; handles 508–515, GDI 21–23, USER 25–27 parados. A memória privada
  sobe e desce ~200 MB (coletor de lixo do D) entre 1,10 e 1,39 GB; a inclinação deu 156 MB/h nos
  53 min e 97 MB/h nos últimos 33 min, o que é ruído em menos de 1 h.
- O que mudou por causa disso (commits `ac25f4a` a `7e07e5f`):
  - `tools/q13/ivt_falha.d`: na queda, o editor de automação grava `falha.txt` (endereço, linha,
    retornos da pilha como módulo+deslocamento) e `falha.dmp` (minidump sem a memória do processo);
    o `.pdb` vai no pacote e `estressar.py` põe o nome das funções; o evento 1000 entra no resultado.
    Conferido no CI com uma queda de propósito igual (ponteiro nulo): a primeira linha da pilha
    sai `creator.automacao.incAutomacaoPasso+0x3462`, ou seja, aponta a função que fez a chamada.
  - A medição do Spout2 guardava 4 números por quadro sem limite; agora usa séries de memória fixa
    (`tools/p15/ivt_serie.d`).
  - O crescimento de memória só reprova com 3 h ou mais de série.
- A Q11 conferiu todas as chamadas de OpenGL do editor e do SDK: nenhuma pode virar ponteiro nulo
  numa placa com OpenGL 3.3 (a do notebook dá 4.6). A causa da queda segue aberta até uma rodada
  nova com o pacote `7e07e5f` mostrar o `falha-q13.txt`.
- Rodada curta do pacote novo no CI (Mesa): inconclusiva como esperado (curta demais), sem queda,
  travamento ou perda; o receptor recebeu 40.495 quadros a 107 qps, maior intervalo 38 ms.
