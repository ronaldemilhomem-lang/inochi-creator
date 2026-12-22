# I02 — Rastreamento facial (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A I02 continua `pendente`** no plano
  (depende da I01, da D06, da P13, da P20 e do G0).
- Critério: calibração, suavização, perda e reconexão.

## Lacunas (`docs/i02/lacunas.json`)

1. **Sem calibração** (alta). O valor do app vai direto para o parâmetro:
   - sem pose neutra (quem senta torto fica com o personagem torto);
   - sem escala por pessoa;
   - sem saber o sinal de cada eixo, só com um "inverter".

   A P11 mediu que o MediaPipe vê o giro 11% menor e o OpenSeeFace de 16% a 22% maior.
2. **Congela quando perde** (alta).
   - Quando o app para de mandar, o adaptador continua "rodando" e os parâmetros ficam parados
     no último valor para sempre. O facetrack-d tem `isReceivingData`, mas o editor não usa.
   - Não há suavização no editor.
   - Quando o rosto volta, o personagem pula.

## O que foi feito (`tools/i02_rosto.py`)

**Calibração guiada**, em quatro passos curtos:
- **Neutro:** 2 s parado.
- **"Vire para a sua esquerda", "levante o queixo" e "incline para a esquerda"**, até onde for
  confortável. Cada passo descobre qual eixo do app mexeu e com que sinal. Isso resolve a
  pendência da I01: os sinais de **qualquer** app saem medidos na hora, sem tabela, como a P11
  fez entre as 24 trocas de eixo. O tamanho do movimento vira a escala daquele eixo.
- **"Feche os olhos"** (opcional): o máximo da piscada. Sem esse passo vale 0,75, que é o que a
  P11 viu no MediaPipe.

A calibração **recusa com o motivo e o que fazer** nestes casos:
- mexeu no neutro (desvio acima de 2°);
- rosto sumiu em mais de 20% dos quadros;
- movimento menor que 8°;
- dois eixos mexeram parecido;
- dois passos caíram no mesmo eixo;
- faltou um passo;
- o app não manda a cabeça.

**Suavização:** One Euro por canal com os valores da P13. Cabeça: 0,5 Hz, beta 0,1. Expressões:
0,5 Hz, beta 1. A conta é a mesma do `ivt_filtros.d`, conferida à mão no teste.

**Perda:** sem amostra, cada valor fica parado 0,3 s e depois volta ao neutro do catálogo, com
constante de 0,25 s. Nunca congela e nunca dá NaN.

**Volta:** filtros zerados (sem velocidade velha) e rampa suave de 0,2 s do valor atual até o
rastreado.

## Conferência (séries sintéticas no protocolo da I01)

- **App com eixos trocados e invertidos** (o giro chega no "aceno" do app com sinal trocado, e
  assim por diante): a calibração achou os três eixos e sinais certos. Escala: 25,0°, 14,9° e
  17,9° (pedido: 25°, 15° e 18°). Piscada máxima: 0,74.
- **Depois de calibrar:**
  - a cabeça fica relativa ao neutro (o neutro torto de 4°, −3° e 1° some);
  - piscada em descanso dá cerca de 0, e olho fechado (0,74 no app) dá cerca de 1.
- **Recusas:**
  - "neutro: a cabeça mexeu (4,2° de desvio); fique parado 2 s";
  - "vire_esquerda: movimento pequeno (5,0°); vá até onde for confortável";
  - também conferidos: ambíguo, rosto sumido e mesmo eixo.
- **Suavização:** parado com ruído de 0,5°, o tremor na saída caiu de 0,020 para 0,006 (−70%).
  Num degrau de 20°, chega a 90% em 33 ms.
- **Perda de 2 s:**
  - segura exatamente 0,3 s;
  - depois de 2 s está a menos de 5% do neutro;
  - na volta, nenhum quadro salta mais que 25% do movimento;
  - 0,4 s depois está no valor rastreado.
- **10 minutos simulados** (30 qps) com quedas aleatórias de 0,1 a 5 s e NaN do app: todos os
  valores ficaram finitos e na faixa. A simulação leva cerca de 1,3 s.

## Falta (para a etapa real)

- **Expressões com rosto real e 10 minutos na webcam mínima** (pendência da P11). Precisa do PC
  do dono, junto com a P19.
- Em D, no editor: a janela da calibração com os quatro passos e o mesmo pipeline depois do
  provedor da I01.
- Calibração por expressão além da piscada (boca, sobrancelha), se o teste real mostrar que
  precisa.
- Interpolação entre amostras para o desenho a 60/144 qps (citada na P13): hoje segura a última.

Testes: `tests/foundation/test_i02_rosto.py` (8). CI: passo "I02 (rascunho)" na fundação.
