# InochiVTuber — fundação

Referência: **InochiVTuber-Plano-Mestre-Revisao-3.docx**, 30/11/2026, 18 páginas. A arquitetura do aplicativo continua sendo a do upstream enquanto a fundação é validada.

- [Auditoria A01](evidencias/etapas/A01.md): revisão exata, arquitetura, formatos e pontos de integração.
- [Investigação A02](evidencias/etapas/A02.md): regressões de save, imagem e configuração de tracking corrigidas; limites de integração explícitos.
- [Revisão A03](evidencias/etapas/A03.md): 35 commits inventariados, forks/PRs comparados e correções selecionadas sem reaplicação.
- [Decisão da base candidata](decisoes/ADR-001-base-candidata.md) e [registro por commit](revisao-upstream.csv): seleção para o piloto A04.
- [Fixação A04](evidencias/etapas/A04.md) e [ADR-002](decisoes/ADR-002-fixacao-dependencias.md): 38 dependências por SHA, sem registro DUB; original e fork compilados em Windows x64 e Linux; combinação selecionada, ainda não aprovada.
- [Critérios iniciais Q01](evidencias/etapas/Q01.md): ambiente, modelos e aceitação.
- [A05](evidencias/etapas/A05.md) e [ADR-003](decisoes/ADR-003-build-reprodutivel.md): dois builds limpos do mesmo commit, Windows idêntico bit a bit com `/Brepro`, `.exe` executado no runner com OpenGL por software.
- [P01](evidencias/etapas/P01.md) e [ADR-004](decisoes/ADR-004-licencas-e-ativos.md): inventário de 68 componentes, [avisos de terceiros](../THIRD-PARTY-NOTICES.txt) e [SBOM SPDX 2.3](licencas/sbom-windows-x64.spdx.json); ativos de marca do Inochi2D bloqueados para distribuição.
- [Qualidade](qualidade/README.md) e [Q01](evidencias/etapas/Q01.md): 30 casos críticos, 13 metas com método, Aka/Midori e três fixtures procedurais conferidas, 18 arquivos inválidos, ciclo no SDK fixado em 5 modelos e coletor com OpenGL; unificada com o PR #2; **concluída** em 02/12/2026 com o notebook do dono como perfil mínimo. [ADR-006](decisoes/ADR-006-perfil-recomendado-adiado.md): perfil recomendado adiado até a P19; [ADR-008](decisoes/ADR-008-perfil-recomendado-adiado-q12.md) passou o prazo para a Q12.
- Decisões do dono de 02/12/2026: [ADR-007](decisoes/ADR-007-correcoes-no-sdk.md) (três S1 da Q02 corrigidos no SDK por patches versionados, CI 46998890926) e [ADR-004](decisoes/ADR-004-licencas-e-ativos.md) atualizada (licenças FTL, Bitstream-Vera e SunPro aprovadas; CRT estático no `.exe`, aplicado e conferido no CI 47002373352).
- [P03](evidencias/etapas/P03.md), [contrato da ABI C](abi/CONTRATO.md) e [ADR-005](decisoes/ADR-005-abi-c-e-carregamento.md): módulo C++ piloto testado de ida e volta a partir do D, nos modos estático e DLL, em Windows x64 e Linux, com sanitizers e 15 mutações detectadas; carregador próprio para caminhos Unicode.
- [Próximas entregas](proximos-passos.md).
- [Q02](evidencias/etapas/Q02.md): 77 testes unitários contra o SDK fixado (geometria, parâmetros, física e serialização), 13 módulos acima da meta de cobertura da Q05, 16 mutações detectadas e 16 achados registrados; casos que derrubam o processo rodam isolados.
- [Dependências e estado das 100 etapas](dependencias.csv).
- [89 pendências e seus critérios originais](plano/auditoria.json).
- [Mapa de código](mapa-codigo.csv) e [dependências declaradas](dependencias-diretas.csv).

## Verificação local

```sh
python tools/validate_plan.py
python -m unittest discover -s tests/foundation -v
python tools/baseline_probe.py
```

Os dois primeiros comandos validam o registro e o grafo. O terceiro registra o ambiente; seu sucesso **não significa** que o aplicativo compilou. Para tentar a compilação experimental, com DUB, LDC e CMake instalados:

```sh
python tools/baseline_probe.py --build --timeout 600
```

Em Windows, carregue antes o ambiente x64 do Visual Studio 2022, incluindo `cl.exe` e `rc.exe`. A compilação upstream pode baixar dependências: o instalador offline ainda depende das etapas J06/Q14/Q17. O probe nunca aprova automaticamente a base e não executa o programa gráfico.

`BASE.lock` (schema 2) é a fonte da verdade das dependências: repositório, tag, commit, tree, papel e hashes de licença de cada pacote, mais os submódulos nativos. `selected_combination` registra o que compilou; `approved_combination` continua `null` até os itens de `approval_requires`.

## Build fixado (A04)

```sh
python tools/setup_ldc.py --destination "$TMP/ivt-ldc"     # LDC conferido por SHA-256
python tools/pinned_deps.py fetch --dub-home "$TMP/ivt-dub" # .deps/ + dub.selections.json
python tools/baseline_probe.py --build --pinned-dub-home "$TMP/ivt-dub"
```

O registro DUB não é consultado. Para alterar uma dependência, edite `BASE.lock`, rode `python tools/pinned_deps.py selections` e repita os builds; o CI recusa `dub.selections.json` divergente. No Windows, carregue antes `tools/windows_environment.ps1`. O procedimento antigo do upstream continua disponível sem garantia de reprodutibilidade.

Com LDC no PATH, `python tools/run_save_tests.py` executa 14 blocos D com corpos reais de funções e filesystem real; UI/serializador/adaptador são substitutos. `python tools/run_parser_tests.py` executa os cinco blocos do parser. O CI repete os testes em Windows e Linux. Os scripts não iniciam a interface do editor.

## Identificadores e evidências

`etapas/A01` é a auditoria de arquitetura do roteiro. `auditoria/A01` é a pendência sobre ordem e gates. São registros diferentes. Evidências e casos ficam em subpastas separadas. O status `Decidido` do documento indica política; `execution_status` só muda depois de execução e evidência.

O mapa contém âncoras e hashes do código auditado. Ao alterar um arquivo mapeado, revise os símbolos e atualize seus hashes; o CI identifica mapas desatualizados. Acrescente evidência antes de marcar uma etapa como concluída. O validador verifica existência de evidência, não substitui sua revisão humana.

O grafo explicita a dependência de H01 antes de rig, clipes e tracking. P01/P02 e Q07 ficam liberados após A01; pesquisa independente pode continuar enquanto a combinação de build é resolvida. P20 é a aprovação consolidada das dependências aplicáveis, sem dispensar os pilotos exigidos por cada função.

## CI desta entrega

O workflow `InochiVTuber - fundacao` atende PRs contra `v0_8` e a branch de trabalho. Ele verifica plano, mapa, ferramentas e parser D em Linux/Windows; o resultado é distinto de build e teste gráfico do editor. Actions são fixadas por SHA; checkout/upload usam Node 24. O compilador candidato é baixado da release oficial LDC 1.40.0 e conferido contra os hashes registrados. Python é fixado em 3.13.17, com pacotes Linux/Windows conferidos no manifesto oficial de actions/python-versions. Os testes locais iniciais rodaram em Python 3.12.14.

Um job separado permite tentar compilar o upstream original em Windows x64 pelo disparo manual com `build_application`. Ele faz um segundo checkout da revisão registrada em BASE.lock, sem a correção de A02, para distinguir original e fork. A resolução de dependências desse diagnóstico ainda é candidata. O diagnóstico integral é sob demanda para evitar repetir downloads/builds do mesmo upstream em cada alteração de documentação. O Windows runner não substitui a validação de instalação limpa, câmera ou GPU reais. As evidências são JSON/logs; não há instalador nesta entrega.

O job `repeat-build` (A05) compila duas vezes do zero e reprova se o Windows não sair idêntico. `tools/windows_smoke.ps1` executa o `.exe` com Mesa llvmpipe fixado por hash, apenas como teste. O diagnóstico Windows antigo identificou o bloqueio FreeType/cimgui, registrado em [A05](evidencias/etapas/A05.md). A causa foi o i2d-imgui sem checkout Git, que buscava submódulos no HEAD; A04 a eliminou. O job `pinned-build` compila original e fork no Windows x64, além do fork no Linux, com dependências verificadas (run 46553711135). No commit A02 `ceec86fafd1f1ed7a7f97c2359bb37aea908e6af`, passaram em Linux e Windows quatorze testes Python e dezenove blocos D isolados. A03 libera a fixação das dependências em A04; o build integral continua pendente.

- [Q08](evidencias/etapas/Q08.md): campanha de memória sobre a mesma suíte Q02, sem componente distribuído novo; concluída, com Q08-WIN-ASAN-EH-01 corrigido (ASan Windows sem instrumentação de pilha; estouro de pilha verificado no Linux).

- [Q03](evidencias/etapas/Q03.md): primeiro incremento de integração SDK/ABI/serialização, sem novas dependências; Q03 continua em andamento.

- [Q07](evidencias/etapas/Q07.md): diagnósticos D e analisadores C/C++, com controles positivos/negativos e baseline restrito de terceiros; concluída, CI aprovado no escopo em Linux e Windows.

- [P02](evidencias/etapas/P02.md) e [catálogo](p02/catalogo.json): 17 editores e runtimes de rigging, 58 classes/funções fixadas por commit e SHA-256, maturidade medida no Git e riscos; nenhum código copiado. Concluída; CI 17/17 em Linux e Windows.
- [A06](evidencias/etapas/A06.md), **concluída** em 03/12/2026: QC04 aprovado (25/25 aberturas); QC05 com os 5 modelos salvos e reabertos sem perda; QC09 com 16/18 inválidos recusados; QC06 exporta e reimporta Aka e Midori (Midori com 3 achados S3). Pacote de referência testado (uso interno). Falta a medição no notebook do dono; o Inochi Session fica para a P06.
- [P04](evidencias/etapas/P04.md), em andamento: corpus de 12 imagens e linha de base dos geradores de malha do editor (sobram sobre buracos e concavidades e sobrepõem triângulos); seguem CDT e Earcut.
