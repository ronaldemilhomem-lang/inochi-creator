# E06 — Sincronização (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A E06 continua `pendente`** no plano
  (depende da E05, da H01 e da P20).
- Critério: referência 3D integrada e obrigatória na 1.0; parâmetros sincronizados.
- Decidido na auditoria (L05): o 3D só gera valores de parâmetro, e a deformação 2D continua
  sendo a do Inochi2D. Ângulo X = giro ÷ 30°, Y = aceno ÷ 20°, Z = inclinação ÷ 30°, limitados
  a −1…1, com escalas configuráveis. Aceite: girar o manequim a 30° leva o parâmetro X
  exatamente a 1,0.

## O que o rascunho faz (`tools/e06_sincronizar.py`)

- **Referência → modelo:** os ângulos da E03 viram valores de parâmetro pela regra da L05, na
  faixa de cada parâmetro do modelo. Um ângulo além da escala leva o parâmetro ao extremo, com
  aviso. A escala de cada eixo pode ir de 5° a 90°.
- **Modelo → referência:** mexer no parâmetro gira a referência, presa nos limites da E03, com
  aviso.
- **Ligação automática pelo nome:** acha os parâmetros de ângulo do modelo, inclusive o
  "Head:: Yaw-Pitch" 2D do Inochi2D, nomes no estilo Live2D (ParamAngleX) e em japonês
  (角度 Y). Também separa cabeça de corpo.
  - Dois candidatos para o mesmo eixo é conflito: nenhum é ligado, e a pessoa escolhe.
  - Um eixo da cabeça sem parâmetro no modelo vira aviso.
  - Um parâmetro com sentido contrário ganha `inverter` na ligação.
- **Rastreamento:** a cabeça no mundo (o que o rastreador mede) vira ângulo da cabeça relativo ao
  corpo, que é o que o parâmetro do modelo mede.
- **Sem vaivém:** ida e volta entre referência e parâmetro dá os mesmos valores, repetida
  várias vezes.

## Conferido

- Aceite da L05: 30° de giro dá exatamente 1,0, e também 20° de aceno e 30° de inclinação.
- **Achado e correção na E03:** o limite padrão da inclinação da cabeça era ±25°. Com ele, a
  referência nunca levaria o parâmetro Z a 1,0, porque a L05 divide por 30°. O limite passou para
  ±30°, dentro do teto de ±45°.
- **Esclarecido na E03:** a função de lá dava a posição do slider, com o limite no fim, e não o
  valor do parâmetro. O valor do parâmetro é daqui, pela L05.

## Falta para fechar a E06 (depois da P20 e da H01)

- Usar os IDs do catálogo de parâmetros da H01 no lugar dos nomes, que ficam só como palpite.
- Conferir o sentido de cada eixo nos modelos reais (Aka e Midori).
- Ligar a referência ao painel e ao rastreamento no editor.
- Deixar a referência obrigatória no fluxo da 1.0.

## Verificação

- `python tools/e06_sincronizar.py` (passo no CI da fundação) e
  `tests/foundation/test_e06_sincronizar.py` (14 testes).
