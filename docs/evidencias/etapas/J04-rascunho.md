# J04 — Compatibilidade e desempenho (rascunho)

- Data: 19/12/2026. Branch `claude/project-thread-477o7t`. **A J04 continua `pendente`** no plano
  (depende de D06, E06, F06, G06, H06, I06, J01–J03, da P20 e do G0).
- Critério: modelos antigos, render e benchmarks.
- Auditoria:
  - **C06 / E04:** o .inp padrão continua saindo para o que o Inochi2D comum representa. O resto
    sai com aviso e lista de perdas;
  - aceite: 10 poses e combinações extremas, com comparação geométrica.

## Lacunas (`docs/j04/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| **A exportação .inp termina só com "foi exportado".** Quando houver ossos, IK, vento e mola corrigida, o que o Inochi2D comum não tem sumiria calado | alta |
| **Não há bake de ossos.** A janela de exportação é a mesma para qualquer projeto | alta |

## O que foi feito (`tools/j04_compat.py`)

1. **Bake de verdade do plano da D06**, peça por peça:
   - parâmetro que gira o ancestral comum → rotação do nó (exata);
   - 1 parâmetro abaixo dele → ligação de deformação 1D Cubic;
   - 2 encadeados → grade 2D Linear 17x17;
   - IK e 3 ou mais encadeados → ficam no neutro, e a perda vai para a lista.

   O "runtime padrão" da conta usa a mesma interpolação do SDK (`h04_distorcao.interpolar`,
   conferida na H04) e soma as deformações como o SDK soma.
2. **Comparação contra o skinning exato da D06.** Entram:
   - 10 poses sorteadas;
   - cada parâmetro sozinho numa varredura fina (97 pontos, entre as chaves também);
   - os cantos: tudo no mínimo, tudo no máximo e alternado.
3. **Relatório da exportação legada.** Junta ossos (D06), ambiente da física (F03) e molas
   instáveis no modo compatível (F05). Cada item sai como exato, aproximado (com o erro medido) ou
   perda (com o motivo).
4. **Modelos antigos.** Aka e Midori (example-models fixado na A06) passam pelas ferramentas novas
   (abrir, H03, camadas da J03, H04), com o tempo de cada uma. Roda no job dos modelos reais.

## Achado: a ligação 1D Cubic erra mais do que a P06 mediu

A P06 mediu 0,18 px de pior caso para 1D Cubic com 17 chaves. A varredura fina mostra que isso só
vale **no meio da faixa**. O erro se concentra em dois lugares:

- **no 1º e no último trecho:** o SDK repete a chave da ponta no lugar da vizinha que falta, e a
  curva perde velocidade;
- **junto do neutro, quando a faixa é assimétrica:** é o caso do antebraço, que vai de 0 a 2 rad e
  fica parado do outro lado. A Cubic não faz quina e passa um pouco para o lado parado.

Antebraço da D06 (2 rad, peça de ~700 px), erro por valor do parâmetro com 17 chaves iguais:
- **0,013 px** no meio;
- **2,2 px** no trecho antes e depois do neutro;
- **2,2 px** no último trecho.

**Correção proposta (bake "ajustado"):**
- continuam 17 chaves;
- um trecho curtinho (1% da faixa) junto de cada ponta e dos dois lados do neutro, quando a faixa é
  assimétrica;
- os valores das chaves saem por mínimos quadrados contra a trajetória verdadeira, e não só pelas
  amostras;
- o neutro e os extremos continuam exatos;
- a grade 2D Linear continua uniforme: espaçamento desigual só tira chave do meio.

| Peça (D06) | Tipo | 17 chaves iguais | Ajustado | Teto P06 |
|---|---|---|---|---|
| tronco | só nó | 0 | 0 | 0,01 |
| cabeça | 1D | 0,397 | **0,177** | 0,18 |
| braço esquerdo | 1D (faixa 0..2 rad) | 2,668 | **1,338** | 0,18 |
| gola | 1D + IK (perda) | 1,418 | **0,688** | 0,18 |
| manga esquerda | 2D | 1,447 | 1,447 | 12 |
| mecha | 2D | 0,111 | 0,111 | 12 |
| braço direito | IK (perda) | 0 sem a IK; 411 com a IK | — | — |

Em px, no pior ponto de todas as poses conferidas, sem contar as perdas declaradas.

- O ajustado **reduz o erro pela metade** onde importa.
- O braço esquerdo e a gola ainda passam do teto da P06. Na lista eles saem como **aproximados,
  com o número**, e não calados.
- Fica para decidir quando a J04 começar de verdade: aceitar ~1 px no legado em membros de faixa
  assimétrica, ou mudar a faixa do parâmetro (deixar simétrica) na exportação.

## Lista da exportação legada (exemplo)

O exemplo inclui IK na mão direita, gravidade inclinada 10°, vento e uma mola dura (60 Hz, 20 px).

| Estado | Quantos | Exemplos |
|---|---|---|
| exato | 3 | tronco, franja |
| aproximado | 4 | cabeça (0,177 px), braço esquerdo (1,338 px), manga, mola dura sai com 47,4 Hz (F05) |
| perda | 3 | IK da mão direita (braço direito e gola), gravidade inclinada e vento |

## Conferência

- **Fundação** (passo "J04 (rascunho)"):
  - o bake ajustado nunca fica pior que o uniforme;
  - "só nó" erra menos de 0,01 px;
  - a grade 2D cabe no teto da P06;
  - toda perda declarada muda alguma coisa;
  - todo item não exato diz o quê;
  - o neutro e os extremos saem exatos.
- **Job dos modelos reais:** Aka e Midori sem erro na H03, com os tempos.

| | Aka (v0.7.1, 76 camadas) | Midori (v0.7.2, 81 camadas) |
|---|---|---|
| Abrir | 0,10 s | 0,16 s |
| H03 | 0,26 s, 0 erros | 0,55 s, 0 erros |
| Camadas da J03 | 44 s → **1,4 s** | 80 s → **1,4 s** |
| H04 | 12–16 s | 22–30 s |

A medida achou a lentidão da J03: o recorte do atlas testava a caixa inteira da parte a cada
triângulo. Agora testa só a caixa de cada triângulo (mesmo resultado, conferido contra a versão
sem numpy).

## O que falta (quando a J04 começar de verdade)

- **Render e benchmarks de verdade:** são a P19 no notebook do dono. Os tempos daqui são das
  ferramentas em Python, não do editor.
- Conferir o bake no SDK de verdade (Q01 tem o SDK fixado), além desta conta.
- Corpus antigo maior (modelos 0.7.x de usuários).
