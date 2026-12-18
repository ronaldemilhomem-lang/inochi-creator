# H05 — Sugerir correções (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A H05 continua `pendente`** no plano
  (depende da H04, da P05, da P20 e do G0).
- Critério: explicação, prévia, confiança e desfazer.

## Lacunas (`docs/h05/lacunas.json`)

1. **"Fix Scale" cego** (alta): a única correção automática de ligação do editor soma 1 em toda
   escala, sem explicar, sem prévia e sem ver se já estava certo. Clicar duas vezes soma 2.
2. **Auto espelho sem prévia** (média): o preenchimento espelhado grava direto, sem medir se dobrou
   a malha.

## As sugestões (`tools/h05_sugestoes.py`)

Para cada problema da H03 e da H04, cada sugestão tem quatro partes:

- **Explicação** em palavras simples: o que está errado, o que muda e o que se perde.
- **Prévia**: aplicada numa cópia e medida de novo com a H03 e a H04. Só é oferecida se o problema
  some e não aparece nenhum erro novo; senão vai para "recusadas" com o motivo (o mesmo portão da
  D03).
- **Confiança**: *alta* quando é a única leitura (o Inochi2D já ia descartar aquilo ao abrir, ou é
  prender um número na faixa sem mudar a imagem); *média* quando é uma escolha razoável; *baixa*
  quando muda a intenção do rig. A suavização da D03 cai para baixa se mexer em mais de 25% dos
  vértices.
- **Desfazer**: cada mudança guarda o antes e o depois; desfazer volta ao JSON idêntico.
  "Corrigir o que é seguro" aplica só as de confiança alta, medindo depois de cada uma, como uma
  ação só.

| Problema | Sugestão | Confiança |
|---|---|---|
| R02 ligação órfã | apagar a ligação (o SDK já descarta) | alta |
| R03 máscara quebrada | tirar a máscara | alta |
| R04 trilha quebrada | apagar a trilha | alta |
| V03 padrão fora da faixa | prender na faixa | alta |
| V06 opacidade/limiar fora | prender em 0..1 | alta |
| V02 ponto de eixo repetido | ficar com a primeira chave | média |
| D01 só entre chaves (Cubic) | trocar para Linear | média |
| D01/D02 em chave | suavizar a chave (D03) | média, ou baixa se mexe em >25% |
| D04 escala zera | somar 1, só se parece o jeito antigo | média |
| C01 laço de física | tirar a ligação que fecha o laço | baixa |
| D01 só na soma | diminuir os dois juntos até não dobrar (−5% de margem) | baixa |
| S01 assimetria | copiar espelhado, nos dois sentidos; a pessoa escolhe | baixa |

Sem sugestão automática (com o motivo dito à pessoa): R01, R05, R06, V01, V04, V05, V07, V08,
T01–T05 e D03.

## Conferência

| Caso | Sugestões oferecidas |
|---|---|
| h03 ligação sem nó | Apagar a ligação órfã de Teste_X (alta) |
| h03 máscara sem fonte | Tirar a máscara quebrada de 008_rect (alta) |
| h03 máscara de grupo | Tirar a máscara quebrada de 008_rect (alta) |
| h03 animação sem parâmetro | Apagar a trilha quebrada da animação a (alta) |
| h03 animação eixo Y em 1D | Apagar a trilha quebrada da animação a (alta) |
| h03 laço de física | Tirar a ligação que faz laço com a física fisica cabelo (baixa) |
| h03 eixo repetido | Tirar o ponto de eixo repetido de Teste_X (media) |
| h03 opacidade | Prender opacity de 000_Cabeça em 0..1 (alta) |
| h03 uuid repetido | nenhuma |
| h03 NaN | nenhuma |
| h04 cubico_entre_chaves | Trocar Curva de Cubic para Linear em rosto (media); Suavizar as chaves de Curva em rosto (baixa) |
| h04 invertido_na_chave | Suavizar as chaves de Dobra em rosto (baixa) |
| dobra_local | Suavizar as chaves de Sobe em rosto (media) |
| h04 soma_inverte | Diminuir A e B juntos para 68% (baixa) |
| h04 escala_zera | Somar 1 na escala de Some em rosto (media) |
| h04 assimetrico | Copiar Piscar de 'olho esq' para 'olho dir' (espelhado) (baixa); Copiar Piscar de 'olho dir' para 'olho esq' (espelhado) (baixa) |
| h04 esticado | Suavizar as chaves de Estica em rosto (baixa) |
| h04 limpo | nenhuma |

Para cada sugestão: a prévia resolve o problema, não cria erro, e aplicar + desfazer volta ao
modelo idêntico. Sugerir nunca muda o modelo. Uma correção que cria erro novo é recusada (teste).
"Corrigir o que é seguro" num modelo com ligação órfã, máscara quebrada e opacidade 1,7 arruma os
três numa ação, e desfazer volta tudo.

## Falta (para a etapa real)

- Painel no editor: lista de problemas, prévia lado a lado (malha antes/depois) e botão por
  sugestão, cada um uma ação do histórico.
- Suavização com o ARAP da P05 no lugar do laplaciano, quando o shim nativo existir.
- Calibrar os limites com modelos reais da P17/P18.

Testes: `tests/foundation/test_h05_sugestoes.py` (8). CI: passo "H05 (rascunho)" na fundação.
