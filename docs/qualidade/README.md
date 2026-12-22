# Qualidade — critérios do InochiVTuber

Definidos na Q01. Os dados validáveis estão em `casos-criticos.json` e `metas.json`; `tests/foundation/test_quality_catalog.py` confere se eles batem com o grafo e a auditoria.

## Máquinas de referência

| Perfil | Estado | Valores provisórios da auditoria Q01 |
|---|---|---|
| Mínimo | **pendente**: falta a máquina real | Windows 10/11 x64, 4 núcleos, 8 GB |
| Recomendado | **pendente**: falta a máquina real | Windows 10/11 x64, 6 núcleos, 16 GB |
| CI (`windows-2022`) | registrado; **não é referência** | VM Hyper-V, 4 lógicos, 16 GB, sem GPU (`dados/q01/hardware-profile-ci-runner.json`) |

Para registrar uma máquina, execute no Windows com Python 3.9+ (só biblioteca padrão):

```
python tools\hardware_profile.py --role recomendado
```

O arquivo `hardware_profile.py` funciona sozinho, fora do repositório; sem argumentos (duplo clique), pergunta se o PC é o mínimo ou o recomendado e grava `perfil-<role>.json`. A alternativa em PowerShell gera o mesmo JSON:

```powershell
powershell -ExecutionPolicy Bypass -File tools\hardware_profile.ps1 -Output perfil-recomendado.json -Role recomendado
```

Os dois coletores só leem informações e não acessa a rede. Registra Windows, CPU, RAM, GPU com driver e VRAM, versão e renderizador do OpenGL, monitores, discos, câmeras, plano de energia e as condições de ensaio previstas (1280×720, sem captura). Não coleta nome da máquina, usuário, números de série, MAC, IPs nem IDs de dispositivo; recusa gravar se o nome da máquina ou do usuário aparecer na saída. Os requisitos publicados saem desses perfis, depois que as metas forem medidas neles.

`tools/check_q01.py` confere os registros apontados em `metas.json` → `perfis_hardware`. Não qualificam: runner de CI, Windows Server, máquina virtual, OpenGL abaixo de 3.2, renderizador por software (llvmpipe, GDI Generic etc.) ou o mesmo PC nos dois perfis. A Q01 não pode ser marcada concluída enquanto houver bloqueio. O recomendado está adiado até a Q12 ([ADR-006](../decisoes/ADR-006-perfil-recomendado-adiado.md) e [ADR-008](../decisoes/ADR-008-perfil-recomendado-adiado-q12.md)); a Q12 não conclui sem ele.

## Fixtures

| Fixture | Estado | Medição (`tools/inx_inspect.py`) |
|---|---|---|
| Aka (`example-models@cd95dd0`, CC BY 4.0, seagetch) | conferida por SHA-256 no CI | 76 camadas, 22 máscaras, 3.427 vértices, 34 parâmetros, 19 físicas |
| Midori (idem) | conferida por SHA-256 no CI | 89 camadas, 23 máscaras, 6.038 vértices, 35 parâmetros, 20 físicas |
| PSDs-fonte de Aka e Midori | conferidos por SHA-256 no CI | para P15/J03 |
| Mutantes inválidos do Aka | gerados por `tools/inx_mutants.py` | 11 arquivos, todos recusados pelo inspetor |
| Procedural chibi-30 (PR #2, BSD-2-Clause) | gerada e conferida por SHA-256 no CI | 30 camadas, 128 vértices, 68 triângulos |
| Procedural anime-150 (idem) | idem | 150 camadas, 608 vértices, 308 triângulos |
| Procedural assimetrico-400 (idem) | idem | 400 camadas, 1.608 vértices, 808 triângulos |
| Inválidas do corpus procedural | geradas por `tools/q01_fixtures.py` | 7 arquivos, todos recusados pelo inspetor (incluindo índice de malha e textura inexistente) |

Aka e Midori ficam na faixa média (76–89 camadas). As três procedurais cobrem os extremos, com transparência, partes finas, ilhas e buracos, mas são geométricas: não representam a carga de um rig artístico real nem servem para publicar requisitos de desempenho. As originais ficam somente leitura (`tools/fixtures.py --protect`); os testes trabalham em cópias.

Os cinco modelos passam por carregar, salvar em cópia e reabrir no SDK fixado (`tools/verify_q01_models.py`, OpenGL por software), com estado e pixels iguais. Isso não substitui a abertura e o salvamento no editor (A06).

## Severidade

Decidido na auditoria Q07:

| Nível | Definição | Exemplos já observados |
|---|---|---|
| S1 crítico | Corrupção, perda de dados, travamento grave, segurança | Salvar falhar e o editor fechar como se tivesse salvo (corrigido na A02) |
| S2 grave | Requisito principal quebrado sem contorno | Build não reproduzível no Windows; editor não abre em Windows limpo |
| S3 moderado | Falha com contorno ou degradação | Crashdump não gravado sem diretório de estado (A04-DUMP-01) |
| S4 leve | Cosmético | Rótulo sobreposto no painel History (A04) |

S1 e S2 bloqueiam qualquer versão anunciada como aprovada. Um teste automatizado não conta como aprovado só pelo código de saída 0: o editor sai com 0 mesmo após falha fatal (A04-DBUS-01). É preciso verificar também crashdump, log e janela.

## Casos críticos

São 31 casos (`QC01`–`QC31`) ligados aos gates G0–G4, com passos, critério e severidade para cada tipo de falha.

- O G0 cobre inicialização, build reproduzível, fixtures, abrir, salvar/reabrir, exportar para o Session, falha de gravação, arquivos inválidos e detecção de falha.
- O QC21 (G1, P03) cobre a fronteira ABI C/C++.
- O QC29 (G1, Q02) cobre os testes unitários do núcleo: suíte contra o SDK fixado, cobertura de linhas com linha de base (`cobertura.json`) e mutações.
- QC22–QC28 vieram do PR #2: topologia de malha, desfazer/refazer, física em várias taxas de quadros, OBS, PSD, GPUs de fabricantes diferentes e filas/cancelamento.

Cinco já são automatizados (QC01–QC03, QC21 e QC29) e sete estão parcialmente cobertos (QC05, QC07, QC09, QC10, QC20, QC30, QC31).

## Medição

Os percentis p50 e p95 usam o método nearest-rank. Cada medição descarta um aquecimento de 60 s ou 10% das amostras (o maior), usa pelo menos 30 medições ou 10 min contínuos (30 aberturas a frio para tempos de abertura), relógio monótono, e é repetida 3 vezes, com a mediana e o pior caso reportados. Sem amostras suficientes, o resultado é inconclusivo. A comparação visual segue a meta M13: ≥99% dos pixels com diferença ≤4/255 e SSIM ≥0,98, nas mesmas condições. Antes de mudar algo, mede-se o upstream fixado no mesmo hardware. As metas em `metas.json` ficam **provisórias** até a calibração nos perfis registrados; nenhuma aprovação vale só por contagem de testes ou por cobertura.

O QC30 (Q08/Q12) registra sanitizers calibrados, ownership e perfil de alocação/coleta. Está parcial; a campanha com achados não certifica memória segura nem aprova o orçamento da Q12. Ver [Q08](../evidencias/etapas/Q08.md).

QC31 acompanha a Q07: diagnósticos de compilador, analisadores C/C++ e controles calibrados. Avisos revisados de terceiros ficam vinculados a hashes; não há supressão genérica.
