# Etapa Q01 — critérios iniciais

Data: 30/11/2026. Estado: **em andamento**. Referência de planejamento: Revisão 3, pendências auditoria/Q01–Q12. Os campos ainda não medidos não são requisitos de hardware publicados.

## Ambiente observado

Diagnóstico em Linux Debian 13, x86_64; Python 3.12.14; Git 2.56.1; GCC/G++ disponíveis. LDC 1.40.0 foi obtido da release oficial e conferido com SHA-256 `0da61ed2ea96583aa0ccbeb00f8d78983b23d1e87b84a6f2098eb12059475b27`; executou `ldc2 --version` e `dub --version` (DUB 1.39.0-beta.1). Esse ambiente não substitui uma máquina Windows de referência. Não há câmera/celular/GPU de referência aprovados.

CMake 3.31.6 foi preparado em diretório temporário para o diagnóstico nativo; seu comando de versão executou. As ferramentas usadas na aprovação Windows ainda precisam ser registradas em A04/A05. Evidência do ambiente: `dados/preflight-linux.json`. Fonte do compilador e checksums: https://github.com/ldc-developers/ldc/releases/tag/v1.40.0.

CI Windows observado: Windows Server 2022 x64, runner GitHub com 4 CPUs lógicas, Python 3.13.17, LDC 1.40.0 e MSVC x64. Os 14 testes Python e os cinco blocos D passaram em Windows e Linux. Isso valida a fundação e o parser; o build completo do original falhou por dependência nativa e não foi executado graficamente. Relatório integral em A05 e JSON original em `dados/windows-application-build.json`. O runner Server 2022 não substitui os perfis Windows 10/11 de aceitação.

O probe em `tools/baseline_probe.py` gera JSON com versões, arquitetura, comandos, código de saída e estado explícito de compilação. Não captura nome da máquina, vídeo, identificadores ou credenciais. Saída de preflight com código zero significa coleta concluída.

Toolchain Windows registrada em A04 (runner windows-2022): MSVC `cl` 19.44.35230 x64, VC Tools 14.44.35207, Windows SDK 10.0.26100.0, CMake 3.31.6 e LDC 1.40.0. Original e fork compilaram com dependências fixadas, mas os executáveis não foram executados no Windows. No Linux, o executável abriu sob Xvfb/llvmpipe (`tools/smoke_linux_xvfb.sh`). Esse método serve como fumaça e não mede desempenho nem fidelidade de GPU.

Na A05, o `.exe` executou no runner Windows com Mesa llvmpipe (`tools/windows_smoke.ps1`), sem GPU, com a janela aberta após 25 s e sem crashdump. Isso não substitui as máquinas de referência acima.

Fixtures oficiais autorizadas (P01): Aka e Midori de `Inochi2D/example-models@cd95dd0`, CC BY 4.0 (design e rigging de seagetch), com SHA-256 registrados em `BASE.lock` → `test_fixtures`. O download ainda não foi conferido (A06).

Critérios acrescentados a partir de A04, a decidir antes de G0:
- Reprodutibilidade: **decidido na A05 (ADR-003)**. No Windows, dois builds limpos do mesmo commit, no mesmo caminho e runner, precisam ser idênticos bit a bit (`/Brepro`). No Linux vale a equivalência documentada enquanto o LDC 1.40 for não determinístico em ELF.
- Código de saída: o editor termina com 0 após falha fatal (A04-DBUS-01). Os testes automatizados não podem usar apenas o exit code como sinal de sucesso.
- Ambiente de teste: HOME/estado isolado por execução. A ausência de `~/.local/state` impediu o crashdump (A04-DUMP-01).

## Perfis a preencher antes da aprovação

| Campo | Mínimo | Recomendado |
|---|---|---|
| Sistema-alvo | Windows 10/11 x64 em máquina real/VM apropriada | Windows 10/11 x64 |
| CPU/RAM propostas pelo plano | 4 núcleos / 8 GB, provisório | 6 núcleos / 16 GB, provisório |
| CPU exata, GPU/driver, RAM medida, SSD e câmera | Pendente | Pendente |
| Backend, resolução, modelo e modo de captura | Pendente | Pendente |

## Fixtures

Preparar três modelos próprios ou licenciados: chibi ~30 camadas, anime ~150 e assimétrico ~400. Esses modelos ainda não foram produzidos nesta etapa. Usar Aka/Midori somente com acesso e licença conferidos. Registrar SHA, licença, resolução, camadas, vértices e parâmetros de cada fixture.

Casos de malha devem incluir transparência, partes finas, ilhas e buracos. Casos de recuperação incluem disco cheio, erro de permissão, arquivo truncado e encerramento durante save. Preservar uma cópia original somente para leitura.

## Critérios de liberação

- G0: abrir, salvar, reabrir e exportar modelos de referência em Windows, com dependências fixadas e logs; build original primeiro.
- G1: pilotos e licenças das bibliotecas aplicáveis aprovados por revisão exata.
- G2: poses simples/combinadas, FK/IK, física e runtime, com perdas legadas explícitas.
- G3: todas as funções aprovadas presentes, incluindo Lab 3D, corpo/mãos e instalador offline.
- G4: zero S1/S2, testes obrigatórios aprovados, estresse 24 h, instalação limpa, licenças e hashes.

Medir p50/p95 de operações e latência ponta a ponta. As metas provisórias do plano (FPS, RAM, CPU/GPU e qualidade visual) devem ser calibradas nas máquinas e fixtures registradas. Não aprovar por contagem de testes ou cobertura isolada.
