# H01 — Catálogo de parâmetros (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A H01 continua `pendente`** no plano
  (depende da P20 e da B06).
- Critério: IDs semânticos e convenções compatíveis.
- Decisão da auditoria ligada: R05 (os parâmetros dos modelos de rig usam nomes fixos, ligados
  ao rastreamento pela tabela da T06). Aceite: 100% dos parâmetros saem já ligados.

## Lacunas (`docs/h01/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| O parâmetro só tem uuid e nome. Não há id semântico, e ligar o rastreamento é escolher pelo nome, um a um | alta |
| O editor cria o parâmetro com um **NUL no fim do nome** (`"Param #%d\0".format(...)`, também `Mouth #n`), e o nome é gravado assim | média |

## O catálogo (`docs/h01/catalogo.json`, versão 1)

- **18 ids**: os papéis da D01, com os olhos separados (lado do personagem, como na E03).
- Cada id tem:
  - tipo: bipolar (−1..1) ou unipolar (0..1);
  - neutro (o olho aberto é 1);
  - faixa para parâmetro novo (cabeça ±30, corpo ±10, o resto normalizado);
  - nomes em pt, en e ja e o id do Live2D;
  - a fonte de rastreamento sugerida para o mapa da T06 (por exemplo, `jawOpen` → `boca.abrir`;
    `1 − eyeBlink` → olho aberto).
- **4 pares 2D**: cabeça e corpo (`Head:: Yaw-Pitch`), olhar e o "Add Mouth Shape" do editor
  (X = forma −1..1, Y = abrir 0..1).
- Regra de versão: um id nunca muda de sentido. Id novo entra numa versão nova; id que sai fica
  marcado como obsoleto.
- A G04 passou a ler o catálogo daqui, em vez de ter o seu próprio. Os nomes do catálogo ligam
  por nome exato antes dos padrões.

## Onde o id fica no modelo

Numa seção EXT do `.inp`/`.inx`, `org.inochivtuber.parametros`, guardada assim:
`{uuid: [id do eixo X, id do eixo Y]}`. O SDK carrega e regrava todo o `extData`; é assim que o
editor original guarda o espelho e os dados do Inochi Session. Por isso o id sobrevive a abrir e
salvar no editor original e a renomear o parâmetro.

Para achar o id de um parâmetro, a ordem é:
1. a seção EXT, pelo uuid;
2. o nome exato no catálogo;
3. os padrões da G04.

Se nenhum dos três achar, o parâmetro fica sem id.

| Situação | Resultado (conferido) |
|---|---|
| Parâmetro com nome sem sentido (`Param #3\0`) e id na seção | liga pelo id |
| Parâmetro renomeado | continua ligado (uuid) |
| Ligação de parâmetro apagado | sai da seção, com aviso |
| Id de catálogo mais novo | fica no arquivo, sem uso, com aviso |
| Mesmo id em dois parâmetros na seção | nenhum vale, com aviso |
| Seção ilegível | liga pelo nome, com aviso |
| Entrada só com `null` ("não é do catálogo") | o nome desse parâmetro não liga (H02) |

## Conferência (CI: passo "H01 (rascunho)")

`python tools/h01_catalogo.py`:
- o catálogo é válido: nenhum nome serve a dois ids, e os pares 2D existem;
- a G04 usa este catálogo, e a D01 não tem id fora dele;
- **todos os nomes** do catálogo (pt, en, ja e Live2D) ligam ao seu id, também com NUL no fim;
- um modelo inteiro criado com `criar` em cada convenção (pt, en, Live2D e Inochi2D) liga
  **18 de 18 ids sem aviso** (aceite do R05). O padrão de cada parâmetro criado é o neutro do
  catálogo.

Testes: `tests/foundation/test_h01_catalogo.py` (7).

## Fica para depois

- T06/I01: o mapa versionado de rastreamento usa a coluna `rastreamento` do catálogo.
- O formato dos dados do Inochi Session (`com.inochi2d.inochi-session.bindings`) para importar e
  exportar ligações.
- H02: o assistente que cria os parâmetros (com prévia e sem duplicar) usa `criar` e grava a
  seção EXT.
