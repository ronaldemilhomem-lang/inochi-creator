# D03 — corrigir distorções (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A D03 continua `pendente`** no plano
  (depende da D02, da P05 e da P20). Rascunho: o portão que decide se uma correção vale e um
  corretor simples para testar o portão.
- Critério: suavização com âncoras e prévia. R06: a suavização é candidata, não garantia; rejeitar
  o que agrava a geometria; medir inversões, área e alongamento antes e depois; prévia, desfazer e
  diagnóstico do que não dá para corrigir.

## Lacunas (`docs/d03/distorcoes.json`, conferidas no CI)

| Lacuna | Prioridade |
|---|---|
| A deformação editada (pincel, pontos, caminho) é gravada sem medir nada: triângulo invertido só aparece quando alguém olha | alta |
| O Path Deform original inverte até em movimento rígido (P05: 8 malhas reais ao transladar, 8 ao girar) | média |

Fora do código do editor: a mistura linear entre chaves também distorce (P05: girar 45° perde 15%
da área na meia pose). A medição confere a pose **e** o meio entre chaves vizinhas.

## Regra (`tools/d03_distorcoes.py`, régua da P05)

1. Acha triângulos invertidos ou esticados além do limite (alongamento conformal 4).
2. Solta só os vértices a até 2 anéis deles; o resto e as âncoras ficam parados.
3. Suaviza o **deslocamento**, não a posição: pose parada continua parada.
4. **Portão**: inversão manda. Com menos inversões, aceita se nenhum triângulo passar do
   alongamento máximo. Com o mesmo número, só aceita se alongamento e área melhoram. Senão a pose
   volta como estava, com o motivo.
5. O que continua invertido vira diagnóstico.

| Caso | Antes → depois (invertidos) | Resultado |
|---|---|---|
| Um vértice puxado por cima do vizinho | 2 → 0 | aceito |
| Giro rígido de 30° (pose limpa) | 0 → 0 | recusado ("nada melhorou"); nada muda |
| Dobra de 180° pedida, com âncoras nas duas pontas | 36 → 40 | recusado; 36 triângulos no diagnóstico |
| Metade arrastada 12 px com um vértice para trás | 12 → 0 | aceito; a borda arrastada continua em −12 px |

Um ajuste feito no caminho: a primeira versão do portão recusava o caso da metade arrastada. Ela
exigia que o alongamento p95 não subisse, mas desdobrar espalha a compressão. Agora a inversão
manda, e o limite fica no alongamento máximo.

Limite honesto: quando o defeito é o próprio movimento (o vértice puxado), corrigir desfaz parte
dele. Por isso a correção é sempre prévia, com "Aplicar" ou "Cancelar", e nunca automática. O
corretor do produto é o ARAP da P05 (libigl, pelo shim); o portão e os casos valem para ele.

Testes: `tests/foundation/test_d03_distorcoes.py` (9 casos).

## Proposta (depois da P20)

1. Medir ao soltar o mouse; triângulos ruins em vermelho.
2. Botão "Corrigir distorções": prévia lado a lado, âncoras pintáveis (padrão: vértices editados à
   mão), "Aplicar" num só passo de desfazer.
3. Diagnóstico listando o que não foi corrigido e por quê.
