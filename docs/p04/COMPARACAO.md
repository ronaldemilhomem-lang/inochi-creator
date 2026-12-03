# P04 — candidatos e escopos da comparação

Preparação, sem seleção de biblioteca para produção. Fonte exata e hashes de cada
header/licença estão em `candidatos.json`; os checkouts ficam apenas em `build/`.

| Candidato | Revisão | Licença dos componentes usados | Dependências do piloto |
|---|---|---|---|
| `IncMesh` original | Creator `09e645dc1f93442a86caad2d829eb6faf1766207`, `source/creator/viewport/common/mesh.d` | BSD-2-Clause; `inCircle` derivado de poly2tri sob BSD-3-Clause | SDK e dez pacotes já fixados em BASE.lock, LDC 1.40.0; sem UI/OpenGL no host |
| [CDT](https://github.com/artem-ogre/CDT/tree/2a67cbd0493f6162534f321599689a95a7b91461) | `2a67cbd0493f6162534f321599689a95a7b91461` | MPL-2.0; predicates BSD-3-Clause; componente LLVM Apache-2.0 WITH LLVM-exception | Headers, C++17 e biblioteca/runtime padrão; Boost/visualizador/testes upstream não usados |
| [Earcut.hpp](https://github.com/mapbox/earcut.hpp/tree/2fbafada15dbe5350c606426e17111b91a964e55) | `2fbafada15dbe5350c606426e17111b91a964e55` | ISC | Um header, C++17 e biblioteca/runtime padrão |

São snapshots imutáveis, não uma alegação sobre a versão estável mais recente.
A política C07 admite essas licenças como candidatas, conforme suas obrigações.
O inventário/SBOM de produção e BASE.lock não foram alterados. Nenhuma licença foi
reinterpretada como aprovação automática de distribuição; os avisos originais ficam
nos checkouts e são conferidos por hash. Só o código próprio do host é versionado.
Os dois avisos do projeto original usam SHA-256 canônico LF, explicitado no catálogo,
para permitir checkout CRLF no Windows; nenhum outro byte é ignorado. Os headers e
licenças dos candidatos em cache continuam com SHA-256 de bytes exatos.

## Recursos existentes antes de implementar o piloto

`IncMesh.autoTriangulate` constrói uma triangulação da nuvem de pontos e a converte
em conexões. `mExport` reconstrói índices a partir das conexões. O processador de
contornos reúne vértices de diferentes contornos/escalas e chama `autoTriangulate`;
não entrega anéis/buracos como restrições a esse método. O shader pode recortar pixels
transparentes: preencher uma área transparente com geometria não é, por si só,
comprovação de defeito visual. Não se confunde essa semântica com uma triangulação
restrita ao domínio alfa.

O host original injeta 12 métodos CPU e os helpers de `MeshVertex`, sem editar seus
corpos. Os avisos de Luna Nielsen, Asahi Lina, Inochi2D e poly2tri são preservados no
arquivo gerado. Ficam fora do host os métodos de desenho e a extração alfa do `dcv`.
A limitação de índices `ushort` do exportador não foi alterada; o orçamento de 4.096
vértices do ensaio não define um novo limite de projeto.

## Comparar tarefas equivalentes

- Original e CDT no perfil de pontos recebem as mesmas coordenadas globais e são
  verificados contra o fecho convexo. Separadamente, mede-se a diferença para a forma
  pretendida, com reentrâncias, buracos e ilhas.
- CDT por contornos recebe as arestas dos anéis e usa `eraseOuterTrianglesAndHoles`.
  A ordem `AsProvided` evita trocar a ordem de inserção em relação ao original. Não
  foi habilitada a resolução de interseções nem o refinamento que insere vértices.
- Earcut recebe os anéis de cada ilha. Pontos internos são enviados como anéis de um
  único ponto (Steiner). A variante `earcut-refine` executa o pós-processamento
  `mapbox::refine` do mesmo header, sem adicionar vértices ou outra biblioteca.

O perfil de pontos recebe menos informação topológica. Seu tempo não é classificado
como vencedor/perdedor contra o perfil de contornos. Mesmo entre candidatos por
contornos, pontos colineares sem uso e diferenças de precisão devem ser considerados
antes de comparar ângulo mínimo. Os controles da pesquisa e o protocolo estão em
`PROTOCOLO.md`; os casos PM01–PM10 em `tests/p04/corpus.json`.

## Conclusões que este piloto permite

Pode registrar validade nos checks definidos, perdas de domínio, uso dos pontos,
ângulos, tempos CPU exploratórios e reprodutibilidade no mesmo ambiente. Não aprova
uma biblioteca, desempenho do editor, melhoria visual de um rig, extração de imagens,
densidade adaptativa, conversão de formato ou compatibilidade com Session.

Antes de concluir P04: liberar A06; confirmar o caminho original no editor de referência;
ampliar para contornos extraídos de imagens reais e entradas adversas; medir tempo e
qualidade com orçamento equivalente de vértices; conferir obrigações e integração D/C++;
registrar decisão sem introduzir engines redundantes. P19/Q12 continuam responsáveis
por hardware representativo e metas de desempenho.
