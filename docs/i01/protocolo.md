# Protocolo interno de rastreamento (`inochivtuber.rastreio` v1)

Rascunho da I01. A versão que vale para máquina é `docs/i01/protocolo.json`; este texto explica.

## Por que existe

O editor falava direto com os adaptadores do facetrack-d e ligava cada parâmetro ao nome que o
app mandava. Cada app chama a mesma coisa de um jeito (`EyeBlinkLeft`, `eyeBlink_L`,
`eyeBlinkLeft`, `ftEyeBlinkLeft`), e a cabeça chegava em radianos presa em 0..1. Agora todo
provedor entrega **a mesma amostra**, e o resto do programa só conhece ela.

## A amostra

| Campo | O que é |
|---|---|
| `versao` | 1 |
| `t` | segundos no relógio do PC, na chegada |
| `estado` | `ok` (amostra boa há menos de 0,5 s), `perdido` (repete a última boa), `parado` (nenhum provedor) |
| `canais` | nome canônico → número finito, já dentro da faixa |
| `extras` | nomes conhecidos fora do ARKit (MeowFace, VRM), sem garantia |
| `descartes` | quanto foi jogado fora ou preso neste pacote |

Canal que o app não manda fica **ausente**. Ele nunca vira 0, porque 0 é um valor (olho aberto,
boca fechada) e esconderia a falta.

## Canais

- As **52 formas do ARKit** em camelCase (`eyeBlinkLeft`, `jawOpen`…), de 0 a 1. "Left" é o
  lado da **pessoa**.
- **Cabeça**, em graus, na convenção da E03:
  - `cabeca.giro` (X): positivo = a pessoa vira para a esquerda dela;
  - `cabeca.aceno` (Y): positivo = levanta o queixo;
  - `cabeca.inclinacao` (Z): positivo = orelha esquerda no ombro esquerdo.

## Nomes de cada app

- Maiúsculas não importam (`EyeBlinkLeft` = `eyeBlinkLeft`).
- `_L`/`_R` vira `Left`/`Right` (iFacialMocap).
- Os `ft*` do facetrack-d vêm de uma tabela. Os que não têm equivalente no ARKit (vogais,
  `ftMouthX`) ficam de fora.
- Nome desconhecido é contado e **nunca adivinhado**.

## Limpeza na chegada

- Número que não é finito (NaN, infinito): jogado fora e contado.
- Fora da faixa: preso na faixa e contado.
- O mesmo canal duas vezes no pacote: vale o primeiro, o outro é contado.

## Provedores

| Nome | App | Caminho |
|---|---|---|
| `vtubestudio` | VTube Studio, MeowFace | receptor novo da P14 (UDP 21412, pareado pelo IP) |
| `ifacialmocap` | iFacialMocap, MeowFace | receptor novo da P14 (UDP 49983) |
| `mediapipe` | webcam | MediaPipe Face Landmarker pela API C (P11), One Euro depois (P13) |
| `facetrack` | OpenSeeFace, VMC | adaptadores do facetrack-d que ficam |

Cada provedor implementa `iniciar(opções)`, `parar()` e `ler(agora)`. `ler` devolve a amostra
mais nova ou nada, e **nunca** levanta exceção. Se levantar, o gerente conta, segue e marca
"perdido". Trocar de provedor não para a sessão: quem consome continua vendo os mesmos canais.

A tabela de eixos da cabeça de cada app está no JSON. **Os sinais ainda não foram medidos.** A
I02 confere cada um com a cena de pose conhecida da P11.

## Para os parâmetros (catálogo da H01)

`para_catalogo` usa as fontes que o catálogo da H01 declara:
- cabeça ÷ escala do catálogo (±30°, ±20°, ±30°);
- `olho_*.abrir` = 1 − eyeBlink;
- olhar pela diferença entre "para fora" e "para dentro";
- boca e sobrancelha.

Com o **espelho** ligado (o padrão, como uma selfie):
- o olho esquerdo da pessoa mexe o olho **direito** do personagem;
- giro e inclinação trocam de sinal.

Id sem fonte no pacote fica de fora, em vez de voltar ao neutro.
