# F03 — Vento e gravidade (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A F03 continua `pendente`** no plano
  (depende da F02 e da P20).
- Critério: vento e gravidade no editor, no runtime próprio e no vídeo, com as limitações do
  arquivo do Inochi2D comum (INP) explícitas.

## Já decidido na P09 (item 6)

No passo fixo do runtime estendido, a gravidade vira um vetor e o vento, uma aceleração dentro da
conta do nó. A corrente XPBD já tinha isso testado no protótipo da P09.

## O que o rascunho faz (`tools/f03_vento.py`)

- **Referência em Python** do pêndulo do Inochi2D com aceleração vetorial: mesma equação, mesmo
  amortecimento, passo fixo de 1/240 s, âncora em reta dentro do quadro e saída avançada até o
  fim do quadro (o modelo de tempo da P09).
- **Gravidade:** intensidade (escala da do boneco) e direção (0° = para baixo).
- **Vento:** aceleração constante em x e y, mais uma **rajada** feita de três senos com fases
  tiradas de uma semente. A rajada depende só do tempo, então o vídeo exportado e o ao vivo veem
  o mesmo vento, em qualquer FPS.
- **Arquivo do Inochi2D comum:** a intensidade da gravidade sai exata. A direção diferente de
  "para baixo" e o vento não existem lá e saem como **perda declarada**, nunca escondida.

## Conferido

- **Sem vento e com a gravidade para baixo, a conta é a do Inochi2D:** contra a réplica bit a bit
  da P09 em passo fixo, com a âncora balançando e o FPS mudando entre 30, 45, 60 e 144, a maior
  diferença foi 0,00001° (`docs/f03/referencia_fixo.json`).
- Gravidade inclinada a 30° e 25°, e vento lateral de 0,2 e 0,3 g: o pêndulo assenta no ângulo da
  conta (até 0,05°).
- Gravidade 4 vezes mais fraca: o balanço fica 2 vezes mais lento, como num pêndulo de verdade.
- Rajada: 30, 60, 120 e 144 FPS dão o mesmo movimento nos mesmos instantes (até 0,05°).
- As 6 predefinições de pêndulo da F02, com vento de 0,2 g e rajada de 0,5 g, não divergem e
  ficam abaixo de 90°.

## Falta para fechar a F03 (depois da P20)

- A mesma conta em D no runtime estendido, também na mola (as 3 predefinições de mola).
- Controles de vento e gravidade no editor, com prévia ao vivo.
- O vídeo com o mesmo relógio (e o achado da F01, do relógio voltando, corrigido antes).

## Verificação

- `python tools/f03_vento.py` (passo no CI da fundação) e `tests/foundation/test_f03_vento.py`
  (8 testes).
