# I06 — OBS e desempenho (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A I06 continua `pendente`** no plano
  (depende da I03, da I05, da P15, da P20 e do G0).
- Critério: Spout2 e captura no OBS, alfa, modo leve, latência e falhas isoladas.
- Base:
  - **P15**, aceita pelo dono. Spout2 em **modo CPU como padrão**, o OBS em "Premultiplied Alpha" e
    a espera pela GPU (`FlushWait`). A P15 também deixou estes achados:
    - o primeiro quadro depois de trocar o tamanho sai com lixo;
    - um nome repetido é aceito sem erro;
    - o laço do editor não para quando a janela está minimizada;
    - o editor engasga.
  - **I04 e I05:** rosto, corpo e mãos juntos levam 36 ms, mais que os 33 ms de um quadro.

## Lacunas (`docs/i06/lacunas.json`)

1. **Não há saída para o OBS no editor** (alta). O Spout2 só existe no modo de automação dos
   testes da P15.
2. **Rastreamento na linha da tela** (alta). `adaptor.poll()` roda dentro do laço de desenho,
   sem `try`. Uma exceção derruba o editor, e um rastreador lento atrasa a saída.
3. **Coletor de lixo sem medida** (alta). Ver "Engasgos" abaixo.
4. **Laço minimizado sem limite** (média).

## O que foi feito (`tools/i06_saida.py`)

**Saída Spout2**, com as regras que a P15 pediu:
- **Nome repetido:** recusa e sugere outro nome ("InochiVTuber 2"). Antes, o OBS ficava preso na
  saída antiga sem avisar.
- **Modo CPU** é o padrão. O log grava o modo que o SDK usou de fato e avisa quando difere do
  pedido (na P15 o SDK ficou em CPU mesmo com interop).
- **`FlushWait` ligado.**
- **O aviso do OBS** ("Premultiplied Alpha") aparece ao ligar.
- **Troca de tamanho com a saída ligada:** manda um quadro transparente, para, troca, volta e
  descarta o 1º quadro. Desligada, só troca.
- **Laço:** minimizado com a saída ligada, o laço vai no qps da saída; sem a saída, a 10 qps.

**Linhas e modo leve.** `simular_linhas` simula a câmera a 30 qps. Uma linha ocupada pula para
o quadro mais novo. Tempos da P12:

| Plano | Rosto | Corpo | Mãos | Linhas |
|---|---|---|---|---|
| Uma linha | 15 qps | 15 qps | 15 qps, 36 ms | 1 |
| Mãos em linha própria | 30 qps | 30 qps, 19 ms | 30 qps, 16 ms | 2 |
| Três linhas | 30 | 30 | 30 | 3 |
| **Modo leve** (corpo nos quadros pares, mãos nos ímpares) | **30 qps** | 15 qps | 15 qps, 24 ms | 1 |

- Com uma linha só, tudo cai para 15 qps, até o rosto.
- `escolher_plano` escolhe o primeiro plano que cabe nos núcleos livres:
  - 2 núcleos: as mãos ganham uma linha própria;
  - 1 núcleo: modo leve, que mantém o rosto a 30 qps;
  - sem as mãos: uma linha basta.
- Numa máquina lenta demais, mostra o aviso "desligue as mãos ou baixe para 24 qps".

**Falhas isoladas** (`Supervisor`). Cada rastreador tem uma linha própria. A saída só lê o último
valor e nunca espera. O teste usa linhas de verdade, por 1,6 s:
- o rosto segue "ok" o tempo todo;
- o corpo quebra 2 vezes, reinicia (0,1 s e depois 0,2 s) e volta;
- as mãos **travam para sempre**: em 0,5 s sem resposta, outra linha é aberta, e as mãos voltam;
- um rastreador que sempre quebra é **desligado com aviso** depois de 4 falhas em 1 min;
- **a saída nunca parou mais de 100 ms.** O teste rodou 8 vezes em paralelo e passou em todas.

## Engasgos do editor (achado 11 da P15)

**Os dados do dono.** O receptor guardou só os 50 primeiros buracos acima de 100 ms, até 28 min:
- 0,4 buraco por minuto antes dos 15 min;
- **3,4 por minuto depois** (13, 23 e 8 por janela de 5 min).

O desenho chegou a 320 ms. O padrão de piorar com o tempo combina com a **pausa do coletor de
lixo do D crescendo com o heap**.

**A medida** (`tools/i06/gc_pausa.d`, LDC 1.40, aqui com 4 núcleos). Mede uma coleta inteira, que
é o tamanho de uma pausa automática:

| Heap vivo | Com ponteiros (objetos ligados) | Sem ponteiros (números, vértices, pixels) |
|---|---|---|
| 32 MB | 7–9 ms | 0,3 ms |
| 128 MB | 34–36 ms | 0,1 ms |
| 384 MB | **106 ms** (o laço parou 244 ms) | 0,05 ms |

- Com a marcação em paralelo desligada, foram 10, 48 e 130 ms.
- A pausa cresce com o heap **que tem ponteiros**. Números sem ponteiros quase não custam.
- No notebook do dono (U300), com um heap de algumas centenas de MB, 100 a 430 ms é o esperado.

**Isso ainda é uma hipótese.** O editor nunca registrou as pausas do coletor. Propostas:
- gravar `GC.profileStats` e `GC.stats` no coletor da P19 e no log da live;
- guardar vértices e pixels fora do heap com ponteiros;
- alocar menos a cada quadro.

O passo do CI compila e roda a sonda no Linux, e confere que a pausa cresce com o heap de
ponteiros e que o heap sem ponteiros custa menos de 20% dela.

## Falta (para a etapa real)

- Em D, no editor:
  - a interface da saída, com a DLL opcional `ivt_spout.dll` da P15;
  - o `Supervisor` dos rastreadores, com uma linha para cada um;
  - o limite do laço;
  - o registro do coletor de lixo.
- Medir no notebook do dono, junto com a P19:
  - os planos com rosto, corpo e mãos de verdade;
  - as pausas do coletor numa live de 1 h.
- **P20:** o patch do `FlushWait` no SDK do Spout2.

Testes: `tests/foundation/test_i06_saida.py` (6). CI: os passos "I06 (rascunho)" na fundação; o
do coletor só roda no Linux.
