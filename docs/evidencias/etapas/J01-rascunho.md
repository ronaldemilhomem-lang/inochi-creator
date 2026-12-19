# J01 — Exportar MP4 (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A J01 continua `pendente`** no plano
  (depende da G05, da F06, da P18, da P20 e do G0).
- Critério: MP4 offline, fila, duração, qps, resolução, áudio e codec aprovado, sem limite
  arbitrário.
- Decisões que esta etapa segue:
  - **E02 e P20:** FFmpeg 7.1.5 no perfil LGPL do piloto da P18, aprovado pelo dono em 16/12. O
    vídeo sai em `mpeg4` e o áudio em `aac`. **H.264 fica para depois da E02.**
  - **E03:** 4K, 24/30/60 qps, nenhum limite de 10 min; estimar disco, memória e tempo; fila e
    cancelamento; falta de espaço recuperável.
  - **AN06 e G05:** o áudio é o relógio mestre. A claquete tem de ficar a menos de 1 quadro a
    60 qps, aos 10 min.
  - **P18 (parte do Claude):** o destino só é trocado no fim, quando os quadros batem.

## Lacunas (`docs/j01/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| O MP4 sai **mudo** (`-an` fixo) | alta |
| Usa **qualquer FFmpeg do PATH**, com qualquer codec (até H.264/GPL) e opções livres | alta |
| **Sem fila nem estimativa de disco.** Escreve direto no destino, e um disco cheio estraga o arquivo anterior | alta |
| O qps é **inteiro**: não dá para pedir 29,97 | média |
| Com **tamanho ímpar**, o botão de exportar desliga sem dizer por quê | baixa |

## O que foi feito (`tools/j01_mp4.py`)

- **`validar`:**
  - qps como fração: 24, 25, 29,97 (30000/1001), 30, 50 e 60;
  - tamanho de 16 a 8192 px por lado. Um tamanho ímpar sobe para o par seguinte, com aviso;
  - **nenhum limite de duração**: 3 h em 4K a 60 qps é aceito, e só a estimativa cresce;
  - H.264 é recusado com o motivo (E02).
- **`estimar`:**
  - **disco**, de forma conservadora: 0,35 bit por pixel por quadro. Os vídeos de teste ficaram
    entre 0,02 e 0,05;
  - **memória constante**: um quadro no programa e outro no cano, qualquer que seja a duração;
  - **tempo**.
- **Espaço antes de começar:** exige 1,5 vez a estimativa mais 200 MB livres. Se faltar, diz
  quantos MB faltam e onde.
- **Áudio pelo relógio mestre:** o WAV tem exatamente as amostras do último quadro (G05), sem
  buraco nem sobra, com 44,1 e 48 kHz e todos os qps.
- **`exportar`:**
  - o FFmpeg aprovado recebe os quadros por um cano;
  - o progresso é contado a cada 30 quadros;
  - cancelar funciona como na P18;
  - o arquivo é gravado num temporário na mesma pasta, e o destino só é trocado se o FFmpeg gravou
    todos os quadros.
- **`Fila`:**
  - uma exportação de cada vez, numa linha própria;
  - estados: esperando, exportando, pronto, cancelado, sem_espaco e falhou;
  - cancelar ou falhar não para as próximas.

## Conferência

**Sem FFmpeg** (passo "J01 (rascunho) - regras" na fundação):
- validação, recusas com motivo e estimativas;
- fatias de áudio de 10 min em 6 qps × 2 taxas;
- fila com um exportador falso. Os 5 pedidos terminam como pronto, cancelado, falhou, sem_espaco
  e pronto.

**Com o FFmpeg de verdade** (passo "J01 (rascunho) - MP4 com o FFmpeg LGPL" no job da P18). O job
usa o FFmpeg 7.1.5 LGPL compilado do piloto, no Linux e no Windows. O teste exporta e confere com o
`ffprobe` o tamanho, o codec, o qps, os quadros, a duração e o áudio:

| Caso | Resultado aqui (FFmpeg 6.1 do sistema, para desenvolver) |
|---|---|
| 24, 29,97 e 60 qps, 640×360, 3 s | qps exato (`30000/1001`), quadros e duração exatos, aac 48 kHz |
| 641×361 | sai 642×362, com aviso |
| Sem áudio | sai sem faixa de áudio |
| 4K (3840×2160), 1 s | 30 quadros em 0,8 s |
| Fila | pronto, **cancelado no meio**, **FFmpeg parou no meio** (simulado com `-fs`, como um disco cheio) e pronto. O arquivo antigo dos dois que não terminaram ficou **igual**, e não sobrou temporário |
| **10 min a 60 qps** (36.000 quadros, 160×96) | 9,8 s; a memória do programa **não cresceu**; o FFmpeg ficou em ~60 MB |
| **Claquete** (bipe e clarão em 1 s e aos 599 s) | diferença de **0,04 ms** nas duas marcas (a tolerância é 16,7 ms) |

- A claquete é lida por um **leitor de referência** (o FFmpeg completo do Ubuntu, só para ler),
  porque o perfil LGPL não tem decodificador de PCM. Por isso ela só roda no Linux do CI.
- No Windows rodam todos os outros casos.

## Falta (para a etapa real)

- Em D, no editor:
  - a janela de exportação com a fila e a estimativa;
  - o qps como fração;
  - o áudio da G05;
  - a DLL do FFmpeg aprovado no lugar do PATH.
- **AN05 (G05):** ler MP3, OGG e FLAC para a trilha. Hoje só entra WAV.
- **4K longo** no notebook do dono, junto com a Q12. Aqui só foi testado 1 s.
- **Disco cheio de verdade**, que no teste foi simulado com `-fs`. O caminho do erro "No space left
  on device" vira `sem_espaco`, mas não foi provocado.
- **J02 (GIF)** usa a mesma fila.

Testes: `tests/foundation/test_j01_mp4.py` (6; o de exportação real só roda onde há FFmpeg).
