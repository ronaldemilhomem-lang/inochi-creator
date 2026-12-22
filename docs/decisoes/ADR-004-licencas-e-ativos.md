# ADR-004 — licenças, avisos e ativos da distribuição

Data: 01/12/2026. Estado: **adotada em P01**. Em 02/12/2026 o dono aprovou as três licenças propostas e escolheu o CRT estático; resta a identidade visual (seção "Pendências do dono").

## Contexto

A política da auditoria C07 aceita MIT, BSD, Boost, zlib, Apache, ISC, OFL e MPL conforme as obrigações de cada uma. LGPL e GPL exigem avaliação; código nonfree fica bloqueado. A P01 inventariou 68 componentes em `docs/licencas/inventario.json`: aplicação, código incorporado, fontes, imagens, 38 pacotes D, 7 submódulos nativos, 8 subcomponentes nativos, runtimes e os modelos de teste. Cada decisão tem evidência por arquivo e hash, e `tools/license_audit.py` confere essa evidência.

## Decisões

1. **Avisos de terceiros.** `THIRD-PARTY-NOTICES.txt` é gerado do inventário e deve acompanhar todo binário distribuído (instalador J06). O build Windows atual não copia nenhum aviso para `out/`, e o repositório traz só um aviso de 3 linhas para as fontes Noto, quando a OFL exige o texto integral em cada cópia. O arquivo gerado inclui o texto da OFL-1.1.
2. **FreeType.** Entre FTL e GPL-2.0-or-later, fica a **FTL**, que é permissiva e exige crédito na documentação. O crédito já está em `THIRD-PARTY-NOTICES.txt`.
3. **SDL / hidapi.** Entre GPL-3.0, BSD e a licença original, fica a **BSD**.
4. **OpenDyslexic 0.920.** A própria fonte declara OFL-1.1 com nome reservado "OpenDyslexic", e o arquivo do repositório descreve a licença Bitstream Vera da origem. Os dois avisos são mantidos. A fonte não pode ser modificada e redistribuída com o mesmo nome.
5. **Ativos de marca do Inochi2D.** O README do upstream declara que esses ativos são copyright do Inochi2D Project e exige permissão, pedida por issue, para pacotes não oficiais. Ficam **bloqueados para distribuição**: logos, ícone, ilustrações da mascote Ada, o `.ico` do Windows e os textos de produto em `version.h`. O `res/ui/banner.png`, com ilustração de personagens, é embutido **sempre**, até sem `InBranding`, e também fica bloqueado. Os builds de referência (`win32-full`) continuam válidos para teste interno, mas não para distribuição. **Atualização de 22/12/2026 (B01):** o editor, o ícone do `.exe` e os textos de `version.h` passaram a usar a marca própria (`res/marca/`); os arquivos do Inochi2D continuam no repositório, fora do build, e a auditoria reprova se algum voltar a ser embutido.
6. **Modelos Aka e Midori** (`Inochi2D/example-models@cd95dd0`): CC BY 4.0, design e rigging de seagetch. Estão aprovados como fixtures de teste, com atribuição e indicação de alterações, e não entram no instalador. Identidade: SHA-256 dos ponteiros LFS.
7. **Ferramentas de teste** (Mesa llvmpipe, Python, actions do CI) e de build (LDC, DUB, CMake, MSVC) não são distribuídas e não entram nos avisos.
8. **`silly`.** O pacote só existe no gitlab.com e tem código apenas em `version(unittest)`. A licença fica pendente até o job `licencas` do CI publicar o arquivo encontrado.

## Pendências do dono

| Item | Situação | Opções |
|---|---|---|
| Licenças permissivas fora da lista C07: FTL (FreeType), Bitstream-Vera (OpenDyslexic) e SunPro (libm do SDL) | `aprovado` em 02/12/2026 | **Decisão do dono:** aprovadas como permissivas equivalentes. Todas só exigem aviso, e a FTL também exige crédito. Em `inventario.json` → `politica`, passaram para `aprovadas`, com `aprovacao_dono`. Os três componentes passaram de `proposto` para `aprovado`, e o SBOM foi regenerado. |
| Runtime Visual C++ (`VCRUNTIME140`/`_1`, A04-CRT-01) | `requer_decisao` (só os termos) | **Decisão do dono (02/12/2026): opção (c), CRT estático. Implementada** na branch `inochivtuber/crt-estatico`: `dub.sdl` com `-mscrtlib=libcmt` e patch declarado no `i2d-imgui`, cuja configuração `static_staticCRT` pedia `msvcrt`. No CI 47002373352, o `.exe` não importa `VCRUNTIME140*` nem `api-ms-win-crt-*`, não há `LNK4098`, os dois builds limpos continuam idênticos e o editor abre na fumaça. O CI reprova o build do fork se o runtime dinâmico voltar. O item continua `requer_decisao` só pela aprovação dos termos do Visual Studio para código distribuível, exigida em J06/Q16. Opções avaliadas: (a) Incluir o pacote Visual C++ Redistributable no instalador offline, que é a forma recomendada pela Microsoft; exige administrador. (b) Copiar as DLLs para a pasta do aplicativo; a Microsoft não recomenda, porque elas não recebem atualizações. (c) Ligar o CRT estaticamente também no código D (`-mscrtlib=libcmt`), como SDL2/freetype/cimgui já fazem, e eliminar a DLL; precisa ser testado em J06/P20. A P03 mostrou que o cimgui `/MT` dentro do `.exe` `/MD` gera `LNK4098`: (a) e (b) pedem trocar o cimgui para `static_dynamicCRT`, e (c) resolve o conflito diretamente (ADR-005, item 5). |
| LGPL do FFmpeg 7.1.5 (`ffmpeg` no registro da P20, exportação da P18/J01) | `aprovado` em 16/12/2026 | **Decisão do dono:** aprovada só para o FFmpeg, nos termos da avaliação do registro da P20: build com `--disable-gpl`, `--disable-nonfree` e sem version3; FFmpeg como DLL separada que o usuário pode trocar; aviso da LGPL, fonte correspondente e receita de compilação junto do instalador (J06/Q16); mudanças no FFmpeg publicadas junto. H.264 continua fora até a E02 (patentes, que não são cobertas pela licença). A LGPL não passa a valer para outros componentes: cada um precisa de avaliação e aprovação próprias. |
| Identidade visual | `bloqueado` | Criar logo, ícone e banner próprios (B01/U01, com aprovação escrita do dono), ou pedir permissão ao Inochi2D Project. Em qualquer caso, `banner.png` exige ação, porque é embutido sem `InBranding`. |

## Consequências

- `python tools/license_audit.py check` reprova inventário incompleto, hash divergente, status incoerente com a política ou componente distribuído sem aviso. `--require-distributable` também reprova qualquer item não aprovado ou bloqueado. Esse é o gate de J06/Q16, que hoje falha de propósito.
- O SBOM `docs/licencas/sbom-windows-x64.spdx.json` (SPDX 2.3, validado com `spdx-tools`) descreve o binário de referência **com** os ativos de marca, porque é isso que o build `win32-full` produz.
- Atualizar uma dependência exige revisar a entrada correspondente do inventário. Para regenerar os arquivos: `python tools/license_audit.py notices` e `sbom`. O CI verifica se estão atualizados.
