# H04 — Detectar distorção (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A H04 continua `pendente`** no plano
  (depende da D06, da H03, da P20 e do G0).
- Critério: inversão de triângulos, alongamento e simetria.

## O que muda em relação à D03

A D03 mede a pose que a pessoa acabou de editar. A H04 varre o modelo inteiro do jeito que o SDK
0.8.7 anima: interpola cada ligação `deform` entre as chaves (Nearest, Linear e Cubic, iguais ao
`binding.d`; o Cubic é o Catmull-Rom do `inmath`) e **soma** as deformações de parâmetros
diferentes na mesma peça (`DeformationStack.push`). Assim aparecem os dois casos que hoje ninguém
vê: chaves boas que invertem **entre** elas, e parâmetros bons sozinhos que invertem **juntos**.

## Lacunas (`docs/h04/lacunas.json`)

1. **Cúbico sem medir** (alta): trocar a ligação para Cubic muda o caminho entre as chaves e o
   editor não confere nada.
2. **Soma e simetria sem medir** (média): o editor conhece os pares esquerda/direita (espelhar
   ligação), mas não confere se continuam simétricos depois de uma edição à mão, nem mede a soma
   de dois parâmetros na mesma peça.

## O detector (`tools/h04_distorcao.py`)

Varredura por peça: cada parâmetro sozinho nas chaves e em 8 pontos entre elas (grade, no 2D),
e cada par de parâmetros da mesma peça nos cantos (mínimo, padrão, máximo). Régua por triângulo da
P05, limites da D03:

| Código | Gravidade | O que é |
|---|---|---|
| D01 | erro (aviso se já está numa chave) | triângulo invertido, dobra de 2 px ou mais |
| D02 | aviso | alongamento σ1/σ2 acima de 4× |
| D03 | aviso | área encolhe ou cresce mais de 8× |
| D04 | aviso | escala do nó zera ou troca de sinal (a peça some ou espelha) |
| D05 | aviso | triângulo que afina até virar do avesso, dobra de menos de 2 px (piscar, fechar) |
| S01 | aviso | par esquerda/direita no mesmo parâmetro se mexe diferente (vértice que mais anda, espelhado, difere mais de 2 px e 20%) |

Cada problema diz se acontece **já nas chaves**, **só entre chaves** ou **só na soma**, os
triângulos e o valor do parâmetro no pior caso. Parâmetros de giro e olhar no eixo X (`*_x` do
catálogo da H01) ficam fora da simetria. Arquivo com erro de estrutura pede a H03 antes.

## Conferência

| Caso | Resultado |
|---|---|
| limpo | nada acusado |
| invertido_na_chave | D01: 2 triângulos invertidos (já nas chaves); pior em {'Dobra': 0.75}; D02: 4 triângulos esticados mais de 4× (já nas chaves); pior em {'Dobra': 0.625} |
| cubico_entre_chaves | D01: 2 triângulos invertidos (só entre chaves); pior em {'Curva': 0.35}; D02: 4 triângulos esticados mais de 4× (já nas chaves); pior em {'Curva': 0.225}; D03: 2 área muda mais de 8× (já nas chaves); pior em {'Curva': 0.3} |
| soma_inverte | D01: 2 triângulos invertidos (só na soma de parâmetros); pior em {'A': 1.0, 'B': 1.0}; D02: 4 triângulos esticados mais de 4× (já nas chaves); pior em {'A': 1} |
| esticado | D02: 8 triângulos esticados mais de 4× (já nas chaves); pior em {'Estica': 0.875} |
| encolhe | D03: 8 área muda mais de 8× (já nas chaves); pior em {'Encolhe': 1} |
| escala_zera | D04: escala x chega a -0.125 com Some = 0.75: a peça inteira espelha |
| assimetrico | S01: Piscar = 1: esquerda anda (0.0, 2.0) px e direita (0.0, 6.0) px; espelhado difere 4.0 px |
| simetrico | nada acusado |

Também conferido: Linear e Nearest batem com a conta à mão e o Cubic passa pelas chaves; o modelo
do caso cúbico em Linear não inverte; os modelos da Q01 (sem deformação) não acusam nada.

## Modelos reais (21/12/2026)

Na Aka e na Midori, a H04 acusava 17 e 22 peças com triângulos invertidos, todas "já nas chaves".
Os dois modelos oficiais desenham normal. Medida a espessura de cada dobra (altura do triângulo
virado):

- **Peça afinando até virar linha** (olho branco e pálpebra ao piscar, mecha de cabelo na ponta):
  dobras de 0,3 a 1,8 px. Não se vê nada. Viraram **D05** (aviso).
- **Dobra de verdade, posta pelo artista na chave** (braço ao mexer, até 120 px na Midori; cabelo
  e fita na física; boca no formato): o artista vê isso ao editar a chave. Costuma ser de propósito
  (o antebraço passa por cima). Ficou **D01 aviso**, com "já aparece numa chave: confira se é de
  propósito".
- **Erro** fica para a dobra que **só aparece entre chaves ou na soma de parâmetros**, que ninguém
  viu ao editar. Na Aka sobram 4: uma mecha da franja com a cabeça virada e a física no canto, o
  braço direito com a manga, e duas mechas de trás entre chaves da física. A Midori fica sem erro.

O caso sintético do cúbico usa agora uma peça 10× maior: no quadrado de 20 px, a passada do cúbico
dá uma dobra de menos de 2 px e seria D05. Novo caso conferido: piscar que fecha a peça dá só D05.

Tempo (container, Python puro), antes → depois:

| | Aka | Midori |
|---|---|---|
| H04 (modelo inteiro) | 10,5 s → 6,0 s | 22,7 s → 11,4 s |
| Assistente H06 | 121 s → 50 s | 74 s → 41 s |

O tempo ia em copiar o modelo inteiro a cada passo da busca da H05 e em medir de novo o nó inteiro.
Agora a busca copia só o caminho até as duas ligações e mede só as poses que usam esses parâmetros
(o resto do nó já foi conferido limpo). A forma de repouso de cada triângulo é calculada uma vez por
peça. As contagens da H04 e o estado final do assistente não mudaram.

## Falta (para a etapa real)

- Ligar ao editor: medir ao trocar o modo e ao soltar uma chave; painel "Distorções" com clique
  que leva ao parâmetro e ao valor.
- Calibrar os limites ({m.ESTICADO:g}× e {m.AREA:g}×) com as peças reais da P05/P17.
- Combinações de três ou mais parâmetros (hoje só pares) e deformação de MeshGroup sobre filhos.

Testes: `tests/foundation/test_h04_distorcao.py` (7). CI: passo "H04 (rascunho)" na fundação.
