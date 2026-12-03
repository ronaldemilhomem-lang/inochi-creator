# ADR-005 — ABI C para módulos C/C++ e forma de carregamento

Data: 01/12/2026. Estado: **adotada em P03** para os itens 1 a 4. O item 5 (CRT do
editor) depende da decisão do dono sobre o runtime Visual C++ (ADR-004). Atende às
pendências A04, C04 (parte em processo) e C10 (piloto de ABI) da auditoria.

## Contexto

O plano integra bibliotecas C/C++ (PSD, malha, deformação, rastreamento) ao núcleo D por
uma ABI C documentada e versionada. Antes desta etapa, o único precedente no código era
o cimgui do `i2d-imgui`: uma biblioteca C++ estática com fachada C, compilada por CMake a
partir do DUB.

A P03 construiu um módulo piloto (`pilotos/p03-abi/`) que exercita todas as regras do
contrato, nos modos estático e dinâmico, em Windows x64 (MSVC 19.44 + LDC 1.40.0) e
Linux (GCC 13 + LDC 1.40.0). A suíte D tem 12 testes comuns e 5 de carregamento. Há também
uma execução com ASan, UBSan e LSan, e 15 mutações que a suíte precisa detectar. Detalhes
e números em `docs/evidencias/etapas/P03.md`.

## Decisão

1. **Contrato ABI C v1** (`docs/abi/CONTRATO.md`, `native/include/ivt/abi.h`) obrigatório
   para todo módulo C/C++ em processo. Ele fixa:
   - tipos de largura fixa e handles opacos;
   - versão maior/menor consultada antes de ligar;
   - `struct_size` com bytes futuros zerados;
   - códigos de erro comuns e mensagem por thread;
   - saída em duas chamadas ou buffer do módulo com liberação do próprio módulo;
   - `noexcept` com captura total na fronteira e trampolim `nothrow` para callbacks D;
   - `IVT_ERR_BUSY` para uso simultâneo ou reentrante do mesmo handle;
   - cancelamento cooperativo que não se perde.
2. **Forma de ligação por papel do módulo:**
   - Núcleo (malha, deformação, física, se forem C/C++): biblioteca estática no `.exe`,
     como o cimgui.
   - Opcional (PSD, rastreamento local, exportadores): DLL carregada em tempo de
     execução. Se estiver ausente ou incompatível, o editor segue sem a função e
     informa o motivo (testes L01–L03).
3. **Carregador próprio para os módulos novos**, em vez do `bindbc-loader`. A comparação
   está na tabela abaixo. O `bindbc-loader` continua no editor para o `bindbc-sdl`, que
   carrega `SDL2.dll` por nome simples. Esse uso funcionou mesmo com o executável numa
   pasta com acentos (L04).
4. **Verificações exigidas** de cada módulo novo, no CI:
   - cabeçalho C11;
   - coerência das constantes e funções entre C e D;
   - tabela de exports exata (no Linux, com version script);
   - suíte de ida e volta nos modos usados;
   - ASan, UBSan e LSan no Linux;
   - mutações detectadas.
5. **Regra de CRT:** biblioteca estática ligada no `.exe` usa o mesmo CRT do executável;
   uma DLL pode ter CRT próprio. O editor hoje viola a primeira parte: o
   `i2d-imgui:static_staticCRT` ligado com `-mscrtlib=msvcrt` gera `LNK4098` no build da
   A05 (`dados/a05/ci-46563899349-pinned-windows-fork-pinned-build.log`). A correção
   segue a escolha do dono na ADR-004:
   - runtime dinâmico (instalador ou app-local): trocar para `static_dynamicCRT` no
     Windows;
   - CRT estático: `-mscrtlib=libcmt` no editor, mantendo o cimgui estático.

   Em 02/12/2026 o dono escolheu o **CRT estático** (ADR-004), aplicado antes da A06 em
   `inochivtuber/crt-estatico`. Foram necessários `-mscrtlib=libcmt` no editor e um patch no
   `i2d-imgui`. O CI 47002373352 confirmou que não há mais `LNK4098` e que o `.exe` não
   importa `VCRUNTIME140*` (`dados/crt/ci-47002373352-resumo.json`).

   Em ambos os casos a troca exige um build com evidência. Ela não foi feita na P03,
   porque o aplicativo não foi alterado nesta etapa.

## Carregadores comparados

| | Carregador próprio (`ivt.piloto.loader.NativeLibrary`) | bindbc-loader 1.0.3 | `core.runtime.Runtime.loadLibrary` |
|---|---|---|---|
| Origem e revisão | código do projeto, P03 | `BindBC/bindbc-loader` `7a909f3968` (BASE.lock) | druntime do LDC 1.40.0 |
| Licença | BSD-2-Clause (projeto) | BSL-1.0 (já aprovada na P01) | BSL-1.0 (runtime) |
| Dependências novas | nenhuma (APIs do sistema) | nenhuma (já fixada) | nenhuma |
| Windows, caminho | UTF-16, `LoadLibraryExW` | `LoadLibraryA` (página de código ANSI) | UTF-8 → UTF-16 (`rt_loadLibraryW`) |
| Windows, busca | só pasta do `.exe` + System32, ou só a pasta do caminho absoluto | ordem padrão do Windows | ordem padrão; a API recebe só o nome |
| Caminho absoluto com acentos (Windows) | **carregou** (L05) | **não carregou**: "The specified module could not be found" (O01) | não testado |
| Nome simples com `.exe` em pasta com acentos | carregou | carregou (L04) | não testado |
| Vazamento | nenhum no LSan | `resetErrors()` não libera as mensagens de `addErr()` | não testado |
| Feito para | DLLs C | DLLs C | DLLs D (integra o runtime D) |

O carregador próprio foi escolhido por três motivos:

- **Instalação por usuário:** caminhos sob `%LOCALAPPDATA%` contêm o nome do usuário,
  que em pt-BR costuma ter acento.
- **Proteção contra DLL plantada:** a busca restrita impede usar uma DLL de mesmo nome
  deixada no diretório atual ou no `PATH`.
- **Sem dependência nova:** a escolha não acrescenta nada ao inventário de licenças.

## Alternativas descartadas

| Alternativa | Motivo |
|---|---|
| Ligar a DLL por biblioteca de importação (`.lib`) | Se a DLL faltar, o `.exe` nem abre; não há como cair para "função indisponível". |
| Usar só o `bindbc-loader` com nomes simples | Resolve o caso comum, mas não aceita caminho absoluto Unicode e mantém a ordem de busca padrão. |
| Usar o version script apenas como opcional | O piloto exportava um símbolo da STL só com visibilidade oculta; a tabela exata passa a ser verificada. |
| Exceções C++ atravessando para o D | No Windows o LDC usa o mesmo mecanismo de exceções do MSVC; o resultado seria indefinido. O contrato proíbe, e o teste T07 com a mutação M09 prova a contenção. |

## Limites

- Os resultados vêm de runners de CI e do contêiner de autoria, não das máquinas de
  referência da Q01. As medições de custo de chamada são diagnóstico, não metas.
- Os testes de concorrência verificam invariantes: resultados corretos, só `OK` ou
  `BUSY` no mesmo handle e nenhum objeto vivo ao final. O cancelamento entre threads é
  sincronizado pelo callback, para ser determinístico. Nada disso substitui uma análise
  com TSan, que não foi tentada nesta etapa.
- Processos auxiliares (Rust/Python, rastreamento fora do processo) seguem fora deste
  ADR. A P11 define protocolo, timeout e recuperação, o que completa a C04.
- O Windows 7 não é alvo. As flags `LOAD_LIBRARY_SEARCH_*` exigem Windows 8 ou a
  atualização KB2533623.
