# Qualidade — critérios do InochiVTuber

Definidos na Q01. Os dados validáveis estão em `casos-criticos.json` e `metas.json`; `tests/foundation/test_quality_catalog.py` confere se eles batem com o grafo e a auditoria.

## Máquinas de referência

| Perfil | Estado | Valores provisórios da auditoria Q01 |
|---|---|---|
| Mínimo | **pendente**: falta a máquina real | Windows 10/11 x64, 4 núcleos, 8 GB |
| Recomendado | **pendente**: falta a máquina real | Windows 10/11 x64, 6 núcleos, 16 GB |
| CI (`windows-2022`) | registrado; **não é referência** | VM Hyper-V, 4 lógicos, 16 GB, sem GPU (`dados/q01/hardware-profile-ci-runner.json`) |

Para registrar uma máquina, execute no Windows, na raiz do repositório:

```powershell
powershell -ExecutionPolicy Bypass -File tools\hardware_profile.ps1 -Output perfil-recomendado.json -Role recomendado
```

O script só lê informações e não acessa a rede. Registra Windows, CPU, RAM, GPU com driver e VRAM, monitores, discos, câmeras e plano de energia. Não coleta nome da máquina, usuário, números de série, MAC, IPs nem IDs de dispositivo; recusa gravar se o nome da máquina ou do usuário aparecer na saída. Os requisitos publicados saem desses perfis, depois que as metas forem medidas neles.

## Fixtures

| Fixture | Estado | Medição (`tools/inx_inspect.py`) |
|---|---|---|
| Aka (`example-models@cd95dd0`, CC BY 4.0, seagetch) | conferida por SHA-256 no CI | 76 camadas, 22 máscaras, 3.427 vértices, 34 parâmetros, 19 físicas |
| Midori (idem) | conferida por SHA-256 no CI | 89 camadas, 23 máscaras, 6.038 vértices, 35 parâmetros, 20 físicas |
| PSDs-fonte de Aka e Midori | conferidos por SHA-256 no CI | para P15/J03 |
| Mutantes inválidos do Aka | gerados por `tools/inx_mutants.py` | 11 arquivos, todos recusados pelo inspetor |
| Própria "chibi" ~30 camadas | **a produzir** | — |
| Própria "anime" ~150 camadas | **a produzir** | — |
| Própria assimétrica ~400 camadas | **a produzir** | — |

Aka e Midori ficam na faixa média (76–89 camadas). As três fixtures próprias cobrem os extremos e devem incluir transparência, partes finas, ilhas e buracos. Elas exigem arte com licença do projeto, e cada uma deve registrar SHA-256, licença e a medição do inspetor. As originais ficam somente leitura (`tools/fixtures.py --protect`); os testes trabalham em cópias.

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

São 21 casos (`QC01`–`QC21`) ligados aos gates G0–G4, com passos, critério e severidade para cada tipo de falha. O G0 cobre inicialização, build reproduzível, fixtures, abrir, salvar/reabrir, exportar para o Session, falha de gravação, arquivos inválidos e detecção de falha. O QC21 (G1, P03) cobre a fronteira ABI C/C++. Quatro já são automatizados (QC01–QC03 e QC21) e quatro estão parcialmente cobertos (QC07, QC09, QC10, QC20).

## Medição

Os percentis p50 e p95 usam o método nearest-rank. Cada medição descarta um aquecimento de 30 s ou 10% das amostras, usa pelo menos 30 medições ou 10 min contínuos, e é repetida 3 vezes, com a mediana e o pior caso reportados. Antes de mudar algo, mede-se o upstream fixado no mesmo hardware. As metas em `metas.json` ficam **provisórias** até a calibração nos perfis registrados; nenhuma aprovação vale só por contagem de testes ou por cobertura.
