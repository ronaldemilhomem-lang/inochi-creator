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

## Continuação — 16/12/2026: pré-verificação e casos avançados

A caracterização independente do leitor legado (branch Claude, CI 49624572050) demonstrou
quedas ao extrair ZIP e máscaras de camada, perda da visibilidade herdada e conversão de
Hue para Normal sem aviso. A rotina de importação atual também chama incNewProject()
antes de analisar o PSD. O piloto desta revisão não altera esse editor: testa uma sonda
que poderia ser chamada ANTES da troca de projeto, com preservação da entrada.

    python tools/p17/preflight.py arquivo.psd --output preflight.json
    python -m unittest discover -s tests/p17 -v
    python tools/p17/matrix_probe.py /tmp/p17-matrix

A sonda Python (sem bibliotecas de leitura PSD) examina assinaturas, cabeçalho PSD RGB8,
seções delimitadas, posição e dimensão, nomes Unicode, canais e compressões, contagem de
samples dos runs PackBits/RLE, limites acumulados, tipos de grupo e modos de mistura.
A inspeção padrão não descompacta ZIP, não escreve no arquivo de entrada e não chama psd-d. Estados:
- incompativel_legado: ZIP de camada, máscara ou canais raster fora do caminho suportado;
- revisar: perda potencial de aparência, grupos, metadados ou composição não avaliados;
- invalido: estrutura examinada inconsistente/truncada;
- fora_escopo: perfil ou orçamento excedido (por padrão: 512 MiB de arquivo, 64 M pixels
  de tela, 64 M pixels somados nas camadas, 4.096 camadas; limites do piloto, ajustáveis em
  Limits, não da futura versão do aplicativo);
- candidato_legado: nenhum dos obstáculos verificados; NÃO é garantia de segurança
  do decodificador nativo. A execução de arquivos não confiáveis ainda requer isolamento,
  limites e fuzz na Q06/J05. Metadados de recursos gerais do documento não são interpretados.

Foram aprovados 16 testes locais no Linux, incluindo truncamento em todos os prefixos do
caso RLE, 400 mutações determinísticas, uma abertura independente da fixture pelo Pillow 13.0.0,
máscara, ZIP e ZIP com predição, grupos ocultos, Hue, Unicode, nomes duplicados, posições
negativas e verificação de que a entrada não muda. [Relatório local](medicoes-preflight-linux.json).
A estrutura sintética é separada da prova de compatibilidade de bibliotecas reais.

A matriz do CI .github/workflows/p17-psd.yml usa as versões já selecionadas no PR,
gera seis PSDs do piloto plano, compara offsets/nomes/opacidades do ag-psd contra a referência
e verifica se o ZIP do PhotoshopAPI permanece identificado. Também gera dois documentos
avançados (com e sem máscara) e compara leitura e gravação do ag-psd campo a campo,
incluindo hierarquia, ordem, RGBA, posição, visibilidade, mistura e dados da máscara.
A sonda deve barrar a rota legada com máscara e pedir revisão pela perda de grupo oculto/Hue
mesmo no controle sem máscara. Diferenças e erros serão publicados no relatório do CI.

A composição renderizada com modos especiais não é validada pelo round-trip estrutural.
Nenhum código da interface foi integrado; não se aprova a escolha de biblioteca, as
obrigações de distribuição ou a P17 até fechar as evidências das bibliotecas e a decisão
sobre composição/recursos na P20/J03.

### Resultado da matriz no CI 49770286580

Windows-2022 e Ubuntu 24.04: 16/16 testes e 8/8 arquivos classificados como previsto
por sistema, sem problemas reportados. Os três PSDs RGB8 planos do ag-psd são candidatos
à rota legada; os três do PhotoshopAPI foram identificados como incompatíveis por ZIP.
O documento avançado com máscara é incompatível e o controle sem máscara exige revisão
por grupo oculto e Hue. Os dois round-trips avançados do ag-psd passaram com comparação
exata de metadados e buffers, incluindo a máscara. Não significa que o editor atual
consiga renderizar esses recursos. [Resumo baseado nos logs](medicoes-ci-49770286580.json) ·
[Execução e artefatos](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/49770286580).

### Prévia recomposta a partir das camadas

A matriz também gera sete PNGs a partir dos buffers relidos pelo ag-psd.
Nos três PSDs planos, compara alfa e RGB visível com a referência de entrada.
O quarto arquivo, `preview-normal.psd`, é um controle separado com máscara em
coordenadas do documento e grupo oculto. A matriz compara a composição antes e
depois da gravação e confere pontos conhecidos dentro e fora da máscara, no
grupo oculto e em uma camada visível. O relatório guarda os resultados em
`previews`. Os oito casos estruturais anteriores continuam na coleção `files`.

Essa prévia auxiliar usa RGBA8 e grupos isolados no modo normal. A opacidade do
grupo é aplicada após compor seus filhos. Multiplicar, Tela e Matiz seguem o modelo de composição
[W3C Compositing and Blending 1](https://www.w3.org/TR/compositing-1/).
A composição usa os canais RGB codificados e arredonda para RGBA8 por camada.
Máscaras de grupo, grupos pass-through e demais modos visíveis continuam fora do escopo.

Os dois documentos avançados passam pela composição antes e depois da gravação.
Um sétimo controle sobrepõe amostras opacas a um fundo conhecido. Seus três
pixels esperados são fixos e independentes do compositor. Testes unitários
cobrem alfa parcial, recorte, cinzas e ajuste de matiz fora da gama.
A equivalência com o Photoshop e a gestão de perfis ICC continuam em aberto.
O piloto não altera a imagem embutida no PSD nem o editor.

## Exportação verificada — P17, incremento Codex de 16/12/2026

A partir dos artefatos reais de [CI 49851287029](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/49851287029)
reavaliamos a imagem composta, em vez de confundir diferença de RGB reto em alfa baixo
com diferença visível. O RGB combinado global do PSD com transparência usa uma
cor de fundo branca na representação do ag-psd; a quantização ao remover essa
contribuição pode amplificar diferenças no RGB reto. A comparação continua exigindo
**alfa idêntico, RGB opaco idêntico e no máximo 1 nível de diferença em RGB
composto sobre preto e sobre branco** (arredondamento a 8 bits).
A comparação dos bytes RGBA das camadas é separada e continua exata.

| Gravador (versão fixada) | Prévias planas aprovadas | Alfa divergente | Maior erro de aparência |
|---|---:|---:|---:|
| ag-psd 34.2.6 | 3/3 | 0 pixels | 1/255 |
| PhotoshopAPI 0.9.1 (adaptador do piloto) | 0/3 | 2077 pixels | 255/255 |

Dados por arquivo em [medicoes-composicao-baseline.json](medicoes-composicao-baseline.json).
Os resultados medem os bytes decodificados pelo ag-psd a partir dos artefatos,
não uma afirmação de incompatibilidade geral da biblioteca PhotoshopAPI.
A nova métrica é um critério explícito do piloto e não altera M13 do projeto.
Não demonstra equivalência com Photoshop, Krita ou perfis de cor reais.

### Exportador piloto

`export_verified.py` recebe um manifesto RGB8 normalizado (width, height, layers;
ordem fundo → frente; cada camada declara blend). Valida geometria, recursos,
opacidade, RGBA e máscaras monocromáticas, recompõe a imagem, grava PSD via
ag-psd, relê camadas e composição e executa o pré-verificador estrutural.
Se a estrutura, os buffers RGBA, nomes, ordem, grupo/máscara ou a imagem
composta divergirem dos critérios, o destino não é publicado/trocado.

```sh
python tools/p17/export_verified.py manifesto.json saida.psd
# Para substituir um arquivo existente explicitamente:
python tools/p17/export_verified.py manifesto.json saida.psd --replace
python tools/p17/matrix_probe.py build/p17-results
python tools/p17/export_matrix.py build/p17-results build/p17-results/verified
```

A publicação usa pasta temporária adjacente ao destino, sincroniza o arquivo e
usa link sem sobrescrita ou substituição atômica quando solicitada. Não é
um sistema completo de recuperação de projeto nem garantia contra perda de
energia/disco (B06/Q10). O orçamento explícito do piloto soma até 16 M pixels
(tela, grupos, camadas e máscaras), profundidade 32 e 4096 camadas. Não é
um limite de produto. Recursos não testados são recusados. PSDs com grupo
oculto, Hue ou máscara podem exigir alternativa ao leitor legado; a ferramenta
não modifica psd-d, a importação nem o editor. Não utiliza imagens de artistas
sem autorização. Matriz real de sete documentos sintéticos no CI Linux/Windows;
30 testes locais, incluindo controles de falha sem sobrescrita.
A exportação verificada permanece um piloto, e a adoção de bibliotecas na P20
e a integração J03 continuam pendentes.

### Resultado da exportação verificada

[CI 49947012300](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/49947012300),
commit `d749ee9`. Os dois jobs concluíram com sucesso. **7/7 PSDs por sistema**
foram relidos com árvore, metadados e RGBA de camada exatos. Alfa e RGB opaco
da composição foram exatos nos 14 resultados. O maior erro de RGB composto
nos fundos de teste foi 1/255 em seis documentos por sistema e 0/255 no
controle de misturas. [Relatório completo por sistema](medicoes-export-49947012300.json).
Os 30 testes estruturais/unidade também passaram em ambos. Validação com
PSD reais de artistas, leitores externos, perfil ICC e integração J03 continua pendente.

### Segunda leitura da composição embutida

A matriz exige também a aprovação do campo `independent_composite` de cada
arquivo em `verified/export-report.json`. O Pillow 13 abre a imagem composta
do PSD gerado pelo ag-psd. Para esse par de versões, o RGB semitransparente
já inclui o fundo branco. Por isso apenas a referência recomposta a partir
das camadas recebe o fundo branco. Aplicá-lo novamente na leitura distorceria
as bordas.

A comparação exige dimensões corretas, alfa exato e RGB opaco exato. Tolera
um nível por canal nos pixels semitransparentes e ignora RGB invisível onde
alfa é zero. A leitura RGB sem canal alfa só passa com referência toda opaca.
Esse teste de CI cobre a composição dos sete casos sintéticos. A árvore de
camadas continua verificada pelo ag-psd. A enumeração de camadas pelo Pillow
falhou em um arquivo de limites e não é usada como prova de compatibilidade.
Abertura em aplicativos de artistas e perfis ICC permanecem pendentes.

### Canais de tamanho ímpar no PSD de limites

No arquivo `limites.psd` da execução 50106124201, o primeiro canal começa
na posição 548 do bloco lido pelo Pillow 13 e mede 23 bytes. O segundo começa
em 571. Ao enumerar camadas, o Pillow lê um byte adicional após o primeiro
canal e procura o próximo em 572. O erro de leitura aparece mais tarde.
A composição embutida usa outro caminho e continua legível.

Na matriz, `inspect(..., hash_channels=True)` percorre os canais pelos
comprimentos declarados, inclusive quando ímpares. Calcula SHA-256 dos pixels
RAW ou PackBits por trechos. O campo `raster_channels` registra quantos planos
RGBA foram comparados e quantos tinham comprimento ímpar. A comparação usa a
ordem de gravação, a geometria e os IDs dos canais, inclusive fora da tela e
em camadas ocultas ou de mesmo nome. A verificação de máscaras é descrita a seguir. O piloto
preserva o arquivo e o Pillow. A inspeção comum mantém
os hashes desligados. O resultado não garante leitura por terceiros.

### Máscaras raster simples

Na matriz de oito documentos, o comparador independente também lê o canal
-2 de máscaras de usuário RAW ou PackBits. Confere a posição, o retângulo
próprio da máscara, o fundo (0 ou 255) e o SHA-256 das amostras de cinza.
O caso `mask-offset-white` usa fundo branco e começa em x = -1. Os campos
`masks` e `mask_pixels` em `raster_channels` contam os planos e pixels
verificados separadamente dos canais RGBA. A área entra no orçamento de
pixels da inspeção com hashes.

O piloto aceita aqui o bloco simples de 20 bytes sem opções adicionais.
Máscaras de grupo, canal -3 e opções como inversão ou desativação ficam
fora desta verificação. O bloqueio de máscaras no leitor legado continua
ativo. A matriz avalia os arquivos exportados pelo piloto.

### ZIP por canal em RGB8

Com `hash_channels=True`, a inspeção decodifica também canais ZIP (2)
e ZIP com predição horizontal (3), inclusive a máscara raster simples.
Cada linha reinicia o acumulador de 8 bits. A leitura limita a saída por
bloco a 64 KiB e verifica um byte além do tamanho esperado para detectar
expansão indevida. Fluxos incompletos, corrompidos, concatenados ou com
sobras são rejeitados. A inspeção padrão apenas identifica o ZIP e mantém
o bloqueio para o leitor legado. A composição ZIP não é decodificada.

A matriz compara os hashes dos canais dos três PSDs de referência gerados
pelo PhotoshopAPI com as amostras do manifesto. Em `export-report.json`,
`zip_channels` registra os pixels e a posição separadamente. A aprovação
deste teste exige pixels e posições exatos. Os deslocamentos do gravador de referência
são registrados em `offsets` (arquivo menos manifesto) e impedem declarar
fidelidade de posição quando `placement_exact` é falso. A exportação pelo
ag-psd continua exigindo a geometria exata.

### Centros fracionários no PhotoshopAPI 0.9.1

A execução 50113960659 registrou deslocamentos na base de camadas e na camada
de limites com topo negativo. O ensaio 50163382913 isolou o problema na
passagem da posição ao construtor. Agora o adaptador define os centros após
criar a camada, preservando a fração de meio pixel em dimensões ímpares.

O teste de posição compara os retângulos gravados no PSD com os originais
em 40 casos, incluindo camadas de um pixel, coordenadas negativas e camadas
fora da tela. A matriz exige também que os três PSDs ZIP mantenham as
posições. O teste não aprova a composição embutida do PhotoshopAPI.

### Imagem incorporada pelo adaptador PhotoshopAPI

Na execução 50163715609, os três PSDs planos desse gravador tinham apenas
uma imagem RGB preta na composição. O adaptador agora gera o PSD em uma
pasta temporária, recompõe as camadas do manifesto na ordem de desenho e
grava a composição RAW em quatro planos. Os canais RGB recebem o fundo
branco previsto para o armazenamento e o quarto plano mantém o alfa.
O cabeçalho indica quatro canais e a contagem negativa de camadas sinaliza
a transparência da composição.

O adaptador compara os registros e hashes das camadas antes e depois,
relê a composição com Pillow e só então substitui o destino. O orçamento de
leitura e o bloqueio de ZIP no leitor legado continuam ativos. Na matriz,
a prévia dos dois gravadores precisa passar pela leitura do Pillow e do
ag-psd. A composição RAW pode aumentar o tamanho do arquivo. Este caminho
é restrito aos documentos RGB8 planos do piloto e não gera miniaturas.

### Leitura externa após a correção da composição

[Execução 50166291464](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50166291464)
e [relatório com hashes e diferenças](leitores-50166291464.json). O job Linux usa
uma tela virtual no Debian 13. Para repetir com os mesmos aplicativos instalados,
execute `xvfb-run -a python3 tools/p17/external_readers.py build/p17-results --gimp`
após gerar a matriz. Sem `--gimp`, o relatório indica que só houve leitura das prévias.

- GIMP 3.0.4 abriu os seis PSDs planos. Todas as 18 camadas mantiveram pixels,
  ordem, posição, dimensões, visibilidade e opacidade. Em cada arquivo de limites,
  o GIMP exibiu uma das camadas como `duplicada #1`. Esses dois casos ficam
  com `exact=false`. A verificação admite o sufixo apenas em nomes duplicados
  e exige igualdade dos demais campos. A árvore dos oito casos do exportador
  não foi avaliada no GIMP nesta execução.
- ImageMagick 7.1.1-43 Q16 leu a composição de 14 arquivos. Nos 14, a leitura
  de 16 bits por canal arredondada para 8 respeitou o limite de um nível em
  fundos preto e branco, com alfa e RGB opaco exatos. A saída direta de 8 bits
  respeitou o mesmo limite em 6 arquivos e chegou a dois níveis nos outros 8.
  O campo `passed` usa a leitura arredondada e a comparação de camadas quando
  solicitada. A métrica `direct8` continua separada para mostrar essa diferença.

A matriz usa arquivos sintéticos. Estes resultados não comprovam compatibilidade
com projetos de artistas, Photoshop ou Krita.

### Grupos e máscaras na leitura pelo GIMP 3

A verificação com `--gimp` agora cobre os 14 documentos. Nos oito arquivos
de `verified/`, o comparador percorre cada nível da árvore na ordem exibida
pelo GIMP e confere tipo, nome, visibilidade local e opacidade. Para as
camadas raster também verifica a posição, as dimensões e os bytes RGBA.
Os sufixos ` #1` em nomes duplicados entre irmãos são registrados, mantendo
`exact=false`. Não são descartadas divergências de outros atributos.

O GIMP expande a máscara à área da camada. O teste projeta os valores de
cinza originais nessa área usando a posição relativa e o fundo do PSD,
recorta a interseção e compara cada byte, além do estado de ativação.
A comparação não exige que a máscara conserve o retângulo de armazenamento
original no GIMP. Modos de mistura e a aparência da renderização pelo GIMP
não são avaliados aqui. O teste de prévias usa o ImageMagick.

### Projeção das camadas pelo GIMP 3.0.4

[Relatório da execução 50171522068](render-gimp-50171522068.json). O adaptador
captura a projeção das camadas visíveis em RGBA8. A leitura da prévia embutida
pelo ImageMagick continua separada. A comparação usa a referência do piloto,
sem assumir equivalência entre os espaços de cor dos aplicativos.

| Controle opaco | RGB de referência | RGB no GIMP | Modo importado |
|---|---|---|---|
| Multiplicação | 32, 64, 64 | 32, 64, 64 | multiply |
| Tela | 160, 192, 255 | 160, 192, 255 | screen |
| Matiz | 255, 106, 106 | 255, 133, 83 | lch-hue |

O campo `gimp_render.passed` é falso. Oito dos 14 arquivos passaram no critério
visual do piloto (alfa e RGB opaco exatos, até um nível no RGB sobre preto e
branco). Em cinco, 17 pixels ao todo tiveram diferença de um nível no alfa.
No controle de Matiz a diferença máxima foi 27 níveis no verde. O piloto usa
a operação de matiz baseada em luminância e saturação e o GIMP importou LCh.

O campo geral `passed` acompanha regressões. A verificação admite os desvios
documentados de alfa por arquivo e a cor observada neste controle LCh, além de
aceitar o resultado de referência. Uma mudança de cor nesse controle ou o
aumento dos limites de alfa exige nova análise. O resultado não autoriza
declarar fidelidade visual geral ou alterar o modo dos arquivos originais.

### Prévia específica para GIMP 3.0.4

O piloto calcula uma segunda imagem a partir do manifesto RGB8 com
`gimp_preview.compose_gimp`. A função usa componentes LCh sobre Lab D50
para Matiz, mantém a precisão de máscaras, opacidades e grupos até o fim
e só então arredonda para RGBA8. O cálculo não recebe pixels do GIMP.
O caminho padrão da exportação e os PSDs são preservados.

O comando de leitores externos com `--gimp` salva os PNGs previstos em
`gimp-previews/flat/` e `gimp-previews/verified/`. O relatório separa
`gimp_render` (referência original) de `gimp_preview` (previsão para o GIMP).
A segunda comparação é obrigatória na CI Linux. Ambas exigem alfa e RGB
opaco exatos, com erro visual máximo de 1/255 sobre preto e branco. Valores
de RGB ocultos por transparência podem diferir. A imagem prevista serve para
inspecionar a aparência de importação. Não substitui as camadas editáveis.

Esta experiência usa imagens sintéticas pequenas, sem perfis ICC personalizados.
A prévia ainda não foi integrada à interface ou validada com PSDs de artistas.

### Pico de memória da prévia GIMP

A composição usa faixas horizontais com até 65.536 pixels por grupo e
decodifica apenas os trechos visíveis de camadas e máscaras. Mantém a
precisão de ponto flutuante até o arredondamento final. O manifesto e a
imagem RGBA8 de saída continuam na memória. A profundidade dos grupos
ainda influencia o pico de memória.

[Três medições por versão](memoria-previa-1080p.json) em processos Linux
separados, com uma cena sintética de 1920 × 1080, três camadas, um grupo,
uma máscara deslocada e Matiz. A mediana do pico de memória residente do
processo foi de 1.056,1 MiB na versão anterior e 129,4 MiB com faixas
(−87,7%). O SHA-256 dos pixels foi idêntico nas seis execuções. A medição
não inclui o GIMP, a interface do editor ou o notebook do usuário.

Para repetir, execute três vezes em Linux
`OPENBLAS_NUM_THREADS=1 python tools/p17/measure_preview.py`. Para medir
a versão anterior, use o mesmo script em uma cópia com
`tools/p17/gimp_preview.py` do commit `8b7cf933`.

### Repetição da prévia em 4K

[Dados por ciclo](previa-4k-50192638192.json) e [execução da CI](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50192638192).
A cena sintética de 3840 × 2160 tem 12 camadas, três grupos aninhados e três
máscaras. Cada processo mantém o manifesto e libera a imagem entre ciclos.
Os 48 hashes dos pixels RGBA coincidiram. O tempo mede apenas a composição.
O pico inclui o processo Python, a cena e a conferência dos pixels. A variação
é a diferença de memória residente após liberar a última e a primeira prévia.

| Ambiente | Ciclos | Pico (MiB) | Mediana (s) | Variação (MiB) |
|---|---:|---:|---:|---:|
| Windows 2022 da CI | 6 | 239,17 | 4,39 | +0,29 |
| Ubuntu 24.04 da CI | 6 | 254,23 | 2,92 | −5,86 |
| Linux local | 6 | 236,66 | 2,94 | −2,87 |
| Linux local prolongado | 30 | 236,43 | 2,95 | −2,84 |

Para repetir seis ciclos, execute `python tools/p17/stress_preview.py` com
`OPENBLAS_NUM_THREADS=1` e as dependências de CI, incluindo psutil 7.2.2.
O teste verifica a repetibilidade dentro do processo. Não avalia importação
ou exportação PSD 4K, sessão prolongada no Windows, uso de memória no editor
ou desempenho do notebook. Os tempos de máquinas diferentes não isolam o
efeito do sistema operacional.

### Estabilidade da prévia 4K em 60 ciclos

[Execução 50193281506](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50193281506)
e [medições por ciclo](estabilidade-4k-50193281506.json). Para repetir, use
`python tools/p17/stress_preview.py previa.json --cycles 60` com
`OPENBLAS_NUM_THREADS=1`. A CI passou a executar 60 ciclos no Windows e
mantém seis no Ubuntu. A série local Linux com 60 ciclos usa a mesma cena.

| Ambiente | Pico residente | Tempo mediano | Variação residente | Variação privada |
|---|---:|---:|---:|---:|
| Windows 2022 da CI | 240,34 MiB | 5,62 s | −21,99 MiB | +0,21 MiB |
| Linux local | 237,45 MiB | 2,93 s | +0,04 MiB | Não medida |

A variação compara as medianas dos ciclos 7–12 e 55–60 depois de liberar
a imagem e executar a coleta de lixo. No Windows a memória privada oscilou
entre janelas, com 199,60 MiB na primeira e 199,81 MiB na última. A mediana
de handles passou de 155 para 154. A queda da memória residente isoladamente
não comprova liberação de memória privada.

As referências fracas confirmaram a liberação dos objetos de imagem e os
hashes dos pixels foram iguais nas 126 renderizações, incluindo as seis do
Ubuntu. A CI falha se retiver uma imagem ou produzir imagens diferentes na
mesma série. As medições de memória são diagnósticas. O processo mantém os
dados do ensaio e força a coleta de lixo. Não houve evidência de crescimento
privado contínuo nas janelas do Windows. Os 60 ciclos somaram cerca de 355 s
de composição. Não excluem vazamentos lentos ou nativos, nem avaliam o editor
completo durante uma transmissão.

### Exportação e reabertura em 4K

Execute `python tools/p17/roundtrip_4k.py build/p17-uhd` após instalar as
dependências do piloto. Use um diretório novo para preservar o PSD anterior.
O caso sintético de 3840 × 2160 contém 12 camadas parciais, três máscaras,
nomes repetidos, transparência, sobreposições e pixels ocultos e fora da tela.
Não há grupos neste caso. O limite de 16 milhões de pixels permanece ativo.

Na [execução 50197923751](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50197923751),
os 74 testes passaram em cada sistema. A exportação inclui a validação da
árvore e da aparência com ag-psd antes da publicação. A segunda leitura usa
o analisador de canais e o Pillow no arquivo final.

| Sistema da CI | Exportação verificada | Segunda leitura |
| --- | ---: | ---: |
| Windows 2022 | 6,116 s | 0,986 s |
| Ubuntu 24.04 | 3,081 s | 0,686 s |

Uma execução por ambiente, sem medir o notebook. Os arquivos de 1.175.814 bytes
foram idênticos na comparação local. Os 48 canais RGBA e 91.053 pixels de
máscara coincidiram com a referência. Na composição, alfa e RGB opaco foram
exatos. A diferença máxima de RGB bruto foi 2 e sobre preto e branco foi 1
em 255, inclusive na conferência local com ImageMagick Q16. O leitor antigo
continua bloqueado para as máscaras. Este ensaio valida o piloto isolado.

Nos [resultados](psd-4k-50197923751.json), os controles negativos locais
registram as divergências esperadas ao alterar separadamente na referência
o primeiro byte vermelho da camada 7 oculta, a coordenada horizontal da
camada 0 e o primeiro pixel da máscara da camada 11. Os PSDs ficaram intactos.

### Cópia com máscaras aplicadas para o leitor do Creator

A [execução 50201819542](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50201819542)
usou o psd-d 0.6.3 de BASE.lock com verificação de limites. A extração
legada prepara até quatro ponteiros RGBA e itera pelo número total de canais.
Uma quinta entrada de máscara pode acessar um ponteiro inexistente. O piloto
mantém o original fora desse caminho e gera outro PSD com as camadas separadas.
**As máscaras ficam editáveis somente no original.** A cópia multiplica o
alfa pela cobertura da máscara, com divisão inteira por 255, antes da opacidade.
Não há substituição de destino existente. A publicação requer um sistema de
arquivos que aceite links físicos.

Escopo experimental para exemplos controlados RGBA8 sem grupos, mistura
Normal, máscaras raster simples, até 64 MiB de entrada e orçamento combinado
de 16 milhões de pixels. Perfis de cor e metadados de recursos de imagem
não são preservados. Evite entradas não confiáveis. O processo separado
limita o impacto de falhas do leitor e não oferece isolamento de segurança.

Com LDC, dependências Python e ag-psd do piloto, em ambiente de compilação
x64 (MSVC no Windows), execute na raiz do repositório em um diretório de
trabalho limpo.

```sh
python tools/pinned_deps.py fetch --only psd-d
python tools/p17_legacy/build.py
python tools/p17_legacy/test_compat.py
python tools/p17/roundtrip_4k.py build/native
python tools/p17_legacy/compat.py build/native/roundtrip-4k.psd build/native/copy.psd reader.exe --apply-masks
```

Windows 2022 e Ubuntu 24.04 passaram nos quatro testes por ambiente e no
exemplo 4K com três máscaras. A sonda percorreu as 12 camadas de trás para
frente no arquivo, como o Creator, usando parseDocument e extractLayerImage.
Nomes, ordem, posições, dimensões, opacidade, visibilidade e hashes dos pixels
RGBA coincidiram com a referência da cópia. O controle de divergência simulada
impediu a publicação. Os arquivos baixados tiveram os 48 canais conferidos
localmente com uma referência separada feita com Pillow ImageChops.multiply.
O alfa e os pixels opacos da composição foram exatos, com desvio máximo de
1/255 sobre branco. As duas cópias tinham 1.173.918 bytes e SHA-256
`8e71f27f0e76ab5899606ab94c2c5a0d837edb2c08a89790fe6a1d4e484e0c83`.
A interface, a criação de texturas e a troca do projeto ativo ainda exigem
validação no editor. O piloto não altera incImportPSD.

### Primeira integração no Windows e proteção do projeto (histórico)

A integração em `source/creator/io/psd.d` mantém o caminho de leitura do
Creator para PSD RGB8 com canais RAW ou RLE. A abertura de uma cópia com as
máscaras já aplicadas usa o menu de importação PSD. Na primeira integração, o editor recusava máscaras e orientava o uso de uma
cópia. A seção de importação direta abaixo descreve a versão atual. A preparação verifica dimensões, canais, limites de leitura e linhas
RLE antes de extrair pixels. O limite acumulado é de 64 milhões de pixels
de camadas raster. Essas verificações ocorrem depois da análise inicial
pelo psd-d e não isolam falhas internas do analisador.

O editor prepara o novo modelo e suas texturas antes de perguntar se pode
substituir o projeto. Cancelar descarta o modelo preparado. A confirmação
só vale se o projeto anterior continuar ativo. Confirmar descarta mudanças
não salvas e inicia um projeto sem caminho. A proteção cobre cancelamento
e erros de preparação. Não há recuperação automática após o início da troca.

Na [execução Windows 50202991244](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50202991244),
o editor de automação com Mesa llvmpipe importou a cópia 4K nas duas opções
de estrutura de pastas. O exemplo possui 12 peças sem grupos. Em cada uma das
três tentativas recusadas (cancelamento, arquivo de quatro bytes e PSD com
máscaras), a instância do projeto, o modelo, o caminho salvo, os 13 nós
(incluindo a raiz) e as 12 texturas permaneceram ativos. A automação chama
os métodos de confirmação e cancelamento diretamente, sem cliques na janela.

### Reabertura do INX em outro processo

O [teste inicial](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50262598560)
encontrou as mesmas texturas e apenas 29,92% dos pixels da cena dentro da
tolerância. As peças recebiam suas posições depois de criadas. O importador
agora atualiza a árvore, as transformações e os limites antes de enquadrar
o modelo. Na [segunda execução](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50263711739)
os limites e o destino coincidiram, mas a câmera ainda se movia após 60
quadros na segunda sessão. O zoom estava em 0,160032 e o alvo em 0,158431.

Na [execução aprovada](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50264494822)
a automação aguardou 300 quadros em cada processo e conferiu a estabilização
sem alterar a câmera nem os critérios visuais da A06. A cópia PSD 3840 × 2160
foi importada, capturada e salva em Base.inx. Outro processo abriu esse INX,
capturou a cena e salvou em outro caminho. O arquivo Base.inx permaneceu
inalterado. As duas capturas RGBA de 917 × 689 coincidiram byte a byte e
os 12 nós com textura conservaram os mesmos pixels e referências nos dois
arquivos INX. A comparação mede a persistência do modelo após a importação,
sem afirmar fidelidade à composição do Photoshop. [Medições](editor-50264494822.json).

### Importação direta de máscaras raster no editor

Selecione o PSD original na importação do Creator. A confirmação avisa que
a máscara será incorporada ao alfa de cada peça. O PSD original continua
com as máscaras editáveis. O projeto importado mantém as peças separadas,
com as máscaras já aplicadas. O editor executa a operação em memória e
não precisa de Python, Node ou uma cópia intermediária para essa conversão.

O teste inicial de máscaras usou camadas RGB8 sem grupos ou recorte, mistura
Normal, canal de máscara raster simples -2, fundo 0 ou 255, sem opções
adicionais, compressão RAW ou RLE. O limite de 64 milhões de pixels inclui
as máscaras. A leitura verifica as opções ausentes na representação do
psd-d e separa o canal -2 antes de extrair a cor. A posição é interpretada
no espaço do documento. Fora do retângulo vale o fundo da máscara. O novo
alfa é a parte inteira de (alfa × cobertura) / 255 antes da pré-multiplicação.
A opacidade da peça continua independente. Máscaras invertidas, relativas
ou com parâmetros adicionais ficam fora deste suporte.

Na [execução Windows 50270229046](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50270229046),
a importação direta do PSD sintético 4K com três máscaras preservou o hash
da entrada. Os 12 slots de textura e a cena renderizada de 917 × 689
coincidiram com a cópia de referência. A cena também permaneceu idêntica
depois de reabrir o INX. O controle RAW usou uma máscara deslocada, fundo
preto e pixels semitransparentes. O cancelamento e a rejeição de máscara
invertida mantiveram o projeto aberto. A CI usa o conversor externo só
para produzir a referência. [Resultados](editor-50270229046.json).

### Máscaras de grupos e subgrupos (primeira versão)

Para manter a árvore do PSD, escolha preservar a estrutura de pastas.
A máscara da peça é aplicada primeiro, seguida pelas máscaras dos grupos
do mais interno ao mais externo. Cada máscara usa as coordenadas do PSD.
O editor incorpora o resultado ao alfa da textura durante a importação.
Mover uma peça depois move também o recorte aplicado. Guarde o PSD para
editar as máscaras. Sem as pastas, os descendentes de um grupo oculto
herdam a invisibilidade.

A primeira versão admitia peças em modo Normal e grupos em Normal ou
Pass Through com opacidade de 100%, sem máscaras de recorte. Mantêm-se os
limites de RGB8 e máscaras raster simples RAW/RLE. O limite de profundidade
é 64. O orçamento de 64 milhões de pixels inclui máscaras de grupos e
há um limite de 256 milhões de aplicações de máscara por pixel somadas.

Uma máscara de grupo com cobertura intermediária sobre vários pixels de
peças sobrepostas precisa ser aplicada depois da composição. Multiplicar
o alfa das peças separadamente mudaria o resultado. Ao encontrar duas
peças com alfa positivo no mesmo ponto de cobertura parcial, inclusive
em peças ocultas, a primeira versão interrompia a importação antes da troca de
projeto. A restrição não se aplica à cobertura preta ou branca.

A [execução Windows](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50272867654)
comparou uma referência sintética com três peças e dois grupos ao PSD
com máscaras aninhadas e ao INX reaberto em outro processo. Conferiu os
caminhos e as texturas, a peça externa, a visibilidade ao remover as
pastas e a recusa por sobreposição. As três capturas RGBA de 917 × 689
tiveram o mesmo [SHA-256](grupos-50272867654.json). O teste 4K separado
com doze camadas também passou.

### Composição de peças sobrepostas e opacidade parcial de grupos

O editor agora importa áreas de cobertura intermediária com várias peças.
A opacidade do grupo é combinada com sua máscara, inclusive nos níveis
aninhados. A opacidade também funciona sem máscara. Mantêm-se as restrições
de mistura Normal nas peças, Normal ou Pass Through nos grupos e ausência
de recorte. As peças permanecem separadas quando o usuário mantém as pastas.

A compensação é calculada na pose de importação. Com cobertura efetiva m,
alfa acumulado f das peças à frente e alfa da peça a, o alfa gravado é
a × m × (1 − f) / (1 − m × f). Os extremos de cobertura 0 e 1 são
tratados diretamente. A opacidade individual participa do cálculo de f.
Peças ocultas não o aumentam. A cobertura acumulada usa 16 bits em blocos
de 32 × 32 e até 64 milhões de posições simultâneas. As texturas usam
alfa de 8 bits. A conversão pode atenuar ou zerar pixels encobertos.
Mover, reordenar ou ocultar peças depois não recalcula essa compensação.
Conserve o PSD para editar a composição original.

Na [execução Windows 50276314450](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50276314450)
a cena com uma peça vermelha semitransparente sobre uma azul permaneceu
idêntica entre máscara 128/255, opacidade de grupo 128/255 e reabertura
do INX. A referência foi composta separadamente com Pillow antes de aplicar
a transparência. Na captura de 917 × 689, 638 de 631.813 pixels excederam
a tolerância de quatro níveis por canal. Todos estavam na faixa interna
de dois pixels da borda do retângulo visível. O desvio máximo foi 6/255 e
o SSIM por blocos foi 0,999993. O teste aninhado confirmou a importação
das três texturas, sem comparação visual específica desse caso sobreposto.
[Resultados e hashes](sobreposicao-50276314450.json).

### Opacidade dinâmica durante o movimento

Selecione a opção de preservar pastas na importação. O editor cria um
nó Composite para um grupo de peças diretas com opacidade reduzida, desde
que nenhuma máscara ou atenuação de grupo ancestral esteja em aplicação.
O renderizador desenha as peças no quadro atual e aplica a opacidade ao
resultado. Uma máscara com um único nível positivo de cobertura e fundo
preto também pode fornecer esse fator uniforme. Os recortes binários
continuam gravados nas peças e se movem com elas.

O editor não cria superfícies de composição aninhadas. Quando a árvore
é achatada, o grupo contém subgrupos ou há atenuação externa, a compensação
estática descrita acima continua disponível. As variações espaciais das
máscaras permanecem incorporadas às texturas. A nova lógica vale para
novas importações, sem reconstruir dados de INX anteriores.

Na [execução Windows 50278935940](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/50278935940),
o editor reabriu projetos com máscara uniforme e opacidade de grupo em
128/255. A automação moveu a peça vermelha em quatro posições, ocultou-a
e restaurou a pose inicial. As seis capturas coincidiram byte a byte entre
os dois projetos. O centro azul revelado apresentou RGBA pré-multiplicado
(0, 0, 128, 128). A imagem inicial foi restaurada integralmente em ambos.
O ensaio altera a transformação no laço do editor e não testa a reprodução
de uma trilha de animação.

Na comparação estática com a referência composta previamente, 99,6975% dos
631.813 pixels ficaram na tolerância de 4/255, contra 99,899% na versão
anterior. Os 1.911 pixels fora da tolerância ficaram na faixa de dois
pixels em torno da borda do retângulo. O desvio máximo foi 17/255.
O SSIM por blocos foi 0,999953. A verificação 4K separada também passou.
[Resultados e hashes](dinamica-50278935940.json).
