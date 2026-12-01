# ADR-003 — critério de reprodutibilidade do build

Data: 30/11/2026. Estado: **adotada em A05**. Resolve o achado A04-REPRO-01.

## Contexto

Na A04, builds limpos com entradas idênticas geraram hashes diferentes no Linux e no Windows. A A05 mediu as causas:

- **Windows:** com dois builds limpos no mesmo job (run 46561867987), o par em condições padrão gerou `.exe`, `SDL2.dll` e `freetype.dll` diferentes. O par com `CL=/Brepro` e `LINK=/Brepro` gerou os três arquivos **idênticos bit a bit**. A variação vinha dos carimbos de tempo do compilador e do linker MSVC.
- **Linux (ELF):** a causa está no LDC 1.40.0. Quando um `ldc2` compila vários módulos na mesma chamada, como o DUB faz por pacote, algumas seções recebem a flag `SHF_GNU_RETAIN` de forma instável e a disposição de dados varia; o código de máquina é o mesmo. Com um módulo por chamada, a saída foi idêntica em 80 compilações. O ASLR desligado não resolve. O modo `--build-mode=singleFile` do DUB falha no `numem`, e `-disable-linker-strip-dead` mantém a diferença e aumenta o executável em 30%. Detalhes em `docs/evidencias/etapas/dados/a05/repro-linux-investigacao.json`.

## Decisão

1. O build fixado Windows (`baseline_probe.py --pinned-dub-home`) passa a acrescentar `/Brepro` a `CL` e `LINK`. Assim o PE grava um hash do conteúdo em vez do horário, sem efeito no comportamento do programa.
2. No Windows, o critério de G0 é **identidade bit a bit**: dois builds limpos do mesmo commit, no mesmo runner e caminho, precisam gerar arquivos idênticos. O job `repeat-build` reprova se houver diferença.
3. No Linux, que não é alvo de distribuição, o critério é **equivalência documentada**: entradas fixadas e verificadas, mesma toolchain, build com exit 0 e diferença restrita ao problema do LDC descrito acima. A comparação continua sendo medida pelo CI, mas não reprova.
4. `tools/ldc_determinism.py` repete a medição do compilador a cada atualização do LDC. Se a versão nova for determinística, o critério Linux passa a ser identidade.

## Alternativas descartadas

| Alternativa | Motivo |
|---|---|
| `--build-mode=singleFile` no DUB | Falhou no `numem` e exigiria alterar dependências. |
| `-disable-linker-strip-dead` | Não produziu identidade e aumentou o binário de 31 MB para 40 MB. |
| Pós-processar objetos para remover a flag R | Altera artefatos do compilador sem garantia; mascara a causa. |
| Aceitar diferença também no Windows | Desnecessário: `/Brepro` resolve no alvo de distribuição. |

## Limites

A identidade foi demonstrada entre dois builds do mesmo job. A comparação entre jobs ou runners diferentes ainda não foi demonstrada; ela depende de caminho, imagem do runner e versão do MSVC, registrados nas anotações `runner_image` e `windows_toolchain`. Builds feitos fora do CI precisam do mesmo caminho e da mesma toolchain para comparar hashes.
