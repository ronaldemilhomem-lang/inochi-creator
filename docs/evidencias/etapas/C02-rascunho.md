# C02 — remapear UV (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A C02 continua `pendente`** no plano
  (depende da C01 e da P20). Rascunho: como a UV funciona hoje e a regra para remapear.
- Critério: tratar tamanhos diferentes e avisar incompatibilidade. R12: manter IDs, oferecer prévia
  e remapeamento; se incompatível, não destruir o rig original.

## Como a UV funciona hoje

A UV não é independente. Ao aplicar a malha, cada UV vira `posição do vértice em pixels / tamanho do
albedo + 0,5`. Ela é salva no modelo, mas é refeita a partir dos vértices em toda edição de malha.
Remapear só a UV não mexe nos vértices, então deformações e chaves dos parâmetros continuam.

## Lacunas (`docs/c02/remapear-uv.json`, conferidas no CI por `tools/c02_uv.py check`)

| Lacuna | Prioridade |
|---|---|
| Não há UV própria: qualquer remapeamento se perde na próxima edição da malha | alta |
| Trocar o albedo no Inspector estica a imagem; na primeira edição de malha ela "pula" de lugar sem aviso | alta |
| A mesclagem PSD/KRA sempre mantém a escala de pixel centrada; camada que cresceu de um lado fica deslocada | média |
| Nada avisa UV fora da imagem ou em área transparente depois da troca | média |

## Regra de remapeamento (rascunho, `tools/c02_uv.py`)

Três candidatos (`u' = u·s + o` por eixo): **esticar** (mesmo desenho em outra resolução),
**pixel_centro** (o que a mesclagem faz hoje) e **alinhar_caixa** (leva a caixa do alfa velho para a
do alfa novo). Cada um perde pelo pior entre `1 − IoU` (alfa velho contra o novo visto pela UV
remapeada) e a **distorção** (esticar mais num eixo que no outro). Sem a distorção, alinhar caixas
faria qualquer retângulo "servir": o teste do quadrado que virou faixa de 1 px mostra isso. Vence a
menor perda; em quase empate (1%) fica o mais simples. A classe usa os limites da C01 (5%/20%).

Depois avisa: UV fora de 0..1, mais de 5% das UVs em área transparente (sugere refazer a malha,
C03–C05) e distorção acima de 5%.

Exemplo real: `res/marca/logo.png` (128 px) para `logo_256.png` (256 px, margens diferentes):
esticar 0,975, pixel_centro 0,831, alinhar_caixa 0,996 → alinhar_caixa, compatível.

Testes: `tests/foundation/test_c02_uv.py` (11 casos: dobro do tamanho, tela que cresceu dos dois
lados e de um lado só, UVs seguindo o desenho, quadrado→faixa, proporção trocada, distorção de 10%
em risco, UV fora e transparente, e a lista de lacunas).

## Proposta (depois da P20)

1. Guardar na parte uma transformação de UV (`sx, ox, sy, oy`), salva no modelo, aplicada sempre que
   a UV for refeita dos vértices; o padrão é a identidade, então modelos antigos não mudam.
2. A troca da C01 calcula o remapeamento, mostra a prévia com a malha por cima e grava a troca e a
   transformação num só comando de desfazer.
3. Incompatível: nada é aplicado sem confirmação; com confirmação, a parte fica marcada para refazer
   a malha (C03–C05), e o rig original continua no desfazer.
