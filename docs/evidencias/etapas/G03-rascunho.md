# G03 — Curvas (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A G03 continua `pendente`** no plano
  (depende da G02, da P08 e da P20).
- Critério: linear, constante e Bézier; tangentes e limites.
- Base: a decisão da P08. O modelo de curva do protótipo `tools/p08/ivt_curvas.d` (tiques,
  interpolação por trecho, alças em 4 modos, limitada como padrão) e o editor gráfico próprio. A
  análise do original, a conversão sem perda das trilhas antigas e o editor no build de automação
  já foram provados lá e não se repetem.

## Lacunas (`docs/g03/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| Menu só com Nearest/Stepped/Linear/Cubic, um modo por trilha; sem Bézier, tensão, alças nem gráfico | alta |
| Curva que passa da faixa do parâmetro vira patamar calado (o Cubic do SDK passa das chaves em 52% dos trechos) | média |

## O que o rascunho faz (`tools/g03_curvas.py`)

- **O mesmo modelo da P08 em Python**, conferido **bit a bit** contra o protótipo em D: 36 curvas
  sorteadas (57 trechos Bézier, alças automáticas, limitadas e livres) × 41 instantes.
  `tools/g03/p08_ref.d` gera `docs/g03/referencia_p08.json`.
- **Tangentes:**
  - a limitada nunca passa das chaves vizinhas (200 curvas sorteadas);
  - a automática é contínua (C1);
  - arrastar uma alça automática ou limitada a deixa alinhada; a outra alça gira junto e mantém
    o comprimento;
  - na livre, a outra alça fica onde está;
  - "plana" zera a inclinação e "quebrar" solta as alças.
  - A alça guardada é presa ao trecho, então nunca passa da vizinha. Alça com o tempo ao contrário
    é recusada, porque a curva tem de ser função do tempo.
- **Limites de valor:** `limitar` encurta só as alças que levam o casco do trecho para fora da
  faixa. Pela propriedade do casco convexo, a curva inteira cabe. Em 300 curvas livres sorteadas,
  mais de 100 passavam da faixa e todas ficaram dentro depois. A função devolve os trechos que
  mudaram (aviso). Chave fora da faixa é recusada.
- **Constante:** a chave vale a partir do seu quadro. As trilhas antigas mantêm a semântica do
  original (`a_esquerda`, P08).
- **Copiar e colar:** o recorte leva interpolação, modo e alças como campos a mais no formato
  da G02, que cola só os valores.
- **Formato original** (regra da P08):
  - só linear em quadros inteiros passa direto;
  - só constante vira Stepped, com o aviso do quadro de atraso quando se trava no FPS;
  - o resto vira uma chave linear por quadro, igual à curva nos quadros, com a perda listada.

## Conferência (CI: passo "G03 (rascunho)")

`python tools/g03_curvas.py`. Testes: `tests/foundation/test_g03_curvas.py` (7).

## Fica para depois

- O editor gráfico em D é o da P08 (`ivt_curvas.d`). Ligar no painel depois da P20, com o
  desfazer da G02.
- Avaliação no runtime por busca binária (já é assim no modelo): J/H.
