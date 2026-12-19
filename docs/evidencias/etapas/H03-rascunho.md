# H03 — Validar estrutura (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A H03 continua `pendente`** no plano
  (depende da C06, da H01, da P20 e do G0).
- Critério: referências, ciclos, valores inválidos e texturas conferidos antes de abrir e de salvar.

## Lacunas (`docs/h03/lacunas.json`)

1. **Salva sem validar** (`source/creator/package.d`): o editor grava o puppet como está. Um ponto
   de eixo repetido vira NaN na hora de animar (`findOffset` divide por zero) e uma ligação para um
   nó apagado vai para o arquivo.
2. **Abre e descarta calado**: no SDK 0.8.7, `Parameter.finalize` joga fora ligações para nós que
   não existem e `Part.finalize` joga fora máscaras sem fonte, sem aviso. O usuário só percebe
   depois de salvar por cima.

## O validador (`tools/h03_estrutura.py`)

`validar(puppet, texturas)` devolve uma lista de problemas, cada um com código, gravidade
(**erro** = trava, perde dado ou dá NaN; **aviso** = funciona, mas provavelmente não é o que se
quer), onde e o porquê. Não muda o modelo. `validar_arquivo` lê `.inp`/`.inx` pelo
`inx_inspect`; arquivo truncado vira A01, sem exceção. Malhas usam a C06.

Linha de comando: `python tools/h03_estrutura.py modelo.inx` (sai 1 se houver erro).

## Conferência

Os modelos limpos da Q01 (`simples`, `medio`, `assimetrico_a`, empacotados como `.inx`) passam sem
nenhum problema. Cada estrago abaixo, feito numa cópia do modelo da Q01, é achado com o código
certo e sem acusar outro:

| Estrago | Código | Gravidade | Mensagem |
|---|---|---|---|
| uuid repetido | R01 | erro | uuid 1000 repetido (também em '000_Cabeça') |
| ligação sem nó | R02 | erro | ligação para o nó 987654, que não existe: o SDK descarta ao abrir |
| máscara sem fonte | R03 | erro | máscara com fonte 555 que não existe: o SDK descarta ao abrir |
| máscara de grupo | R03 | erro | máscara com fonte 'Corpo' que não é desenhável |
| máscara própria | R06 | aviso | máscara do próprio nó não recorta nada |
| animação sem parâmetro | R04 | erro | parâmetro 4242 não existe |
| animação eixo Y em 1D | R04 | erro | eixo Y no parâmetro 1D 'Teste_X' |
| física sem parâmetro | R05 | aviso | física escreve no parâmetro 999, que não existe |
| laço de física | C01 | erro | laço: a física escreve em 'Teste_X', que move 'Cabelo' (transform.t.x), ancestral do próprio nó de física |
| NaN | V01 | erro | transform.trans[0] não é número finito |
| eixo repetido | V02 | erro | pontos do eixo 0 [0, 0, 1]: precisam ir de 0 a 1 em ordem, sem repetir |
| min ≥ max | V03 | erro | eixo 0: min 1 ≥ max 1 |
| grade errada | V04 | erro | grade de valores não é 3×1 como os pontos de eixo |
| deformação errada | V05 | erro | deformação com [3] vértices; a malha tem 4 |
| opacidade | V06 | aviso | opacity = 1.7 fora de 0..1 |
| escala 0 | V06 | aviso | escala 0: o nó some |
| alvo desconhecido | V07 | aviso | alvo 'transform.q.z' desconhecido para nó Part |
| malha | V08 | erro | malha inválida: ['indice_fora'] |
| textura fora | T01 | erro | textura 50 não existe (há 12) |
| sem textura | T02 | aviso | parte sem textura de cor: fica invisível |
| textura órfã | T03 | aviso | ninguém usa (100 bytes à toa) |
| textura ilegível | T04 | erro | ilegível, vazia ou de codificação desconhecida (desconhecida(9)) |
| textura enorme | T04 | aviso | 20000×64 passa de 16384 px; placas comuns não carregam |
| UV fora | T05 | aviso | UV fora de 0..1 |

## Falta (para a etapa real)

- Ligar ao editor: validar antes de salvar (erro pergunta) e ao abrir (relatório antes do SDK).
- Correções automáticas seguras (apagar ligação órfã, ordenar pontos de eixo) com desfazer.
- Rodar contra modelos reais de artistas (P17/P18) além dos modelos da Q01.

Testes: `tests/foundation/test_h03_estrutura.py` (6). CI: passo "H03 (rascunho)" na fundação.
