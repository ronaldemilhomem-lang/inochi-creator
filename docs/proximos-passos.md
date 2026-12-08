# Sequência concreta A02–A06

| Etapa | Trabalho imediato | Evidência necessária para concluir |
|---|---|---|
| A02 | Concluída: reproduções e correções de save, erro de imagem e configuração de tracking; ver relatório | Suíte de 14 blocos D e evidências; integração gráfica/dispositivos fica nas etapas próprias. |
| A03 | Concluída: 35 commits inventariados; quatro patches de PRs e três forks avaliados no escopo documentado | CSV por commit, snapshots com hashes, ADR-001 e relatório A03; aprovação de build permanece pendente. |
| A04 | Concluída: 38 dependências fixadas por SHA sem registro DUB; original e fork compilados em Windows x64 (CI) e Linux; ADR-002 | BASE.lock schema 2, `dub.selections.json` versionado, relatório A04 e anotações do CI; combinação selecionada, não aprovada. |
| A05 | Concluída: dois builds limpos por execução; Windows idêntico bit a bit com `/Brepro` (ADR-003); `.exe` executado no runner com Mesa llvmpipe; logs integrais retidos | Relatório A05, `dados/a05/`, runs 46561867987 e 46563899349. |
| A06 | **Concluída** em 03/12/2026 (`inochivtuber/a06-baseline`); medições no perfil mínimo transferidas para a P19 e o Session para a P06: QC04 aprovado (25/25 aberturas); QC05 com 5/5 modelos; QC09 com 16/18 inválidos recusados (CI 47026621740); QC06 sem o Session: Aka 26/26 poses, Midori só com atlas 4096 e 25/26 (CI 47092714420); pacote de referência instalado e removido numa pasta com acento (CI 47146587731). Falta medir no notebook do dono; o Session ficou para a P06. Executar casos de abrir/salvar/exportar e recuperação; empacotar referência | Fixtures autorizadas, comparação de arquivos/render e pacote de referência; instalação testada. |

Q01, P01/P02 e análise de CI podem avançar sem adicionar recursos dependentes ao aplicativo. Não tratar a versão escolhida automaticamente pelo resolvedor DUB como aprovada. A escolha de runtime para ossos/física permanece em P06 antes de D04–D06.

## Próximas entregas após a P03

P03 concluída: contrato da ABI C v1, ADR-005 e piloto verificado em Windows x64 e Linux. Ela é pré-requisito de Q03 (liberada com a Q02), P06 (falta P05), P10 e P17 (faltam A06).

A06 liberada: Q01 concluída em 02/12/2026 com o perfil mínimo real (notebook Galaxy Book4 do dono, `dados/q01/perfil-minimo-galaxy-book4.json`), aceito por `tools/check_q01.py --require-ready`. O recomendado foi adiado até a P19 (ADR-006).

P04 concluída em 04/12/2026 (`inochivtuber/p04-malhas`, CI 47255058788): **vencedor CDT com pontos internos**, sobre contorno por marching squares e Clipper2 (margem e Douglas–Peucker de 1 px, em 1/1024 px). No corpus de 12 imagens, nas 157 texturas reais de Aka e Midori e em 800 execuções de fuzz, nenhum índice inválido, degenerado ou triângulo sobreposto, com sobra mediana de 2,8%. O original de contorno sobrepõe triângulos em 62 texturas reais e deixa 8 peças do olho sem cobertura; o earcut não tem pontos internos; o `Triangulate` do Clipper2 (beta) sobrepõe triângulos no fuzz. A integração fica para a C03/C04, e a aprovação das bibliotecas (MPL-2.0 do CDT, BSL-1.0 do Clipper2), para a P20.

Q01 unificada: `inochivtuber/q01-unificacao` incorpora o PR #2 (corpus procedural, ciclo no SDK, sonda OpenGL e sete casos críticos). O PR #2 pode ser fechado; a origem de cada parte está no relatório da Q01.

Trabalho liberado que não depende disso: P02, Q03, Q07 e Q08.

Q02 concluída em `inochivtuber/q02-testes`: 77 testes unitários do SDK fixado, cobertura com linha de base e 16 mutações, aprovados no CI (Linux e Windows). Ela registra 16 achados no SDK (três S1 de leitura de arquivo: `Q02-SER-MODO`, `Q02-SER-LIMITES` e `Q02-SER-TIPO`), que precisam de decisão antes da A06: corrigir no SDK ou proteger no editor. Decidido em 02/12/2026: corrigir no SDK (ADR-007). Ela libera Q03 e Q08.

1. **Dono:** perfil mínimo registrado (Q01 concluída). Já decididos em 02/12/2026: licenças propostas aprovadas, CRT estático (ADR-004 e ADR-005, item 5) e correção dos três S1 no SDK (ADR-007). Falta a identidade visual (B01).
   Feito antes da A06:
   - patches da ADR-007 aplicados e casos da Q02 convertidos em regressão (`inochivtuber/adr007-sdk`, CI 46998890926);
   - CRT estático no `.exe`, sem `VCRUNTIME140` nem `LNK4098` (`inochivtuber/crt-estatico`, CI 47002373352).
2. **Q03** (integração entre módulos, IPC e runtime) e **Q08** (sanitizers e memória), liberadas pela Q02. A Q08 pode reaproveitar a suíte da Q02 com ASan/UBSan.
3. **P02:** comparação de editores de rigging, sem copiar código não aprovado.
4. **Q07:** análise estática de D e C++, com avisos e regras do CI. O piloto já compila com `/W4 /WX` e `-Werror`.
5. **A06**, após a Q01: abrir, salvar, reabrir e exportar Aka/Midori no `.exe` reproduzível (QC04–QC06, QC09), medindo nos perfis registrados.

Decisões dos PRs #471/#423/#438 ficam ligadas a B05/B02/C04–C06. O #402 requer redesenho. Ver A03 e ADR-001.

Ordem solicitada: prosseguir com **Q08 antes da Q03**. A instrumentação, controles e evidências ficam na branch `inochivtuber/q08-memoria`; a etapa permanece em andamento até consolidar suporte real e resultados.

Q08: campanha Linux executada, bloqueio Q08-WIN-ASAN-EH-01 reproduzido sem SDK (LDC/ASan/Windows, rethrow). Continua em andamento. A orientação posterior de avançar ao próximo trabalho permite iniciar Q03, liberada por Q02/P03, preservando esse bloqueio.

Q03 iniciada em `inochivtuber/q03-integracao`: nove fluxos SDK MeshData ↔ ABI P03 ↔ serialização, com falhas e recuperação. Integrações de IPC e runtime continuam pendentes de contratos reais; o primeiro incremento não conclui a etapa.

Q07 iniciada em `inochivtuber/q07-estatica`, liberada desde A01: análise dos targets reais D, Clang/MSVC no piloto C/C++ e gate contra novos avisos. A Q04 depende de A06, ainda bloqueada por Q01; Q03/Q08 não são marcadas concluídas para avançar.

P02 concluída em `inochivtuber/p02-rigging` (CI 46928736683, 17/17 em Linux e Windows): catálogo de 17 projetos (Rigby2D, os dois OpenBone e LibreToon citados na R03/R04, além de nijigenerate/nijilive, OpenToonz, Godot e outros), conferido por `tools/p02_catalog.py`. Quatro candidatos a adaptar em pilotos (nijilive e OpenToonz na P05, Godot na P06, autorig do nijigenerate na H02); C03, R03 e R04 continuam pendentes. A branch da P02 incorpora a Q07 (merge de `inochivtuber/q07-estatica` em 9a2dc0d), depois concluída (abaixo).

Q07 concluída (CI 46961251711, Linux e Windows `aprovado_no_escopo`): corrigidos o `memcpy` com nulo e o `require` invisível ao MSVC no piloto P03, o describe do Windows sem targets (DUB 1.39 + `copyFiles` do i2d-imgui) e o hash das fontes C/C++ no Windows (`eol=lf`). Ver "Correções após o primeiro CI" em `evidencias/etapas/Q07.md`.

Q08 concluída (CI 46979389629, Linux e Windows sem falhas nem pendências): Q08-WIN-ASAN-EH-01 corrigido. O relançamento de exceção D cai com qualquer instrumentação de pilha do ASan do LDC 1.40.0 no Windows; lá o ASan roda com `--asan-stack=false`, e o estouro de pilha é verificado no Linux.

P05 concluída em 06/12/2026 (`inochivtuber/p05-deformacao`, CIs 47718090818 e 47722982403): 46 peças reais de Aka e Midori e 8 formas sintéticas, 6 tarefas, contra uma deformação de referência. Escolhas: **pesos BBW do libigl** com 4 influências, negativos zerados e renormalizados (nenhuma inversão; cumpre a R08), **ARAP do libigl** para pinos (menos inversões que Plastic e biharmônica), **algoritmo do PathDeformer do nijilive** no lugar do núcleo do Path Deform (o original inverte até em movimento rígido) e **gaiola bilinear 9×9** para transferir deformação. A mistura linear do runtime não representa rotação, nem com a referência perfeita: fica para a P06 (chaves intermediárias ou runtime estendido). Integração na D03/D06; aprovação do libigl e do Eigen (MPL-2.0) e dos avisos BSD na P20.

P06 concluída em 06/12/2026 (`inochivtuber/p06-ossos`, CI 47733955575): protótipo de ossos em D (FK, limites, CCD, e FABRIK e IK de dois ossos adaptados do Godot, MIT), medido em IK parado e ao vivo, e bake de 3 ossos nas 46 peças reais e 8 formas sintéticas, com a réplica do runtime conferida no SDK de verdade (diferença máxima de 0,0007 px). Escolhas: **runtime estendido** para ossos (skinning exato, 20 µs de mediana por peça real); **bake só como exportação legada** com lista de perdas (um osso por parâmetro fica fiel; dois ossos encadeados juntos pedem grade 2D grande; três não cabem no formato do Inochi2D); **IK analítico de dois ossos** para membros; **FABRIK** para cadeias sem limite; IK com limites fica em aberto para a D05. Limites relativos à pose neutra corrigem o `clamp_angle` do Godot. Formato e runtime na D04–D06; exportação legada na C06/E04/J04.

P07 concluída em 07/12/2026 (`inochivtuber/p07-sequenciador`, CI 47913873872): painel Timeline original, tempo do Inochi2D e protótipo do sequenciador medidos no editor de verdade (build de automação), e ImSequencer do ImGuizmo compilado contra o imgui 1.88 do editor. Escolhas: **estender o painel original com o modelo do protótipo** (`tools/p07/ivt_sequenciador.d`: seleção, caixa, edição múltipla com colisão, zoom ancorado, desenho só do visível — 644 vértices contra 4,9 milhões do original com 32 trilhas de 10 minutos); **tempo em tiques inteiros** (1/705.600.000 s) com FPS racional, sem desvio em 10 minutos, contra até 0,82 s do relógio em `float` do SDK; exportação para o formato original arredondando ao quadro e listando perdas. ImSequencer rejeitado (versão atual exige imgui 1.90+; a compatível só tem seleção única e quadros inteiros). Correções para a G01 e o runtime: `fps()` truncado, `speed(bool)`, janela "Editar" que volta a 60 FPS e a chave `"timestep"` gravada em dobro.

P08 concluída em 07/12/2026 (`inochivtuber/p08-curvas`, CI 47947155604): interpolação do Inochi2D medida no SDK de verdade (89.400 amostras do `AnimationLane.get`, iguais bit a bit à réplica em D), protótipo de curvas em D medido sem interface e dentro do editor, e ImCurveEdit e ImPlot compilados contra o imgui 1.88 do editor. Escolhas: **curva nova** (`tools/p08/ivt_curvas.d`) com interpolação por trecho (constante, linear, Bézier resolvido no tempo) e **alças limitadas** por padrão (nunca passam das chaves vizinhas; automática, alinhada e livre também); **animações antigas abrem convertidas sem perda** nos 5 modos, inclusive o Bezier com tensão que satura e o Stepped que, com "travar no FPS", troca um quadro depois; gravação no formato antigo exata para Linear e constante em quadros e, no resto, uma chave por quadro com a perda listada; **editor gráfico próprio** (seleção, caixa, arraste preso ao quadro que para na vizinha, alças, zoom nos dois eixos, desfazer por curva; 190 mil vértices contra 23 milhões da Timeline em 32 curvas de 36.000 chaves). ImCurveEdit rejeitado (zoom só no valor, sem alças, Bézier não desenhado, seleção global, perde o primeiro movimento do arraste) e ImPlot rejeitado para edição (sem seleção, alças nem desfazer, e preso ao v0.16 de 2023). Achados para a G03, o runtime e a B05: o "Bezier" original é um Hermite de tensão (linear com 0,5); o Cubic ignora o espaçamento das chaves; o `get` procura a chave do começo (6,8 µs por amostra com 36.000 chaves); pôr e tirar chave e trocar a interpolação não entram no desfazer.
