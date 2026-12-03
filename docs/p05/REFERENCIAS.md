# P05 — funções originais de pesos, Rigby2D e OpenBone

Escopo: comparação executável prevista em R08, mantendo o laboratório D/C++ anterior.
Não integra editores, seus formatos, renderizadores ou runtimes ao aplicativo.

| Referência | Revisão já catalogada na P02 | Funções executadas | Licença |
|---|---|---|---|
| Rigby2D | `f8878d11bbf5cff1cb38b4ec3c030d57e8e0ff49` | `autoWeights`, `normalizeWeights`, `paintWeights` de `src/core/meshgeom.js` | MIT OR Apache-2.0 |
| OpenBone (UXCentury) | `4f9cd63270c9962bb6f1b10992d1afc8b84cca0a` | `renormalizeAround`, `setInfluence`, `restoreLocked` de `packages/core/src/weights.ts` | MIT |

Commits/árvores, hashes dos módulos, contexto `package.json` e licenças estão em
`referencias.json`. Git confere cache limpo e revisão antes da execução; os módulos
originais são importados sem edição, extração de função ou reescrita de lógica.
O cache fica em `build/`, sem ativos ou fontes externas incorporados ao produto.

Node **24.22.3** é somente uma ferramenta de pesquisa, com versão e SHA-256 do
executável registrados. A execução TypeScript usa o [suporte nativo de tipos
apagáveis dessa versão](https://nodejs.org/download/release/v24.22.3/docs/api/typescript.html),
sem `typescript`, `tsx`, pacotes npm ou verificação estática `tsc`. Os dois módulos
não importam dependências. O aplicativo continua em D; Node não entra em instalador,
BASE.lock ou SBOM de produção. As obrigações de avisos/autoria são preservadas no
cache/catalogação; adaptação futura exige atribuição correspondente e revisão P20.
Fonte da ferramenta: [Node v24.22.3](https://github.com/nodejs/node/tree/v24.22.3),
MIT para o núcleo e termos dos componentes incorporados no
[LICENSE dessa versão](https://github.com/nodejs/node/blob/v24.22.3/LICENSE).
Não há redistribuição do Node nesta entrega.

## Comparações distintas

1. **Geração**: `autoWeights` recebe ossos pontuais (segmentos de comprimento zero,
   suportados pelo helper), nas posições das âncoras do corpus P05. A distância tem
   queda `(d+1)^-4`, diferente do IDW anterior. Escalas 1 e 64 qualificam a influência
   das unidades. Não são duas bibliotecas nem uma convenção de coordenadas aprovada.
2. **Normalização**: a saída harmônica real da P05 é passada às duas referências,
   sem modificar o solver ou reaproveitar respostas esperadas. Rigby ordena/corta
   pesos maiores que 1e-3 e limita a quatro; OpenBone elimina os não travados abaixo
   de 1e-4 e não impõe esse limite. PD09 não tem saída harmônica: duas transferências
   ficam explicitamente sem origem, em vez de inventar pesos.
3. **Edição**: dezessete casos próprios, calculados à mão, verificam limiares,
   ausência de influência, preservação de ordem, pintura, travas e recuperação dos
   pesos originais. Resultado esperado caracteriza o código da revisão, não aprova
   seu comportamento para o futuro editor.

O fallback do Rigby pode escolher o primeiro osso quando uma lista não vazia perde
todos os pesos. O OpenBone mantém ausência de influência quando a tabela fica vazia;
se restar apenas um osso travado com peso 0,4, sua política de normalização o muda
para 1. São comportamentos explícitos da referência; não se anunciam como bugs
novos do InochiVTuber. A futura política precisa tratar restrições incompatíveis,
sem aplicar a normalização cegamente ou perder a ligação dos deform keys à ordem.

São 44 combinações de malhas: 42 saídas utilizáveis e duas origens harmônicas
indisponíveis esperadas. Pesos passam pela mesma LBS C++ da P05 e as coordenadas
C++ reais passam como offsets pelo SDK/JSON, preservando a origem/UVs/índices do
teste. O limite da ida e volta é 2e-5 unidade. Isso não executa o runtime esquelético
dos editores terceiros, não aprova bake animado, rig, render ou Session.

## Protocolo e reprodução

```sh
python tools/p05_references.py check
python -m unittest discover -s tests/p05 -v
python tools/p05_deformations.py run --prepare-deps --work build/p05/campaign --repeat 7
python tools/p05_references.py run --prepare-deps --repeat 7
```

`--core-work` e `--core-report` permitem reutilizar hosts já compilados: hashes
dos binários e de todas as fontes relevantes precisam coincidir. Não recompila nem
introduz outro binding C++. Fontes/catálogo e pesos harmônicos de origem são conferidos.
Sem `--prepare-deps`, não há download implícito; toda repetição exige pasta nova.

Host `references.mjs`: JSON UTF-8 com `P05_REFS_V1`/`P05_REFS_RESULT_V1`, 1 MiB por
mensagem, até 1024 vértices/linhas e 16 influências, sete amostras (1..32), coordenadas
finitas até 1e6 e tempo de 10 s por processo. Entradas inválidas saem com 2 e mensagem
de até 512 caracteres, sem saída parcial. Timeout encerra o filho, sem retry;
interrupção não conclui a campanha. Nenhuma exceção ou memória cruza para D.

Uma chamada inicial é descartada dentro de cada processo Node; dados mutáveis são
recriados entre amostras. Tempos internos excluem importação, JSON e preparação dos
Maps; tempo de processo é separado. Gerar pesos e normalizar uma tabela são tarefas
diferentes, sem ranking de velocidade entre elas ou aprovação P19/Q12.

As respostas esperadas ficam somente no verificador Python. O processo externo não
as recebe. Casos de tabela vazia e mudança de trava podem corresponder perfeitamente
à fonte e ainda gerar achado de qualidade/incompatibilidade. Todas as aprovações de
adoção, etapa e dependência permanecem falsas; comparação visual em arte real e
restante da P05 continuam necessários antes de liberar P06.
