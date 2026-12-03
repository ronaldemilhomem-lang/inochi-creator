# P05 — protocolo textual de pesquisa 1

Hosts CPU isolados, sem UI ou IPC de produto. ASCII com ponto decimal, locale C:

```text
P05_INPUT_V1 <vertices> <faces> <handles> <alpha>
<x y>                                    # N linhas
<a b c>                                  # F linhas, índices desde zero
<indice_de_ancora>                        # H valores
<a b tx c d ty>                           # H transformações 2×3, por linha
<w0 ... wH-1>                            # N linhas, pesos explícitos
<dx dy>                                  # N linhas extras, apenas no host SDK
```

O SDK recebe offsets calculados por referência escalar a partir de V/W/T para
alpha=1 e aplica a mistura pelo `Deformation` real. O host C++ recebe o modo
`manual`, `idw4`, `harmonic`, `idw4-component` ou `harmonic4-component` no argumento único. Todos conferem os pesos de
entrada, mesmo os modos que depois calculam outros pesos.

```text
P05_RESULT_V1 <N> <H> <P> <setup_ns> <evaluation_ns> <smooth_ns> <serde_ns>
<w0 ... wH-1>                            # N linhas
<x y>                                    # N vértices da pose
<x y>                                    # P vértices propostos, P=0 ou N
```

O SDK não propõe suavização (P=0). Tempo zero identifica fase não usada.
Limites: N 3..1024, F 1..4096, H 1..16; alpha 0..1; números finitos de módulo
até 1e6; mensagens até 1 MiB; diagnóstico de erro até 512 caracteres; chamada
até 10 s. Contagens têm parse inteiro sem sinal, conferido antes da alocação.
Índices, handles duplicados, faces degeneradas, pesos negativos ou soma diferente
de 1 ±0,001 são recusados. A qualidade da pose resultante é medida separadamente.

Saída 0 significa execução do protocolo, não geometria aprovada. Exceções são
contidas no host: 2 para erro conhecido, 3 para exceção C++ desconhecida, sem
resultado parcial no stdout. O orquestrador rejeita versão, contagens, bytes
restantes, truncamento, NaN/infinito e saída excessiva. O host limita a própria
leitura/emissão; o orquestrador também confere os limites.

`subprocess.run` encerra o filho no timeout; não há retry automático nem processo
descendente. Interrupção cancela a chamada e não conclui a campanha. Repetição
exige pasta nova. Os controles de erro são seguidos de uma chamada válida para
conferir recuperação do caminho de execução, sempre em processos novos; isso não
prova recuperação de um serviço persistente ou liberação de memória de produção.

Os modos com `-component` exigem âncora na própria componente conectada, inclusive
para vértices isolados. A mensagem de recusa é `component_without_anchor`. O modo
harmonic4 registra a projeção contra harmonic bruto no relatório do orquestrador;
os pesos brutos continuam na variante anterior, sem alteração da versão do wire.
Ao conferir um resultado C++ pelo SDK, a entrada D recebe os offsets das coordenadas
C++ reais e alpha=1; isso evita aplicar novamente a interpolação já realizada.
