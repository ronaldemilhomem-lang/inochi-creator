# F01 — Auditar a física original (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A F01 continua `pendente`** no plano
  (depende da D06, da P09 e da P20).
- Critério: linha de base e modelo de passo de tempo.

## Já decidido na P09 (não muda)

Arquivo antigo continua com a física do Inochi2D, sem mudança. O runtime estendido usa os mesmos
modelos em passo fixo de 1/240 s. A mola corrigida é só uma opção. A corrente XPBD entra como nó
novo. Box2D e PBD ficam fora.

## Linha de base (`docs/f01/baseline.json`)

Os 336 casos de estabilidade da réplica bit a bit da P09 (pêndulo e mola, comprimentos,
frequências, amortecimentos, a 15, 60 e 240 FPS), com o SHA-256 da saída. Resultado do original:
189 ok, 47 travam, 73 divergem e 27 não assentam.

## Modelo de tempo do SDK

- Passo do quadro = tempo atual − tempo do quadro anterior. É limitado a 10 s **só por cima** e
  quebrado em passos de 0,01 s e o resto.
- Nada impede passo negativo, e ele vira um passo de física para trás.
- Depois de um engasgo longo, podem ser até 1.000 passos num quadro.

## Aviso de instabilidade (`tools/f01_fisica.py`)

O modo compatível usa RK4 explícito. A conta de estabilidade do RK4 com os modos do pêndulo e da
mola diz, para cada nó e FPS, se o passo explode. Na linha de base ela avisou **todos os 120 casos**
que travam ou divergem, com 5 alarmes a mais e nenhum caso perdido. Ela também avisa a mola sem
amortecimento, que ganha energia (achado da P09). Assim o editor pode avisar sem mudar o arquivo,
como a P09 pediu.

## Achados (medidos na réplica da P09)

1. **Alta — exportação de vídeo com o relógio voltando.** Ao começar a exportar, a função de
   tempo passa a contar de 0, e o passo seguinte fica negativo (0 − tempo do editor). Simulei
   com o relógio voltando 502 s:
   - âncora parada: nada muda;
   - âncora andando 20 px (pose do quadro 0 diferente da atual): o pêndulo vira 152° e a mola
     **explode** (3,5·10¹⁴ px);
   - sem o relógio voltar, o mesmo movimento dá 11° no máximo.

   O `resetDrivers` vem logo depois da troca, mas a física do primeiro quadro ainda roda com o
   passo negativo. Isso precisa ser confirmado no editor de verdade antes de corrigir.

   **Conferido no editor em 22/12/2026: não acontece.** O `resetDrivers` chama `inUpdate` outra
   vez, e o passo que chega à física é 0. A mesma medição achou três defeitos de verdade no relógio
   da exportação, já corrigidos (`corrigidas` em `docs/f01/auditoria.json`).
2. **Média — o inspetor aceita física instável sem avisar.** As faixas dos campos aceitam, por
   exemplo, uma mola de 20 Hz com amortecimento 2, que explode a 60 FPS.
3. **Média — comprimento 0 é aceito.** Todo passo vira número inválido e é desfeito: o nó congela,
   e a mola nem acompanha a âncora.

**Proposta:** um relógio seguro (passo negativo vira 0, e acima de 0,25 s vira 0,25 s, com aviso),
para o editor e para o runtime estendido.

## Falta para fechar a F01 (depois da P20)

- O nó de física com o modo (compatível, passo fixo ou corrente) e os avisos no inspetor.

## Verificação

- `python tools/f01_fisica.py` (passo no CI da fundação) e `tests/foundation/test_f01_fisica.py`
  (11 testes).
