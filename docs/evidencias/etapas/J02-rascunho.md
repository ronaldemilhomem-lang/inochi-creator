# J02 — Exportar GIF (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A J02 continua `pendente`** no plano
  (depende da J01, da P20 e do G0).
- Critério: paleta, repetição, transparência e limites.
- Base:
  - a fila e a troca segura do destino vêm da J01;
  - o FFmpeg 7.1.5 LGPL aprovado na P20 tem `palettegen`, `paletteuse` e o encoder e o muxer `gif`.

## Lacunas (`docs/j02/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| O GIF **não tem paleta nem transparência**. O editor pede `yuva420p`, o encoder gif não aceita, e o FFmpeg cai sozinho no `bgr8`: 256 cores fixas, e o fundo transparente vira preto. Conferido com o FFmpeg | alta |
| **Não dá para escolher quantas vezes o GIF toca.** "Loops" só repete a animação dentro do arquivo | média |
| **Aceita até 240 qps.** Acima de 50, o navegador toca mais devagar | média |

## O que foi feito (`tools/j02_gif.py`)

- **Paleta da animação inteira, em duas passadas.**
  - 1ª passada: `palettegen` com `stats_mode=full` e uma cor reservada para o transparente.
  - 2ª passada: `paletteuse` com `alpha_threshold`.
  - A memória não cresce, porque o editor desenha os quadros de novo (a F06 garante que saem
    iguais).
- **Repetição:** sempre (0), N vezes ou uma vez só (-1, sem o bloco NETSCAPE2.0). Depois de
  exportar, o programa **lê o arquivo** para conferir.
- **Transparência:** o GIF só tem pixel opaco ou transparente.
  - Um pixel com alfa abaixo do limiar (128) some.
  - Acima do limiar, a cor é **misturada com uma cor de fundo escolhida** (`fosco`) e fica opaca.
    Sem isso, a borda macia do cabelo vira uma franja da cor que estava por trás no desenho.
- **Atrasos:** o GIF conta o tempo em centésimos. O quadro i termina em round(100·(i+1)/qps) cs, sem
  erro acumulado: a 30 qps fica 3, 3, 4…, somando a duração exata.
- **Limites:**
  - acima de 50 qps, o pedido desce para 50, com aviso e menos quadros (o navegador trata menos
    de 2 cs como 10 cs);
  - lado de até 4096 px;
  - aviso quando a estimativa passa de 25 MB, sugerindo MP4.
- **Fila e cancelamento** iguais aos da J01. A fila da J01 passou a aceitar uma função própria de
  conferir o espaço.

## Conferência

**Sem FFmpeg** (passo "J02 (rascunho) - regras" na fundação):
- validação e recusas;
- atrasos em 24, 29,97, 30, 50 e 15 qps (soma exata, nenhum abaixo de 2 cs);
- a conta do fosco.

**Com o FFmpeg de verdade** (passo no job da P18, FFmpeg 7.1.5 LGPL, Linux e Windows). A cena de
teste tem fundo transparente e um disco de borda macia que anda. Ele é **azul na 1ª metade e
vermelho na 2ª**. Números daqui, com o FFmpeg 6.1 do sistema:

| Jeito de exportar | Erro médio de cor (0–255) | Pixels com a transparência errada |
|---|---|---|
| **J02** (paleta da animação inteira) | **0,33** (2ª metade: 0,34) | **0** |
| Piloto da P18 (paleta só do 1º quadro) | 57,8 (**2ª metade: 115**, o vermelho sai errado) | 0 |
| Editor atual (`bgr8`, sem paleta) | 24,8 | **363.104** (o fundo transparente virou opaco) |

- **Achado: o FFmpeg do perfil aprovado grava GIF, mas não consegue lê-lo.** O perfil não tem o
  parser `gif`, e o decodificador recusa os pacotes ("Invalid data found when processing input").
  - Para gravar, não faz falta.
  - Faz falta para conferir a saída e para **importar GIF** como referência.
  - Proposta para a P20: acrescentar `--enable-parser=gif` ao perfil. É LGPL, como o resto.
  - Até lá, a qualidade é lida no Linux do CI pelo FFmpeg do Ubuntu, usado só para ler (como a
    claquete da J01). No Windows rodam os outros casos, e o GIF é lido pelo leitor de blocos em
    Python (`ler_gif`).
- **Repetição:** "uma vez só" não grava o bloco; "3" grava 3.
- **Qps:** 29,97 e 30 somam 200 cs em 2 s (a 29,97, o esperado é 200,2). 60 qps virou 50, e o
  menor atraso ficou em 2 cs. Os atrasos do arquivo são **iguais** aos calculados.
- **Fila:** o GIF cancelado no meio deixou o arquivo antigo igual, e o próximo saiu.

## Falta (para a etapa real)

- Em D, no editor:
  - escolher repetição, cor de fundo e limiar na janela de exportação;
  - o fosco no shader da saída, que hoje é feito em Python.
- A segunda passada dobra o tempo de desenho. No notebook do dono, medir junto com a Q12.
- Uma paleta por quadro (`stats_mode=single`, `new=1`) foi deixada de fora. Fica para quando
  aparecer uma animação em que a paleta única não basta.

Testes: `tests/foundation/test_j02_gif.py` (5; o de exportação real só roda onde há FFmpeg).
