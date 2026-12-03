# ADR-002 — fixação das dependências por revisão Git, sem registro DUB

Data: 30/11/2026. Estado: **adotada em A04**. Não aprova a combinação para produção: ver `approval_requires` em `BASE.lock`.

## Contexto

O manifesto `dub.sdl` declara faixas (`~>`), e o upstream ignora `dub.selections.json` no Git. Cada build resolve versões no registro DUB no momento da execução. O CI oficial do upstream ainda clona `i2d-imgui` e `dcv-i2d` pelo branch padrão, sem revisão fixa. O diagnóstico A05 mostrou o efeito: o i2d-imgui chegou como zip do registro, sem `.git`; o `PullSubmodules.cmake` então baixou SDL, cimgui e FreeType por `FetchContent` com commit vazio, ou seja, o HEAD do momento, e o build falhou no FreeType.

O ambiente de autoria desta etapa não tem acesso ao registro DUB nem ao gitlab.com; o CI tem.

## Decisão

1. `BASE.lock` passa a ser a fonte da verdade: 38 pacotes com repositório, tag, commit, tree, papel no build e hashes dos arquivos de licença. O i2d-imgui registra os 7 submódulos recursivos por gitlink.
2. `tools/pinned_deps.py` obtém cada pacote pela revisão fixada, exige que a tag aponte para o commit, confere tree, submódulos e licenças, usa checkout LF em todas as plataformas e gera `dub.selections.json` com entradas `path` para `.deps/`. O arquivo de seleções passa a ser versionado e conferido no CI.
3. O build usa `DUB_HOME` isolado e `dub build --skip-registry=all`. `gitver`/`semver`, chamados pelo pré-build do inochi2d, são registrados por `dub add-local` nesse DUB_HOME.
4. No Windows, os recursos são gerados com `rc.exe` direto. `dub build --config=meta` foi abandonado porque compila as dependências em configuração padrão (CRT dinâmico) diferente da do build real (CRT estático).
5. Diretórios do Strawberry Perl são retirados do PATH durante o build Windows, como o upstream faz ao apagar `C:/Strawberry`. Os diretórios removidos são registrados.

## Escolhas de versão

| Item | Escolha | Alternativa | Motivo verificado |
|---|---|---|---|
| i2d-imgui | v0.8.1, `c6a78f4…` | v0.8.0, `d943c31…` | As duas compilam no Linux, e a v0.8.0 também no Windows. A v0.8.1 embute SDL 2.28.2 em vez de 2.23.0 (esse SDL vira o `SDL2.dll` distribuído) e remove `--fvisibility=public` no Linux. A mudança de `PullSubmodules` da v0.8.1 só atua sem checkout Git, caminho evitado pelo item 2. |
| dcv | `libmir/dcv` v0.3.0, `fc23041…` | `Inochi2D/dcv-i2d` master, `40a81a6…` | O código-fonte é idêntico; a tag v0.3.0 é o merge do PR #135 (fix-contours) da Inochi2D. O fork difere apenas no nome do pacote (`dcv-i2d`), por isso o `dub add-local dcv-i2d "0.3.0"` do upstream não substitui `dcv:core`. |
| inochi2d | v0.8.7, `e2235f6…` | v0.8.6 | O Creator `dba6081` exige `~>0.8.7` e usa a API alterada em `7d94731…` (A03). |
| silly | v1.1.1 do gitlab.com | espelho GitHub (até v0.8.2) | Exigido pela configuração `full` do inochi2d e por outros pacotes; só existe no GitLab. Commit/tree obtidos e conferidos pelo CI. |

As demais versões são as que o resolvedor DUB escolheu no diagnóstico A05 (`dados/windows-dub-selections.json`), agora presas ao commit da tag correspondente. A cadeia vibe-d/openssl e `ddbus`/`dportals`/`dunit` entram somente na resolução; o DUB exige que existam porque declara dependências de todas as configurações. Os pacotes `ddbus`/`dportals`/`dunit` são ligados apenas no Linux.

## Consequências

- O build não depende do registro DUB nem de branches móveis. Uma tag movida ou um tree divergente interrompe a obtenção.
- Os fontes completos passam a ter uma cópia local (`.deps/`, ~424 MB com `openssl-static`), o que viabiliza um pacote-fonte offline em J06. `openssl-static` traz binários pré-compilados que não são ligados. Rever em P01/P20 se convém um manifesto que dispense a configuração `web-adaptors` do facetrack-d.
- Atualizar uma dependência exige editar `BASE.lock`, regenerar as seleções e repetir os builds. O CI recusa seleções divergentes.
- O upstream continua compilável pelo procedimento antigo; o job `upstream-windows-diagnostic` foi mantido para comparação.

## Revisão desta decisão

Rever se o build Windows da v0.8.1 falhar, se P01 rejeitar uma licença, se uma dependência precisar de correção própria (fork com SHA registrado) ou se P06 escolher um runtime derivado do Session.

## Complemento (02/12/2026): patches declarados

Uma dependência pode declarar `patches` no `BASE.lock` (ADR-007). O commit e o tree do
upstream continuam fixados e verificados antes de qualquer patch. Os patches ficam em
`patches/<pacote>/`, com SHA-256 no lock, e `pinned_deps.checkout_matches` só aceita o
checkout igual ao commit fixado com exatamente esses patches. Hoje só o `inochi2d` tem
patches: três, para os achados S1 da Q02.
