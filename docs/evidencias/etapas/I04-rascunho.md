# I04 — Corpo (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A I04 continua `pendente`** no plano
  (depende da I02, da P12, da P20 e do G0).
- Critério: MediaPipe ou solução aprovada para pose corporal; calibração, oclusão e confiança.
- Base: a decisão da P12.
  - Pose Landmarker **lite** como padrão e **full** como "qualidade".
  - Calibração de 2 s.
  - A visibilidade sozinha não serve para saber se o ponto foi visto: atrás de um objeto, 55% dos
    pontos saem "visíveis"; fora da imagem, 24%.

## Lacunas (`docs/i04/lacunas.json`)

1. **Corpo só por app externo** (alta). O único caminho de corpo do editor é o receptor VMC. É
   preciso outro programa rastreando e mandando ossos.
2. **Osso sem confiança** (alta). Cada osso vai direto ao parâmetro:
   - sem pose neutra;
   - sem saber se o ponto foi visto ou adivinhado;
   - congela quando some;
   - a rotação entra em radianos presa em 0..1, o mesmo defeito da cabeça na I01.

## O que foi feito (`tools/i04_corpo.py`)

**Confiança por ponto, com quatro provas** (a P12 pediu três, e a quarta saiu dos testes):
1. visibilidade ≥ 0,5;
2. o ponto está dentro da imagem;
3. **continuidade:** o ponto não pulou mais de 6 troncos por segundo. Um ponto que pulou só volta a
   valer depois de 3 quadros seguidos coerentes;
4. **comprimento do osso** igual ao da calibração, com 25% de tolerância. Um ponto adivinhado
   costuma encurtar ou esticar o braço.

Depois de qualquer falha, o ângulo entra em **quarentena** e só volta com 3 quadros bons seguidos.
Isso custa 66 ms na volta.

**Calibração de 2 s:**
- Guarda o viés de cada ângulo e o comprimento dos ossos.
- Recusa com o motivo e o que fazer:
  - mexeu: "fique parado 2 s com os braços soltos";
  - de lado: "fique de frente para a câmera";
  - faltou ponto: "afaste-se até aparecer da cabeça ao quadril".

**Ângulos:** ombro e cotovelo de cada lado; giro, inclinação e aceno do tronco. O sinal é o mesmo
da cabeça na I01. Os ângulos vão para os ids `corpo.angulo_*` da H01 e para os ossos do rig (D06),
com espelho.

**Antebraço apontado para a câmera** (a P12 mediu 30° a 45° de erro nesse caso): quando o
antebraço aparece com menos de 60% do comprimento calibrado, o cotovelo **segura o último valor
bom** e avisa.

**Suavização, perda e volta** iguais às da I02, **ângulo por ângulo**. Um braço fora da imagem
volta ao neutro enquanto o tronco continua rastreado.

## Conferência (corpo sintético de palitos projetado como uma webcam a 1,25 m)

- **Calibração:** viés de 6° posto no cotovelo de propósito, achado com menos de 1° de erro. As
  três recusas acontecem.
- **Depois de calibrar:**
  - cotovelo de 90° lido como 90° ± 3°;
  - braço levantado lido sem o viés;
  - tronco com giro de 20° e inclinação de −8° lidos com ± 2°.
- **Pulso tampado**, com o MediaPipe dizendo "visível" (0,8) e adivinhando a posição até 15% da
  imagem longe:
  - o cotovelo segura o valor bom nos primeiros 0,27 s;
  - depois só desce para o neutro, sem pulos.
- **Taxa:** em 50 sementes, 0,9% dos quadros adivinhados entraram. Confiando só na visibilidade,
  seriam 100%.
- **Braço fora da imagem:** o ombro desse lado volta ao neutro e avisa "fora da imagem". O giro
  de 15° do tronco segue certo.
- **Antebraço para a câmera:** o cotovelo fica exatamente no último valor bom, com o aviso.
- **Ninguém na imagem por 2 s:** tudo no neutro. Na volta, nenhum salto e nenhum NaN.
- **Espelho:** o braço esquerdo da pessoa mexe o braço direito do personagem.

## Falta (para a etapa real)

- **Pessoa real na webcam do dono**: roupa larga, cabelo comprido, luz de casa. A P12 só tinha um
  corpo sintético, e o coletor da P19 mede isso.
- **Tempo:** rosto 7,6 ms + corpo lite 11,8 ms + mãos 16,4 ms dá 36 ms, e não cabe em 30 qps num
  núcleo (achado 6 da P12). A I06 decide entre linhas separadas, mãos a uma taxa menor ou medir o
  Holistic Landmarker.
- **`libmediapipe` compilada do código**, sem o envio para o Google (achado 1 da P12). Entra na
  J05/P20.
- Em D, no editor: o provedor de pose atrás da interface da I01 e a tela de calibração.

Testes: `tests/foundation/test_i04_corpo.py` (7). CI: passo "I04 (rascunho)" na fundação.
