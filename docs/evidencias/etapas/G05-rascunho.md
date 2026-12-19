# G05 — Áudio (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A G05 continua `pendente`** no plano
  (depende da G01, da P16 e da P20).
- Critério: forma de onda, seek e relógio mestre.
- Decisão da auditoria cumprida: AN06 (o áudio é o relógio mestre; ≤ 1 quadro a 60 qps em
  10 min; claquete). AN05 (formatos e bibliotecas) fica para o próximo incremento.

## Lacunas (`docs/g05/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| O editor inicia o SDL **sem áudio**: não há trilha de som, forma de onda, reprodução nem seek; a animação anda pelo relógio somado em `float` (P07) | alta |
| A exportação de vídeo usa `-an`: o vídeo sai **sem som** | alta |

## O que o rascunho define (`tools/g05_audio.py`)

- **Tempo exato:** o tique da P07 divide as 11 taxas de áudio comuns (8 a 192 kHz). Em todas as
  combinações de 11 FPS × 11 taxas, o quadro de 10 min cai na amostra exata.
- **Forma de onda:** pirâmide de mínimo/máximo (blocos de 256 amostras, depois ×4), com menos de
  1% da memória do áudio. Em 300 faixas sorteadas, o resultado é **igual** à conta direta. 20 s
  desenhados em 800 px leem pela quantidade de pixels, não pela duração. Com zoom além de uma
  amostra por pixel, nenhum pixel fica vazio.
- **Relógio mestre:** conta as amostras que o dispositivo consumiu e interpola entre os callbacks,
  sem nunca andar para trás. Simulação de 10 min, com o cristal do áudio 50 ppm fora do relógio
  do sistema, callbacks com até 2 ms de atraso e tela a 60 Hz com variação:

  | Relógio | Pior desvio do som real |
  |---|---|
  | Mestre (amostras do dispositivo) | **2,0 ms**, nunca para trás |
  | Somar o tempo de cada quadro da tela | **30 ms** (passa de 1 quadro, 16,7 ms) |

  Com blocos de 4096 amostras (85 ms), o mestre também fica dentro da tolerância.
- **Seek:** em tique, quadro ou amostra, vai para a amostra exata, inclusive em 29,97 FPS. A pausa
  segura a posição.
- **Exportação e claquete (aceite do AN06):** o quadro i leva as amostras
  [⌊i·sr/fps⌋, ⌊(i+1)·sr/fps⌋), sem buraco nem sobra; a soma bate com a duração. Bipe e clarão no
  começo e aos 10 min ficam a menos de 1 quadro, em todas as taxas, com 44,1 e 48 kHz.

## Conferência (CI: passo "G05 (rascunho)")

`python tools/g05_audio.py`. Testes: `tests/foundation/test_g05_audio.py` (6).

## Fica para depois

- **AN05:** compilar e comparar miniaudio e dr_libs (WAV/OGG/MP3/FLAC; tocar, decodificar e seek),
  com o FFmpeg externo para converter. É o próximo incremento desta etapa.
- Claquete medida num MP4 exportado de verdade (J01, com o FFmpeg da P18).
- Ligar no editor em D depois da P20.
