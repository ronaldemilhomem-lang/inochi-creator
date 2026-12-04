# Continuidade de pesos e poses na P05

Este piloto cobre a parte da R08 que trata da continuidade e das travas. O
experimento parte de quatro malhas texturizadas já verificadas na P05. A
varredura usa alças e pesos de laboratório. Os resultados são insumos para a
decisão da P05 e para implementar a edição de pesos na D06.

## Como a comparação funciona

1. Distribuir os pesos do vértice de teste entre cinco alças. Manter as três
   maiores influências e variar as duas restantes em torno de `0,13`. As duas
   alças movem em sentidos opostos. Comparar o corte local para quatro pesos,
   a normalização original do Rigby2D e a normalização original do OpenBone.
   Medir a distância entre vértices para perturbações simétricas de 0,01,
   0,0001 e 0,000001. Mesmo com empate resolvido de forma determinística,
   reclassificar os pesos toda vez pode causar um salto.
2. Usar o pincel original do Rigby2D logo abaixo e acima do ponto em que uma
   influência nova ultrapassa a quarta. Usar o `setInfluence` do OpenBone numa
   linha cheia, com duas influências travadas. Conferir separadamente o limite
   de quatro, a preservação do valor travado e o comportamento de linhas vazias.
3. Em 17 passos, reduzir explicitamente a influência anterior até zero e só
   então aumentar a substituta. Os identificadores permanecem estáveis. O
   orçamento que sobra das travas vai para as influências livres que já têm
   peso. Cada passo conserva a soma dentro de 1 ± 0,001 e até quatro valores
   positivos. Uma edição impossível deixa a linha original intacta com seu
   motivo de recusa. Um vértice sem influência fica pendente de vínculo explícito
   e a linha zerada fica fora da avaliação LBS.
4. Fixar os pesos IDW por componente e avaliar um parâmetro linear no mesmo
   Puppet de 0 a 1 e de volta a 0. São 65 amostras para cada uma das quatro partes.
   Comparar com a referência escalar e exigir posições iguais na ida e na volta.
   Contar inversões e colapsos também nas amostras intermediárias. Uma
   trajetória contínua pode atravessar uma pose com triângulo invertido.
5. Conferir 24 capturas de poses representativas contra a referência e a recarga
   INP. A tolerância de coordenadas do SDK é 2e-5 unidade normalizada. A
   comparação de imagens usa o M13 da A06. A diferença entre imagens de
   pesos diferentes é uma medição. A distância de cada vértice é necessária
   para diagnosticar saltos localizados.

A regra de edição fica no código de pesquisa `tools/p05_weight_edits.py`.
Ela recusa mexer numa trava, ocupar uma quinta vaga, exceder o peso restante
das travas e retirar peso quando ele não tem para onde ir. A política trata
a topologia por meio dos pesos iniciais IDW por componente. A escolha de uma
nova alça nesta comparação é explícita e local à mesma componente.

## Fontes fixadas

O piloto reaproveita o host C++ da P05 e a referência escalar, o host visual
do SDK 0.8.7 de `BASE.lock` e os módulos originais Rigby2D/OpenBone. Revisões,
hashes, licenças e pacote de contexto dos módulos estão em
[referencias.json](referencias.json) e [candidatos.json](candidatos.json).
Node 24.22.3 executa esses módulos exclusivamente no laboratório. Libigl e
Eigen conservam as revisões do binário conferido. A P20 mantém a decisão sobre
dependências de produto.

Design e rigging de Aka e Midori por **seagetch**.
[Modelos na revisão cd95dd0](https://github.com/Inochi2D/example-models/tree/cd95dd00ddff63b1f7d2b84a19914c3c70d05945).
[Licença CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/).
A prancha reúne partes isoladas renderizadas com pesos e poses de teste, material
neutro e recorte pelo viewport. Os arquivos originais são verificados pelo
SHA-256 antes e depois. Código próprio sob BSD-2-Clause.

## Reprodução

```sh
python -m unittest discover -s tests/p05 -v
python tools/p05_deformations.py run --prepare-deps --repeat 7
python tools/p05_references.py run --prepare-deps --repeat 7
python tools/p05_visual.py run --prepare-deps
python tools/p05_continuity.py
```

No Windows de CI, preparar o ambiente com `windows_environment.ps1` e usar
`--mesa` na etapa visual. A continuidade usa o binário visual e o Mesa já
preparados, além dos caches e modelos conferidos. `--core-report`,
`--native-host`, `--visual-work`, `--visual-report` e `--reference-cache`
permitem reusar a campanha com hashes correspondentes. Cada execução usa
uma pasta de saída nova.

O protocolo visual aceita o campo opcional `sample_alphas`. Ele limita cada
caso a 65 amostras, cada requisição a 32.768 posições amostradas e cada alpha
ao intervalo de 0 a 1. Essa opção usa o mesmo binding em todos os passos e
restaura o valor solicitado para as capturas. Os timeouts dos subprocessos são
10 segundos para Node, 30 para C++, 20 para os controles e 600 para a
renderização por modelo. O runner registra falha e não aprova uma execução
interrompida.

O JSON inclui pesos, deslocamentos, controles e hashes. Os valores crus
avaliados pelo SDK ficam em `host.json` no artefato do CI. A prancha tem
uma linha por parte e seis colunas, conforme a ordem registrada no JSON.
[Resultados e decisão de pesquisa](../evidencias/auditoria/R08.md).
Os testes usam OpenGL por software. FK/IK, restrições de articulação,
fidelidade no Session e integração da pintura no editor seguem nas etapas
P06 e D06. A renderização usa as partes isoladas; as máscaras, a hierarquia
original e a física do artista ficam fora da medição.
