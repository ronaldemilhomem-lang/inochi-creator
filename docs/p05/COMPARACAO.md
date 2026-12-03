# P05 — deformações, pesos e propostas geométricas

Preparação independente; **nenhuma biblioteca selecionada para produção**.
A06/P01 continuam predecessoras no grafo. O núcleo D, BASE.lock, SDK, formatos e
runtime do editor não mudam. Sem renderizadores, solvers ou motores duplicados no produto.

## O que é comparável

| Variante | Geração de pesos | Avaliação | Precisão e limites |
|---|---|---|---|
| `sdk-offsets` | Nenhuma; a referência escalar fornece offsets de uma pose com pesos explícitos | `Deformation * alpha`, aplicação a `MeshData`, JSON e recarga reais do SDK | float32; representa offsets, não um sistema de ossos/pesos |
| `libigl-manual` | Matriz explícita do corpus | `igl::lbs_matrix`, multiplicação e mistura da pose | float64; mesma fórmula da referência escalar |
| `libigl-idw4` | Referência C++ de distância inversa ao quadrado, quatro influências e renormalização | A mesma LBS do libigl | Não é um gerador de pesos do libigl; pode influenciar outra ilha |
| `libigl-harmonic` | `igl::harmonic(V,F,b,bc,1,W)` com âncoras Dirichlet | A mesma LBS do libigl | Não é BBW; não limita a quatro influências e pode produzir pesos negativos em outras malhas |

Pesos brutos harmonic são medidos sem clamp/truncamento. Cada componente deve ter
uma âncora antes do solver. O verificador independente calcula soma, mínimo,
influências, erro nas âncoras e residual cotangente. IDW usa desempate pelo índice
do handle, preserva o peso unitário na âncora e não atravessa por topologia: a
influência entre ilhas é uma limitação medida, não omitida.

Também se gera uma proposta de suavização uniforme: adjacência do libigl, oito
iterações Jacobi de fator 0,5, com handles fixos nas posições da pose. Essa pequena
iteração pertence ao laboratório; não se atribui a ela garantia de desfazer inversões.
Um verificador separado só aceita redução estrita de faces ruins, sem aumento de
inversões, colapsos ou alongamento máximo, sem mover âncoras e com deslocamento
máximo de 0,5 unidade do corpus. Caso contrário, a decisão é conservar a pose original.
Isso exercita uma decisão numérica/rollback em dados de teste, sem implementar prévia
visual, undo ou diagnóstico de interface de D03/H05.

## Fontes e dependências

- SDK inochi2d 0.8.7, `e2235f6f29688d4013a0eec116a37ec8af8f1fb5`, BSD-2-Clause,
  e exatamente os dez pacotes/três patches já registrados em BASE.lock. Módulos
  `core/nodes/defstack.d` e `core/meshdata.d` conferidos por SHA-256, sem cópia de motor.
- [libigl v2.6.0](https://github.com/libigl/libigl/tree/40e7900ccbd767f1f360e0eb10f0f1a6432e0993),
  commit `40e7900ccbd767f1f360e0eb10f0f1a6432e0993`, árvore
  `1aa830097bb703a0821fc70d0d6d9e2c82ef5c5c`. Entradas LBS/harmonic/adjacency
  no núcleo MPL-2.0. Headers somente; não executamos o CMake do libigl, nem
  incluímos viewer, OpenGL, CGAL ou os namespaces copyleft/restricted.
- [Eigen 3.4.0 oficial](https://gitlab.com/libeigen/eigen/-/tree/3147391d946bb4b6c68edd901f2add6ac1f31f8c),
  commit `3147391d946bb4b6c68edd901f2add6ac1f31f8c`, árvore
  `228ffa5204a0035e58a3e57798dcf23eda0134f2`. Dependência de headers do libigl;
  não é outro motor. `EIGEN_MPL2_ONLY` e `EIGEN_DONT_PARALLELIZE` explícitos,
  sem BLAS/LAPACK/MKL externo. A receita dessa versão do libigl também pede Eigen 3.4.0.

O catálogo fixa commits, árvores/subárvores, headers de entrada e todos os arquivos
de licença pertinentes à proveniência. Licenças GPL/LGPL presentes no repositório
completo são preservadas no cache; sua presença não significa que os módulos
correspondentes foram ligados. O compilador produz o inventário dos headers de fato
incluídos, com hashes. Antes de distribuição deve haver revisão desse conjunto e
avisos/fontes MPL acessíveis, incluindo modificações se houver; não se aprova uma
licença de todo o repositório apenas pelo nome da licença do núcleo. Não há binário
externo distribuído nem dependência nova no inventário/SBOM do aplicativo.

C++17, runtime padrão e CMake já fazem parte da toolchain de pesquisa. No Windows
o host usa CRT estático. Nenhuma alocação ou exceção atravessa processos. A ABI C da
P03 continua sendo a referência para eventual integração futura em processo.

## Referências já catalogadas na P02

| Referência | Revisão | Uso neste incremento |
|---|---|---|
| Rigby2D | `f8878d11bbf5cff1cb38b4ec3c030d57e8e0ff49` | Comparação estrutural já registrada na P02; não executado nem copiado |
| OpenBone UXCentury | `4f9cd63270c9962bb6f1b10992d1afc8b84cca0a` | Renormalização/pesos catalogados na P02; comparação executável pendente |
| nijilive | `0d9589a0e53343f158925adfbd5218d5014aaee0` | Grade/curva já mapeadas na P02; não incorporar outro runtime/renderizador |
| OpenToonz Plastic | `7dc554613a3a2254128cc854c61d0db152143743` | Deformador já mapeado na P02; isolamento real ainda exige seus tipos/dependências |

Os critérios R06/R08 inteiros ainda incluem comparação visual/poses representativas,
interação e referências acima. BBW/ARAP, ossos/FK/IK, bake e Session não foram
validados aqui. P06/D03/D06/H05 mantêm as predecessoras reais.

## Políticas optativas por componente (incremento seguinte)

A A06 foi concluída na branch de referência em
`952a5589174125fd7998c32b2c593fe20d38cd07`, incorporada sem modificar sua branch.
P05 passa a `em_andamento`; todas as dependências e critérios são preservados.
As quatro variantes anteriores continuam executadas sobre as mesmas onze fixtures.

- `libigl-idw4-component`: usa o mesmo IDW4, mas somente com handles na componente
  conectada do vértice. Componentes incluem vértices isolados; se não houver
  âncora local, a operação é recusada. Não se toma um osso de outra ilha como fallback.
- `libigl-harmonic4-component`: calcula harmonic bruto, mantém os quatro maiores
  pesos locais (desempate por índice) e renormaliza. Pesos materialmente negativos,
  não finitos ou sem influência são recusados. Resíduos negativos até 1e-9 são
  zerados com contagem explícita; a matriz bruta continua registrada.

A segunda política não produz a solução harmônica original. São medidos massa
positiva removida, resíduos negativos numéricos, desvio de pesos/pose e residual
cotangente depois da projeção. Não há aprovação para aplicação automática. O
mesmo protocolo textual continua válido: os dois modos são novos argumentos do
host, sem mudar a forma da mensagem nem as quatro operações anteriores.

Para cada resultado novo válido, **as coordenadas calculadas pelo C++** tornam-se
offsets em uma chamada ao host D existente. Alpha=1 evita misturar duas vezes a
pose que já foi interpolada. O SDK conserva UVs/índices e a origem de teste (3,-2),
serializa/recarrega `MeshData` e `Deformation`; as coordenadas devem concordar em
até 2e-5 unidade. São vinte idas e voltas por campanha. Isso valida esse caminho
CPU de offsets, não a animação exportada, render ou reprodução no Session.

## Medições e interpretação

Onze fixtures próprias incluem identidade, movimento rígido, meia pose, dobra,
reflexão, colapso, ilhas, componente sem âncora, cinco handles e grade 17×17.
Na primeira campanha foram quatro variantes. Com as duas políticas, são seis:
66 combinações, uma execução de aquecimento descartada e sete amostras por
combinação. Três recusas por componente sem âncora são esperadas e precisam
ter diagnóstico e saída vazia; não são deformações aprovadas.

Área assinada/absoluta, colapsos, inversões, alongamento e desvios são calculados
independentemente. Reflexão/colapso pedidos pelo corpus são achados de qualidade
esperados; não são automaticamente bugs dos solvers. Não há captura de arte para
qualificar erro visual. Os tempos separam preparação, avaliação, suavização, JSON
e processo; o SDK não calcula pesos e seu JSON não entra na mesma fase do C++.
Os tempos são exploratórios, sem vencedor de velocidade ou aprovação P19/Q12.
