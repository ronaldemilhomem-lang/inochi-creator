# F02 — Predefinições de física (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A F02 continua `pendente`** no plano
  (depende da F01 e da P20).
- Critério: cabelo, roupa, acessórios, orelhas e caudas.

## O que o rascunho faz (`tools/f02_predefinicoes.py`)

- **9 predefinições:** franja, cabelo do lado, cabelo longo, rabo de cavalo, roupa (saia, barra,
  capa, manga), fita ou laço, pingente ou brinco, orelha de bicho e cauda.
- **Só campos que o Inochi2D já tem** (tipo de modelo, gravidade, comprimento, frequência e os
  dois amortecimentos). Abrem em qualquer Inochi2D e valem no modo compatível e no passo fixo do
  runtime estendido (P09).
- **Descritas pelo que se sente:** quantas vezes por segundo balança e quanto amortece. O
  comprimento do pêndulo sai da conta (L = g / (2πf)²). Peça maior balança mais devagar, como um
  pêndulo de verdade (f cai com a raiz da altura), dentro de 0,3 a 3 Hz.
- **Mola:** o quique fica sempre pelo menos 1,5× mais rápido que o balanço, senão vira elástico, e
  a mola sempre tem amortecimento (sem amortecimento ela ganha energia, P09).
- **Palpite pelo nome da camada**, em português, inglês e japonês, com os termos da D01 e outros
  (cauda, fita, brinco, saia, orelha de gato...). Orelha comum não ganha física. Sem palpite, a
  pessoa escolhe.

## Conferido

- Cada predefinição, em peças de 50 a 2.000 px, fica dentro do objetivo da categoria (quanto
  passa do ponto e em quanto tempo assenta) e é estável no modo compatível a 15, 24, 30, 60, 144 e
  240 FPS, pelo aviso da F01.
- **Na réplica bit a bit do Inochi2D (P09)**, a 60 FPS numa peça de 400 px, a resposta bate com a
  conta:

| Predefinição | Passa do ponto (réplica / conta) | Assenta (réplica / conta) |
|---|---|---|
| franja | 9,3% / 9,5% | 0,58 s / 0,66 s |
| cabelo do lado | 20,4% / 20,5% | 1,10 s / 1,18 s |
| cabelo longo | 30,9% / 30,9% | 2,18 s / 2,27 s |
| rabo de cavalo | 30,8% / 30,9% | 1,93 s / 2,02 s |
| roupa | 4,5% / 4,6% | 0,67 s / 0,65 s |
| fita | 36,1% / 37,2% | 0,98 s / 1,18 s |
| pingente | 51,8% / 52,7% | 2,07 s / 2,12 s |
| orelha de bicho | 8,8% / 9,5% | 0,47 s / 0,53 s |
| cauda | 37,2% / 37,2% | 2,97 s / 3,54 s |

Os números da réplica ficam em `docs/f02/predefinicoes.json`.

## Falta para fechar a F02 (depois da P20)

- O menu de predefinições no inspetor do nó de física, com prévia.
- Vento e gravidade nas predefinições (F03).
- Ajuste fino com a pessoa nos modelos reais: os objetivos de cada categoria são um primeiro
  palpite.

## Verificação

- `python tools/f02_predefinicoes.py` (passo no CI da fundação) e
  `tests/foundation/test_f02_predefinicoes.py` (8 testes).
