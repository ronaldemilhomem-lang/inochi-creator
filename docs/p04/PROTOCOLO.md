# P04 — processos de pesquisa, protocolo 1

Os três executáveis são hosts de ensaio CPU. Não são processos auxiliares de produção,
não são ligados ao editor e não entram em instaladores. Cada chamada é um processo novo;
nenhuma memória ou exceção cruza a fronteira. A ABI de produção permanece a da P03.

Entrada ASCII, números em locale C, anéis abertos sem repetir o primeiro ponto:

```text
P04_INPUT_V1 <componentes>
<aneis> <pontos_internos>
<pontos_no_anel>
<x> <y>
...
<x_interno> <y_interno>
...
```

Repete-se o bloco por componente. O primeiro anel é externo; os seguintes são buracos.
Os pontos internos vêm depois de todos os anéis do componente. A ordem global dos
vértices é a mesma ordem de leitura. Componentes diferentes são ilhas; o corpus também
exige pontos internos usados em PM10. Não são aceitos pontos repetidos, anéis cruzados,
buracos fora do domínio, coordenadas não finitas nem área declarada diferente da área
calculada por shoelace.

Saída ASCII:

```text
P04_RESULT_V1 <vertices> <triangulos> <tempo_cpu_ns>
<x> <y>
...
<indice0> <indice1> <indice2>
...
```

Limites: 64 componentes, 128 anéis por componente, 4.096 vértices no total, 16.384
triângulos, coordenadas finitas entre -1e6 e 1e6, mensagens de até 1 MiB no
orquestrador, stderr de falha do host limitado a 512 caracteres. O protocolo é textual,
independente de `size_t` ou padding da plataforma; contagens no host C++ são validadas
como uint64 antes da conversão para uint32. O host original usa os floats do SDK (32
bits); os candidatos C++ usam double. Só as coordenadas inteiras do corpus 64×64
estão qualificadas neste incremento.

O orquestrador aplica timeout de 10 s por processo. Saída não zero, versão errada,
contagem inválida, truncamento, bytes restantes, coordenada não finita ou índice fora
do buffer deixam a campanha **incompleta**, sem seleção de dependência. O timeout
encerra o filho via `subprocess.run`; uma interrupção também encerra a chamada em curso.
Não há retry automático. Nova tentativa usa outra pasta `--work`, preservando os logs.

O host C++ contém exceções e sai com 2 para `std::exception` ou 3 para tipo desconhecido.
O host D contém `Throwable` e sai com 2. Sucesso de execução (0) não é validação da malha:
o verificador independente examina índices, área, degeneração, duplicatas, incidência
de arestas, amostras de sobreposição, máscara alfa e pontos internos obrigatórios.

Perfis:

| Variante | Entrada efetivamente usada | Domínio do verificador |
|---|---|---|
| `original-pontos` | Coordenadas globais, sem anéis/restrições | Fecho convexo e, separadamente, domínio pretendido |
| `cdt-pontos` | As mesmas coordenadas, sem restrições | Fecho convexo e domínio pretendido |
| `cdt-contornos` | Coordenadas e arestas dos anéis | Domínio com buracos e ilhas |
| `earcut-contornos` | Anéis por componente; pontos internos como anéis de um ponto (Steiner, API do Earcut) | Domínio com buracos e ilhas |
| `earcut-refine` | Mesmo Earcut, seguido de `mapbox::refine`, sem adicionar vértices | Domínio com buracos e ilhas |

O tempo interno cobre construção/triangulação/conversão do resultado e exclui a
leitura/escrita do protocolo. No original inclui o ciclo CPU `IncMesh →
autoTriangulate → export_`, inclusive seus caches CPU; não é só o núcleo matemático.
Há uma execução de aquecimento descartada e N amostras (padrão 7). O p95 amostral é
`ordenadas[ceil(0,95*N)-1]`. Tempos de processo também são registrados. São observações
exploratórias de máquinas diferentes, sem ranking de velocidade do editor, metas de
FPS, seleção de engine ou aprovação da P19/Q12.

Geometria pode ter diagonais válidas diferentes em pontos cocirculares. O hash
canônico desconsidera ordem de triângulos e winding, sem alterar os índices do host.
O raster usa centros dos 4.096 pixels e não prova ausência de todas as interseções
subpixel. Área/índices/incidência são verificações adicionais; ainda não é um
validador de malha de produção.
