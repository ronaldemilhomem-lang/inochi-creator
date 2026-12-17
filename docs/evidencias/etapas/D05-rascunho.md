# D05 — FK/IK (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A D05 continua `pendente`** no plano
  (depende da D04 e da P20). Rascunho: o que a P06 deixou em aberto (IK de cadeia **com
  limites**), medido nos mesmos esqueletos e trajetórias da P06.
- Critério: limites, alvo inalcançável e solução estável. R11: limites por articulação e pose
  neutra editáveis; entradas extremas e alvos inalcançáveis respeitam as restrições.

## Já decidido na P06 (não muda)

Dois ossos analítico para membros de 2 ossos. FABRIK sem limites para cadeias longas. Limites
sobre o desvio da pose neutra.

## O que foi medido (`tools/d05_ik.py`, resultado em `docs/d05/medicao.json`)

Candidatos para cadeia com limites, todos partindo da pose anterior, 50 iterações:
- `ccd`: o ponto de partida da P06;
- `dls`: mínimos quadrados amortecidos com o passo preso aos limites;
- `ccd+partidas`: se o CCD não chega a 1 px de um alvo alcançável, tenta mais duas partidas e
  fica com o melhor; em empate, com o mais perto da pose anterior;
- `politica`: `ccd+partidas` com teto de 20° de giro por quadro.

| | braço de 3 (cotovelo 0–150°, punho ±40°) | cauda de 6 (±35°) |
|---|---|---|
| Alvos parados a ≤ 1 px da referência (192) | ccd 138 · dls 120 · **ccd+partidas 141** | ccd 148 · dls 77 · **ccd+partidas 151** |
| Pior distância acima da referência | ccd 146 px · ccd+partidas 146 px | ccd 73 px · **ccd+partidas 7,5 px** |
| Maior salto ao vivo (quadros > 30°) | ccd **75,9° (1)**, igual à P06 · dls 164° (17) · ccd+partidas 19° (0) · **política 20° (0)** | ccd 20° (0) · dls 179° (168) · **política 20° (0)** |
| Erro p95 ao vivo nos trechos alcançáveis | 0 px em todos menos dls | 0 px |
| Alvo a 1,5× o alcance: desvio da direção | ccd/política 0° · dls 25° | ccd/política 0° · dls 0,8° |
| Passou do limite | nunca | nunca |

O CCD daqui reproduz o salto de 76° que a P06 mediu no braço de 3 em D. Isso confirma que a régua
é a mesma.

## Conclusão do rascunho

- **Política para cadeias com limites:** `ccd+partidas` com teto de giro por quadro. Ela tira os
  saltos ao vivo (de 76° para 20°) sem atrasar o alvo nos trechos alcançáveis, e melhora os alvos
  parados.
- **DLS rejeitado:** fica preso nos limites, salta ao vivo e não aponta para alvo inalcançável no
  braço.
- **Ainda em aberto:** no braço de 3, 51 dos 192 alvos parados ficam a mais de 1 px da
  referência, porque o CCD cai no mínimo local do cotovelo. Para braço, a proposta é usar o
  analítico de dois ossos (ombro e cotovelo) e apontar o punho dentro do limite, e medir isso na
  D05 em D. As partidas extras sozinhas não resolvem.
- Os números são do protótipo em Python (contagens e ângulos). O tempo vale só no runtime em D.

Testes: `tests/foundation/test_d05_ik.py` (7 casos, versão rápida, 3 s). O CI roda
`tools/d05_ik.py --rapido` e reprova se a política saltar acima de 30°, se algum limite for
ultrapassado ou se as partidas extras piorarem o CCD.

## Proposta (depois da P20)

1. No runtime `ivt.rig`: dois ossos analítico (membros), braço de 3 = analítico + punho, FABRIK
   (cadeias sem limite), `ccd+partidas` com teto por quadro (cadeias com limite).
2. Teto por quadro e número de partidas configuráveis por cadeia; padrão de 20° e 2.
3. Medir o tempo em D nos cenários da P06 antes de fechar.
