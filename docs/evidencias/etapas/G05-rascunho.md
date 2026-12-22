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

- ~~AN05~~: feito no incremento 2 (abaixo).
- Claquete medida num MP4 exportado de verdade (J01, com o FFmpeg da P18).
- Ligar no editor em D depois da P20.

## Incremento 2 — AN05: miniaudio × dr_libs (20/12/2026)

`tools/g05_an05.py` + `tools/g05/an05.c`. O mesmo programa C é compilado com cada biblioteca, em
versões fixadas por commit e SHA-256:

- miniaudio 0.11.26;
- dr_wav, dr_flac e dr_mp3 (dr_libs `dfbebc3`, versões ainda sem lançamento) com stb_vorbis para
  OGG.

As duas são domínio público ou MIT-0, sem exigência de aviso.

Um sinal de 20 s (senos e 3 cliques em quadros exatos) vira WAV 16 e 24 bits, FLAC, MP3 192k e
OGG q5 pelo FFmpeg. Resultado guardado em `docs/g05/an05.json`; o CI mede de novo em Linux e
Windows.

| | miniaudio | dr_libs + stb_vorbis |
|---|---|---|
| WAV 16/24 e FLAC | iguais ao original, bit a bit | iguais ao original, bit a bit |
| MP3 e OGG | mesmo tamanho e mesmo atraso que o FFmpeg (gapless certo); SNR 30 e 39 dB | idem |
| Busca (22 posições por formato) | 22/22 exatas em todos | 22/22 exatas em todos |
| Cancelar no meio | para em até 1 bloco (4096 quadros) | idem |
| Arquivo estragado (cortado, lixo, vazio, texto, inexistente) | erro ou leitura parcial, nunca caiu | idem |
| Converter 44,1 → 48 kHz | sim: 960.000 quadros exatos, atraso 1 quadro, SNR 32 dB | não tem |
| Tocar | sim; no dispositivo nulo do CI entregou as mesmas amostras da leitura | não toca (teria de ser o SDL) |
| Velocidade (decodificar 1 min) | 10 ms WAV, 34 ms FLAC, 51 ms MP3, 58 ms OGG | igual |
| Programa de teste (Linux / Windows) | 648 / 582 KiB | 258 / 243 KiB |

No Windows (MinGW, FFmpeg 9.1 do choco só para codificar) deu tudo igual; a decodificação levou
~1,5× o tempo do Linux. A decodificação é a mesma porque a miniaudio traz o código das dr_libs dentro dela.

### O que isso decide

**Proposta para a P20/G0: miniaudio.** Ela cumpre sozinha todo o aceite do AN05: abrir os
4 formatos offline, buscar, cancelar, converter para o PCM interno de 48 kHz e tocar. A
diferença de tamanho é ~390 KiB. Com as dr_libs, faltaria a conversão de taxa e a saída de som,
que teriam de vir do SDL (`SDL_AudioStream`), e mais código nosso para ligar as partes.

A conversão da miniaudio é a linear padrão (32 dB). Basta para ouvir e para o relógio. Na
exportação, o áudio vai pelo FFmpeg (J01), que converte com qualidade.

### Regras para o editor (achados)

- **WAV cortado passa calado nas duas bibliotecas.** As duas limitam o tamanho declarado ao tamanho
  do arquivo e leem só o que tem, com sucesso. O editor tem de comparar o tamanho do bloco `data`
  com o arquivo e avisar. No MP3 e no FLAC cortados, as duas leem menos que o declarado, e o editor
  percebe.
- O relógio do dispositivo nulo do CI desviou até 30 ms. Isso é do dispositivo falso, não da
  biblioteca. O relógio mestre da G05 conta as amostras entregues; no PC real fica para a G05 no
  editor.
- Tamanho do arquivo na miniaudio: no MP3, pedir o tamanho decodifica o arquivo todo (o manual
  avisa), então isso não pode rodar na thread da interface. O manual diz que no OGG o tamanho
  sempre volta 0; na 0.11.26 voltou certo (960.000), mas o editor deve aceitar 0 e descobrir o
  tamanho ao decodificar.

Testes: `tests/foundation/test_g05_an05.py` (6). CI: passo "G05 inc. 2" na fundação, com o
resultado guardado e a medição de novo em Linux e Windows.
