# G01 — Linha do tempo (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A G01 continua `pendente`** no plano
  (depende da B04, da P07 e da P20).
- Critério: trilhas, zoom, marcadores e navegação.
- Base: a decisão da P07 (estender o painel original com o modelo do protótipo
  `tools/p07/ivt_sequenciador.d`; tempo em tiques de 1/705.600.000 s; FPS como razão). Seleção,
  caixa, mover com colisão e desenho só do visível já foram provados na P07 e não se repetem aqui.

## O que falta no editor hoje (`docs/g01/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| Só se navega clicando; sem chave/marcador anterior e próximo, início/fim, ±10, "ir para", nem timecode | alta |
| Sem marcadores; a faixa de repetição do SDK (`leadIn`/`leadOut`) existe, mas o editor nunca deixa editar | alta |
| Trilhas soltas: sem agrupar X/Y, recolher, ocultar, travar nem solo | média |
| Zoom e rolagem multiplicados pelo tempo do quadro (achado da P07); sem enquadrar nem seguir o cursor | média |

## O que o rascunho define (`tools/g01_linha_tempo.py`)

- **Tempo:** as 11 taxas (12 a 120, com 23,976, 29,97 e 59,94) dividem o tique. Timecode SMPTE
  com drop-frame em 29,97 e 59,94 (`00:01:00;02` é o quadro 1800; 10 minutos são 17.982
  quadros). "Ir para" aceita `90`, `q90`, `1,5s` e timecode; timecode impossível dá erro claro.
- **Trilhas:** agrupadas por parâmetro (X e Y juntos), grupo recolhível, oculta (some da tela mas
  toca), travada (recusa edição), solo (só as em solo tocam). Só as linhas visíveis são
  devolvidas: com 4.000 trilhas, só as ~28 da tela.
- **Zoom:** ×1,25 por entalhe, ancorado no cursor, igual a qualquer FPS; de 64 px por quadro até a
  animação inteira em ¼ da largura; grade sempre com ≥ 8 px entre linhas; enquadrar tudo (F, o
  mesmo da B02) e a seleção (Shift+F); seguir o cursor por página na reprodução.
- **Marcadores:** nome e cor, presos ao quadro, ordenados, ida e volta pelo JSON. Faixa de repetição
  (I/O) que vai para `leadIn`/`leadOut`. O player do SDK só entende `leadOut` até o penúltimo
  quadro; fora disso, e para marcadores com nome, `plano_original` declara a perda.
- **Navegação e atalhos (só com a linha do tempo em foco):** Shift+Setas ±10, Home/End,
  Ctrl+Setas chave, Alt+Setas marcador, M/Shift+M marcar, I/O faixa, Ctrl+G ir para, Ctrl+=/−
  zoom. Setas, Espaço, K e F são os globais da B02, com o mesmo sentido. O conferidor reprova se
  algum atalho novo brigar com a B02. Chave de trilha oculta não conta na navegação.

## Conferência (CI: passo "G01 (rascunho)")

`python tools/g01_linha_tempo.py`. Testes: `tests/foundation/test_g01_linha_tempo.py` (8).

## Fica para depois

- Desfazer de cada edição (B05) e copiar/colar de chaves: G02.
- Onde gravar os marcadores no projeto (extensão do `.inx`): junto com o formato da D04/J.
- Ligar no painel em D (substituir `incTimelineLane`), depois da P20.
