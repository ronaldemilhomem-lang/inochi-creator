# E04 — Guias anatômicas (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A E04 continua `pendente`** no plano
  (depende da E03 e da P20).
- Critério: olhos, nariz, boca, centro e grade.

## O que o rascunho faz (`tools/e04_guias.py`)

As guias são desenhadas sobre o manequim da E02 e giram com os controles da E03.

**Rosto** (curvas na superfície da cabeça; só aparece a parte virada para a câmera):
- linha do centro (do topo ao queixo, passando por nariz e boca);
- linhas dos olhos, do nariz e da boca, na altura de cada ponto;
- grade da cabeça (paralelos e meridianos), com densidade de 2 a 12.

**Corpo** (no plano do corpo, sempre à mostra, como uma régua):
- linha do centro, do topo ao chão;
- régua de cabeças: uma linha a cada altura de cabeça, a partir do topo;
- linhas dos ombros e do quadril.

Projeção ortográfica com a câmera de frente, como na P10. O quadro pode ser o rosto (a cabeça
ocupa 80% da altura) ou o corpo inteiro. Quando uma curva passa para trás da cabeça, ela é
cortada exatamente na silhueta, e não no ponto mais perto da amostragem.

## Conferido

- Nos três manequins, em 6 poses de cabeça × 2 de corpo, cada ponto visível (olhos, nariz,
  boca, topo, ombros, quadril) cai sobre a sua guia a menos de 0,5 px numa imagem de 512 px.
- Inclinar a cabeça gira a linha dos olhos pelo mesmo ângulo.
- Virar 60° esconde a orelha que vai para trás e mostra a outra.
- Inclinar no pescoço ou no quadril dá lugares diferentes, porque os pivôs são diferentes.
- A régua tem uma linha por cabeça, com espaço igual.

**Ajuste na E02:** nariz, boca e queixo agora ficam na superfície da cabeça, como os olhos, para as
guias passarem por eles. Os hashes dos manequins foram registrados de novo.

Prévia: `python tools/e04_guias.py --previa arquivo.png` (neutro, virando, acenando e
inclinando, e o corpo inteiro).

## Falta para fechar a E04 (depois da P20)

- Desenhar as guias no painel da referência 3D (E01), com liga e desliga por guia.
- Usar a mesma projeção da referência 3D (perspectiva da P10) quando a sobreposição da E05
  pedir.

## Verificação

- `python tools/e04_guias.py` (passo no CI da fundação) e `tests/foundation/test_e04_guias.py`
  (9 testes).
