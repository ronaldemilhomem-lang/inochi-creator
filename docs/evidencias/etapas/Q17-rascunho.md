# Q17 — Instalador num Windows limpo (rascunho)

- Data: 21/12/2026. Branch `claude/project-thread-477o7t`. **A Q17 continua `pendente`** no plano
  (depende da J06, que está em rascunho, e da P20/G0). Pedida pelo dono em 21/12 (opção "2":
  Q17 e Q13); não está com o Codex.
- Critério: "Windows limpo, caminhos com acentos, permissões e runtime".
- Ferramenta: `tools/q17_windows_limpo.py` (testes em `tests/foundation/test_q17_windows_limpo.py`).

## 1. Regras (`python tools/q17_windows_limpo.py`, todo CI)

Confere a própria ferramenta: a conta de teste não é administradora, o nome e as pastas têm
acento e espaço, e os instaladores são chamados no modo da pessoa comum (Inno `/CURRENTUSER`,
sem pedir administrador).

## 2. DLLs (`dlls`, CI Windows, job windows-fork, depois da J06)

Lê a tabela de importação de cada `.exe` e `.dll` do pacote da J06, **inclusive as de carga
atrasada** (delay-load, diretório 13 do PE), e separa em: vem no pacote, vem em qualquer Windows
10/11 limpo, ou falta. Reprova se faltar alguma, como o runtime do Visual C++ (`vcruntime140.dll`,
`msvcp140.dll`), que não vem num Windows limpo.

| Pasta | Do pacote | Do Windows | Faltando |
|---|---|---|---|
| raiz do programa (3 programas) | `freetype.dll`, `sdl2.dll` | advapi32, comdlg32, gdi32, imm32, kernel32, ole32, oleaut32, setupapi, shell32, user32, version, winmm, ws2_32 | nenhuma |

O editor não precisa do runtime do Visual C++: o instalador não tem de instalar nada à parte.

## 3. Pessoa comum (`testar`, CI Windows, job windows-fork)

1. Cria a conta local **"Júlia Teste"** (só no grupo Usuários, sem administrador). O perfil fica
   em `C:\Users\Júlia Teste`: acento e espaço no caminho de tudo.
2. Copia o instalador Inno da J06 e a Aka para `C:\Users\Public\Documents\Q17 Modelos Ação`.
3. Instala **como essa conta**, sem administrador, em `%LOCALAPPDATA%\Programs\InochiVTuber`.
4. Abre o editor como essa conta com o `PATH` só do Windows (nada do runner: sem Visual Studio,
   Python ou Git no caminho), com a Aka.
5. Lista os módulos carregados no editor aberto: reprova se algum vier de fora da pasta do
   programa ou do Windows (seria uma DLL que só funciona porque o runner tem).
6. Desinstala como a conta e confere que a pasta ficou vazia.

### Resultado (CI windows-2022, commit `83f689a`, OpenGL por software)

| Medida | Valor |
|---|---|
| Instalar como "Júlia Teste" | 19,7 s, código 0 |
| Pasta instalada | `C:\Users\Júlia Teste\AppData\Local\Programs\InochiVTuber` |
| Abrir a Aka (de `Q17 Modelos Ação`) | 2,6 s; títulos "Inochi Creator v0.8.6" e "Inochi Creator - Aka.inx" |
| Módulos carregados | 66, **nenhum de fora** da pasta do programa ou do Windows |
| Desinstalar | 1,1 s, nada sobrou |
| Resultado | **aprovado** |

O Mesa (OpenGL por software: `opengl32.dll`, `libgallium_wgl.dll`) é copiado só no teste,
porque o runner não tem placa de vídeo; no PC de verdade é o driver da placa. Ele aparece
separado no relatório (`mesa_teste`) e não conta como "de fora".

## O que deu errado no caminho (e foi corrigido na ferramenta)

- O PowerShell chamado pelo Python herdava os módulos do `pwsh` (`PSModulePath`) e o
  `ConvertTo-SecureString` falhava: agora roda o Windows PowerShell 5.1 sem essa variável.
- O editor aberto como a conta herdava os pipes da saída e o passo nunca terminava: agora a
  saída vai para arquivos.
- O editor não abria a Aka na conta nova porque mostrava a tela de primeira configuração: o
  teste agora usa a mesma configuração dos outros testes (sem a tela).
- O desinstalador do Inno (`unins000.exe`) se apaga um pouco depois de terminar: o teste espera
  a pasta ficar vazia.

## Falta (para a etapa real)

- Um Windows **de verdade limpo** (VM ou Windows Sandbox recém-instalado), não o runner do CI:
  aqui o `PATH` limpo e a lista de módulos fazem as vezes, mas o runner tem coisas no sistema.
- Uma placa de vídeo de verdade (Intel, AMD, NVIDIA) no lugar do Mesa.
- Repetir com o NSIS se a J06 escolher o NSIS (a proposta é o Inno).
- Windows 10 além do 11/Server 2022, e uma conta com nome só de acentos e letras não latinas.
- Repetir quando entrarem os modelos do rastreio, o áudio e o FFmpeg no editor.
