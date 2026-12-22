# C05 — densidade adaptativa (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A C05 continua `pendente`** no plano
  (depende da C04 e da P20). Rascunho: a regra de densidade, o limite de vértices e as lacunas.
- Critério: detalhe nos olhos, na boca e nas bordas; limites de vértices.

## Lacunas (`docs/c05/densidade.json`, conferidas no CI)

| Lacuna | Prioridade |
|---|---|
| Índice de vértice de 16 bits (`ushort`, também no formato do Inochi2D): passando de 65.535 vértices o contador volta a zero sem aviso e a malha sai corrompida | alta |
| O export procura cada triângulo em todos os já achados: o tempo cresce com o quadrado (leitura do código), malha densa trava ao aplicar | média |
| A densidade é uma só para a peça inteira | média |
| O controle de amostragem vai de 1 a 200 px sem estimar quantos vértices saem | baixa |

## Regra (rascunho, `tools/c05_densidade.py`, valores em `regras` no JSON)

- **Detalhe da imagem**: diferença de brilho entre vizinhos dentro da peça, espalhada numa caixa.
  Onde há traço (íris, dentes, contorno do olho), o espaçamento cai de 32 px até 8 px.
- **Nome da peça**: olho, boca, íris, cílio, sobrancelha, lábio, dente, língua (pt, en e japonês
  romanizado) multiplicam o espaçamento por 0,6.
- **Borda**: nenhum ponto interno a menos de metade do espaçamento local da borda; o contorno da
  C03/C04 já tem pontos lá, e ponto colado nela gera triângulo fino.
- **Limite**: 2.000 vértices por peça por padrão (o check recusa acima de 65.535). Se passar, o campo
  inteiro afrouxa e a amostragem é refeita; nenhuma região é cortada sozinha.
- Amostragem determinística (sem sorteio): mesma imagem, mesmos pontos.

Exemplo de teste (disco de 120 px, com um quadrado de traço de 30 px, 1/12 da peça):

| Caso | Pontos internos |
|---|---|
| disco liso | 8 |
| disco com traço, peça "Cabelo" | 43 (16 dentro do traço) |
| disco com traço, peça "Olho esquerdo" | 89 (23 dentro do traço) |
| disco com traço, limite 15 | 11, campo afrouxado 1,73×, o traço continua com pontos |

Testes: `tests/foundation/test_c05_densidade.py` (8 casos, menos de 1 s).

## Proposta (depois da P20)

1. Os pontos internos do gerador CDT (C04) vêm deste campo em vez da grade fixa; o contorno é
   dividido com o espaçamento local da borda.
2. Comparar fixo × adaptativo nas 157 texturas reais da P04 com a mesma régua (ângulo mínimo,
   aresta máxima, sobra, vértices) e calibrar os números de `regras`.
3. Estimativa de vértices ao lado do controle e aviso ao chegar no limite.
