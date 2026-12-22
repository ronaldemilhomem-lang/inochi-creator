# G06 — Sincronização labial (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A G06 continua `pendente`** no plano
  (depende da G05, da H01 e da P20).
- Critério: Rhubarb e métodos alternativos testados em PT-BR; visemas editáveis.
- AN07: "visemas editáveis; sem prometer reconhecimento perfeito". A meta de 80% com três
  avaliadores e vozes reais continua no protocolo do Codex (P16).

## Os métodos (medidos na P16, `P16-tempo.md`)

| Método | Atraso | Bilabiais | Pausas | Custo por frase | Uso |
|---|---:|---:|---:|---:|---|
| Energia/formantes + bilabial (`p16_bilabial.py`) | 0 ms | 84/84 | 10/10 | ~25 ms | **padrão**, ao vivo e gravado |
| Rhubarb 1.14 fonético | −30 ms | ~42/84 | 3/10 | ~650 ms | alternativa para áudio gravado, importada com +30 ms |

## Lacuna (`docs/g06/lacunas.json`)

O editor não tem sincronização labial. A boca só se anima pondo chave no parâmetro, quadro a
quadro.

## O que o rascunho define (`tools/g06_visemas.py`)

- **Trilha de visemas** (formas A–H e X), em tiques da P07, contínua do começo ao fim.
- **Importar** a saída do Rhubarb ou do piloto, com **validação**. São recusados, com o motivo:
  - JSON quebrado (a P16 viu isso acontecer no Windows);
  - buraco ou sobreposição;
  - forma desconhecida;
  - tempo que não é número.

  A compensação do método é aplicada na entrada (Rhubarb +30 ms).
- **Edição** (cada uma é uma ação desfazível, com o histórico de memória da G02):
  - trocar a forma;
  - mover a fronteira (nenhum trecho fica menor que 10 ms);
  - dividir;
  - apagar (a vizinha ocupa o lugar);
  - deslocar a trilha inteira;
  - **fechar aqui**, que põe um A de 50 ms. É o conserto mais comum que a P16 apontou.

  Trechos vizinhos iguais se juntam. Em 2 × 300 edições sorteadas, nada ficou inválido e a
  duração não mudou. Recusa não deixa rastro, e desfazer e refazer voltam a cada estado.
- **Para os parâmetros:** visema vira `boca.abrir` e `boca.forma` (ids da G04), com
  coarticulação (até 40 ms, nunca mais que metade do trecho).
  - Regra dura: **todo fechamento (A) de 20 ms ou mais aparece fechado em pelo menos um quadro**,
    a 24, 29,97 e 60 FPS. Foram 290 fechamentos sorteados, e nenhum sumiu. Sem a regra, um "p"
    de 25 ms some entre dois quadros a 24 FPS.
  - `para_curvas` dá as mesmas trilhas como chaves lineares da G03, iguais aos valores por quadro.
- **Tocar pelo relógio mestre** (G05): `forma_em(tique)` por busca binária.

## Conferência (CI: passo "G06 (rascunho)")

`python tools/g06_visemas.py`. Testes: `tests/foundation/test_g06_visemas.py` (7).

## Fica para depois

- A meta de 80% com vozes reais e três avaliadores (protocolo do Codex; o Ruty dispensou a
  avaliação com pessoas na P16, com risco anotado — conferir aqui ou na Q19).
- Rodar o detector em D e o Rhubarb como processo externo validado, depois da P20.
- Mapear as formas para os parâmetros de um modelo com visemas próprios (H01/H02).
