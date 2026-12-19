# F06 — Validar simulação (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A F06 continua `pendente`** no plano
  (depende da F05 e da P20).
- Critério: taxas de quadros variadas, pausas e casos extremos.

## O que foi validado (`tools/f06_validar.py`)

O laço do runtime estendido (`Runtime.quadro(dt, âncora)`) junta o relógio seguro da F01, o passo
fixo de 1/240 s da P09/F03 (âncora em linha reta dentro do quadro) e a mola corrigida com subpassos
da F05. Cenários, para o pêndulo e para a mola (predefinição "rabo de cavalo"):

| Cenário | Resultado |
|---|---|
| 15, 24, 30, 60, 144, 1000 FPS contra 240 FPS | desvio máximo 0,10° (pêndulo, 15 FPS); régua ≤ 1,5° |
| Quadros irregulares (±50% por quadro, 3 sementes) | terminam a menos de 0,5° do de 240 FPS |
| 5 FPS | não precisa bater, mas fica finito |
| Pausa de 100 quadros (dt = 0) no meio | nada anda, e o que vem depois é **idêntico** a não pausar |
| Janela minimizada (dt de 5 s) | no máximo 60 passos (0,25 s), com aviso |
| Relógio que volta (exportação de vídeo, achado da F01) / dt ou âncora não numéricos | nó parado, com aviso |
| 10 000 FPS por 1 s | 240 passos, nem um a mais |
| Âncora teletransporta 5000 px; pêndulo de 1 px e de 2000 px; mola dura (100 Hz) e mole (0,01 Hz, presa pela F05); gravidade 10× | finito e volta ao repouso em 60 s |
| Mesma entrada duas vezes | mesmos bits |

**Comparação com o modo compatível do SDK** (mola, desvio contra 240 FPS): 1,49° a 15 FPS,
0,89° a 24, 0,70° a 30, 0,30° a 60. No runtime estendido: 0,05°, 0,02°, 0,01° e 0,003°. É o motivo
de o vídeo exportado e a prévia ao vivo baterem no estendido. O conferidor reprova se o estendido
deixar de variar menos que o compatível.

## Conferência (CI: passo "F06 (rascunho)")

`python tools/f06_validar.py` (menos de 2 s). Testes: `tests/foundation/test_f06_validar.py` (7).

## Fica para depois

- Rodar os mesmos cenários no runtime em D quando ele existir (F é rascunho em Python até a P20).
- Mola com vento e a corrente XPBD (ficaram para o D na F03).
- Arquivo antigo: segue no modo compatível, só com os avisos da F01 e as sugestões da F05.
