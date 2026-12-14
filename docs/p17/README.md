# P17 · Piloto de intercâmbio PSD

Base `33b1dff86969dde367d6c8a77c0d57258673a3b5`. O piloto avalia os itens E01/C10 do Plano Mestre para o trabalho posterior da J03. O Creator usa `psd-d` para montar peças a partir das camadas. Este experimento roda isolado e compara leitura e gravação de PSD RGB de 8 bits com dados de camada RGBA.

A referência é uma descrição gerada em Python com ordem explícita de frente para trás e pixels RGBA conhecidos. Três documentos verificam nove camadas, incluindo nomes longos, acentos, japonês, emoji, nomes repetidos, posições negativas, camadas que ultrapassam a tela, uma camada de 1 pixel, diferentes opacidades e camadas ocultas. A comparação usa a posição na pilha e examina todos os bytes RGBA de cada camada. Diferenças de cor restritas a pixels totalmente transparentes têm classificação própria. A imagem composta embutida é avaliada separadamente pelo leitor do ag-psd.

## Como repetir

Em Linux, use Python 3.12, Node.js 24 e um compilador C++14. Instale as dependências em um ambiente de teste. O PhotoshopAPI 0.9.1 é executado pelo binding Python da biblioteca nativa. O teste do PSD SDK usa o commit abaixo.

```sh
python -m pip install PhotoshopAPI==0.9.1 numpy==2.3.5 Pillow==13.0.0
npm install --prefix /tmp/p17-deps --save-exact ag-psd@34.2.6
git clone https://github.com/MolecularMatters/psd_sdk.git /tmp/p17-sdk
git -C /tmp/p17-sdk checkout bfa117317e8bb15bfc9f76bad5800da603fddd1d
bash tools/p17/build_sdk.sh /tmp/p17-sdk /tmp/p17-sdk-reader
python -m unittest discover -s tests/p17 -v
NODE_PATH=/tmp/p17-deps/node_modules python tools/p17/benchmark.py /tmp/p17-resultados --sdk /tmp/p17-sdk-reader
```

Acrescente `--gimp` para verificar a abertura das camadas no GIMP 3 com Python-Fu, em uma sessão gráfica ou em um display virtual. O diretório de saída contém os PSDs, os documentos normalizados e o relatório. Uma diferença de conteúdo é registrada como resultado experimental. Falhas de execução dos leitores selecionados fazem o comando retornar erro.

## Resultados

Linux Debian 13 x86-64, GIMP 3.0.4, Python 3.12, Node.js 24.22.3 e GCC 14.2. A matriz executou 24 leituras de camada, provenientes de seis PSDs gravados no piloto. Os três testes do comparador passaram. O [relatório](medicoes-linux.json) contém hashes e divergências por caso.

| Gravador | Leitor ag-psd | Leitor PhotoshopAPI | Leitor PSD SDK | GIMP 3 |
|---|---:|---:|---:|---:|
| ag-psd | 3/3 exatos | 3/3 exatos | 3/3 exatos | 2/3 exatos |
| PhotoshopAPI | 1/3 exato | 1/3 exato | 1/3 exato | 1/3 exato |

- O GIMP acrescentou ` #1` a um dos nomes duplicados. Os pixels, a ordem e a geometria dos arquivos do ag-psd coincidiram com a referência também no GIMP.
- Todos os leitores localizaram os mesmos deslocamentos nos PSDs do PhotoshopAPI. A camada de base mudou de `(0, 0)` para `(-1, -1)`. Em outro caso, o topo mudou de `-2` para `-3`. Os bytes RGBA de camada permaneceram exatos.
- O leitor ag-psd recuperou o alfa da composição embutida nos seus próprios três PSDs, com diferenças no RGB em pixels com alfa maior que zero. A composição dos PSDs gerados pelo PhotoshopAPI foi decodificada como preto opaco neste teste. Os resultados de camada e de composição são medidos separadamente.

## Decisão provisória

- **ag-psd 34.2.6 (MIT)** é a primeira opção para validar o intercâmbio de camadas raster. Antes de adotá-lo para exportação, é preciso fechar a política da composição embutida e decidir como integrar a dependência JavaScript. [ag-psd](https://github.com/Agamnentzar/ag-psd)
- **PhotoshopAPI 0.9.1 (BSD-3-Clause)** fica como alternativa de leitura e candidato nativo. A ligação C do projeto ainda precisa de protótipo próprio. Os deslocamentos observados na gravação e a composição embutida precisam de correção e nova medição. [PhotoshopAPI](https://github.com/EmilDohne/PhotoshopAPI)
- **PSD SDK (BSD-2-Clause)** fica como leitor independente. O código de gravação fixa opacidade em 255 e as flags em zero, e a API de criação da camada recebe um nome estreito. O piloto mediu a leitura. A análise dessas limitações do escritor vem do código, sem teste de exportação pelo SDK. [Exportador do PSD SDK](https://github.com/MolecularMatters/psd_sdk/blob/bfa117317e8bb15bfc9f76bad5800da603fddd1d/src/Psd/PsdExport.cpp#L1271)

Permanecem abertas as verificações com documentos artísticos reais e grupos, máscaras, modos de mistura e outros recursos PSD. Krita, Photoshop e Windows ficam para rodadas adicionais. Licenças e empacotamento das bibliotecas ficam para a P20.
