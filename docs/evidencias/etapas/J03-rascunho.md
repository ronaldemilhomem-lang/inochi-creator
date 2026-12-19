# J03 — Exportar PSD (rascunho)

- Data: 19/12/2026. Branch `claude/project-thread-477o7t`. **A J03 continua `pendente`** no plano
  (depende da P17, da P20 e do G0).
- Critério: PhotoshopAPI e alternativas comparadas; camadas, nomes, posições; arte sem rig.
- Base (E01 e P17):
  - grava com o **ag-psd 34.2.6**, a candidata da P20;
  - o **PhotoshopAPI** ficou como alternativa. Na P17 ele gravou em ZIP, que derruba o leitor do
    editor (psd-d sem o patch), e deslocou a camada base em (-1, -1). Por isso não foi usado aqui;
  - o PSD é **só a arte**: não leva malha, parâmetros nem física.

## Lacunas (`docs/j03/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| **O editor não exporta PSD.** O menu Exportar só tem Puppet, Imagem (a cena composta) e Vídeo | alta |
| **A textura do .inx está multiplicada pelo alfa.** A importação faz `inTexPremultiply` e o SDK grava a textura assim. Quem exporta direto leva bordas escuras para o PSD | alta |
| **A posição da importação é relativa ao centro do documento.** A exportação precisa da conta inversa e de um documento onde caibam todas as partes | média |
| **Nomes com caractere nulo.** A importação copia o nome como o psd-d entrega, e ele só tira um nulo do fim. A Midori tem 29 partes com 1 a 4 nulos no nome | baixa |

## O que foi feito (`tools/j03_psd.py` e `tools/j03/psd.cjs`)

- **Uma camada por Part**, de baixo para cima na ordem em que o Inochi2D desenha: o zSort somado
  com o dos pais, e o maior fica atrás.
- **Pixels:**
  - só o pedaço da textura que a parte usa (a caixa das UVs). Em modelos com atlas, o que fica fora
    dos triângulos da malha é apagado, para não levar pedaço da vizinha;
  - a cor volta ao normal com a mesma conta do SDK (`inTexUnPremuliply`);
  - no tamanho original da arte. Escala ou rotação do nó, e malha que estica a arte, viram aviso:
    reamostrar estragaria a arte.
- **Posição:** pela malha (vértices contra UVs, mínimos quadrados) mais as translações dos pais. O
  documento é a caixa de todas as camadas, começando em (0, 0).
- **Nome** em Unicode, sem os caracteres nulos (com aviso), **opacidade** e **visibilidade** (a parte e todos os pais ligados).
- Fica de fora, com aviso: MeshGroup, máscaras, modos de mistura além do Normal.
- **Limite:** até 30.000 px por lado. Acima disso, recusa com o motivo; o PSB fica para depois.

## Conferência

**Sem Node** (passo "J03 (rascunho) - regras" na fundação):
- o modelo de teste da Q01 com o que a J03 precisa levar: nome com acento, travessão, ideograma e
  emoji; nome de 300 letras; parte meio transparente; zSort fora da ordem da árvore; grupo
  desligado; pai deslocado; parte com escala 2 (aviso);
- atlas: duas partes na mesma textura, uma com malha triangular. Nenhum pixel da vizinha passa;
- a recusa acima do limite.

**Com o ag-psd e o psd-d de verdade** (passo no job da P17, Linux e Windows):
- grava o PSD com o ag-psd;
- relê com o ag-psd **e com o leitor do editor** (psd-d do BASE.lock, sem patch: o ag-psd grava
  em RLE, que ele lê);
- compara tamanho do documento, nomes, posição, tamanho, opacidade, visibilidade e o sha256 dos
  pixels de cada camada.

Números daqui (Linux, modelo de teste):

| | Resultado |
|---|---|
| Camadas | 8, documento 219x391 |
| ag-psd relê | tudo igual, pixels idênticos |
| psd-d (editor) relê | tudo igual, pixels idênticos |
| Volta inteira (PSD -> editor -> .inx) | diferença máxima de **1** em 3.480 de 115.712 bytes, só nas bordas semitransparentes (arredondamento da conta do SDK) |

**Modelos reais** (example-models fixado da A06), no CI, iguais em Linux e Windows:

| | Aka | Midori |
|---|---|---|
| Camadas | 76 | 81 |
| Documento | 2706x5001 | 2670x4631 |
| PSD | 13,3 MB | 14,3 MB |
| Avisos | 33 (mistura Multiply vira Normal, máscaras) | 52 (também MeshGroup e nomes com nulo) |
| ag-psd e psd-d releem | tudo igual, pixels idênticos | tudo igual depois de limpar os nomes |
| Volta inteira ao editor | diferença máxima de 1 (4,4% dos bytes) | diferença máxima de 1 (5,6% dos bytes) |
| Textura fora do pré-multiplicado | nenhuma | nenhuma |

- A Aka usa TGA com RLE (tipo 10), lido pelo Pillow.
- **Achado:** na 1ª rodada, os 29 nomes da Midori com nulos no fim não voltaram iguais: o ag-psd e
  o psd-d tiram um nulo ao reler. A exportação agora limpa os nulos e avisa.
- Tempo do passo (gravar e reler os três modelos, mais compilar o leitor): cerca de 1,5 min no Linux
  e 3,5 min no Windows.

## O que ainda falta (quando a J03 começar de verdade)

- O item de menu e a janela no editor (D), com a fila da J01.
- Decidir se o aviso de escala vira "aplicar a escala" opcional.
- PSB para documentos acima de 30.000 px.
- Grupos do PSD a partir dos nós (hoje sai plano, uma camada por parte).
