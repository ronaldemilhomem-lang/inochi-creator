# Q06 — Fuzz de arquivos (rascunho)

- Data: 22/12/2026. Branch `claude/project-thread-477o7t`. **A Q06 continua `pendente`** no plano
  (depende da B06, em rascunho, e da P20/G0). Pedida pelo dono em 21/12 ("Próxima"); não está com
  o Codex.
- Critério: "Entradas truncadas, corrompidas e grandes com limites".
- Ferramenta: `tools/q06_fuzz.py` (testes em `tests/foundation/test_q06_fuzz.py`); achados já
  registrados em `docs/q06/conhecidos.json` (não derrubam o CI; um achado novo derruba).

## O que já existia

A A06 (QC09) abre no editor 10 mutantes da **estrutura** do `.inx` (`tools/inx_mutants.py`):
mágico, tamanhos e seções. Todos são recusados sem cair.

## Corpus da Q06

42 casos determinísticos (semente fixa) a partir da Aka:

| Grupo | Casos |
|---|---|
| Conteúdo (JSON e texturas) | vértices como texto, índice fora da malha, índices incompletos, UVs curtas, malha vazia, NaN, infinito, textura que não existe, uuid repetido, tipo de nó desconhecido, parâmetro sem eixo, ligação para nó que não existe, ligação sem valores, mínimo maior que o máximo, sem árvore de nós, JSON que é uma lista, TGA 0×0, codificação de textura desconhecida, textura de lixo |
| Grande | 20 mil nós um dentro do outro, 200 mil nós, TGA declarando 65535×65535 |
| Bytes | 8 bytes trocados no JSON, 6 trechos de 16 bytes trocados nas texturas, 6 cortes (1% a 99,9%) |

Cada caso abre num editor de automação novo (OpenGL por software), com limite de 90 s e 4 GiB.

## Resultado (CI windows-2022, commit `c74af32`)

| Resultado | Casos |
|---|---|
| Recusou (mensagem, editor segue) | 25 |
| Abriu e desenhou | 15 |
| Caiu | 0 |
| Estourou a memória | 0 (pico 762 MiB, nos 200 mil nós) |
| **Travou** | **2** |

### Achados

1. **Malha vazia trava o editor** (alta). Uma camada com a malha sem vértices nem índices: o
   editor abre o arquivo e para de andar até ser morto. Isso acontece na vida real (apagar todos
   os vértices de uma camada e salvar). Proposta: malha vazia não é desenhada nem deformada, e vira
   aviso ao abrir (V08 da H03).
2. **Vértices que não são números travam o editor** (alta). Mesmo sintoma. Proposta: validar a
   malha ao abrir e recusar com mensagem (o validador da C06/H03 já faz isso em Python).
3. **Abre sem avisar o que está errado** (média). 15 casos abriram: índices incompletos, UVs mais
   curtas que os vértices, textura que não existe, uuid repetido, tipo de nó desconhecido, ligação
   para nó que não existe, mínimo maior que o máximo, codificação de textura desconhecida, 1 byte
   trocado no JSON e os 6 trechos trocados nas texturas. Não caiu, mas o modelo fica errado em
   silêncio. A H03 já acha a maioria disso; falta chamá-la ao abrir.
4. **O que deu certo**: aninhamento de 20 mil níveis, 200 mil nós, TGA de 65535×65535 (bomba de
   descompressão), NaN e infinito e todos os cortes foram recusados em ~3 s, sem passar de 762 MiB.

## Correção dos dois travamentos (22/12/2026, PR separado, a pedido do dono)

O editor não travava de verdade: no primeiro quadro, uma deformação com tamanho diferente do da malha
lançava "Mismatched lengths" e encerrava o editor; no Windows sobrava a janela de erro esperando o OK,
que o teste viu como travamento. Agora `incCheckLoadedPuppet` confere a malha ao abrir e importar:

- `verts-texto`: recusa, com mensagem que diz a camada;
- `malha-vazia`: abre, zera as deformações que sobraram e avisa quais camadas.

O fuzz passa a exigir esses dois resultados (`corrigidos`, em `docs/q06/conhecidos.json`).

## Falta (para a etapa real)

- PSD e KRA (os leitores da P17 e do importador), imagens soltas (PNG/TGA/JPG) e `settings.json`.
- Fuzz guiado por cobertura (libFuzzer/AFL) no leitor D do SDK, em Linux, por horas.
