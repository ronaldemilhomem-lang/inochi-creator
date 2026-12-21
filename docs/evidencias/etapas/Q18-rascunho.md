# Q18 — Atualizar e voltar de versão (rascunho)

- Data: 21/12/2026. Branch `claude/project-thread-477o7t`. **A Q18 continua `pendente`** no plano
  (depende da Q17, em rascunho, e da P20/G0). Pedida pelo dono em 21/12 ("Próxima"); não está com
  o Codex.
- Critério: "Preservar configurações e projetos; desinstalar sem perda".
- Ferramenta: `tools/q18_atualizar.py` (testes em `tests/foundation/test_q18_atualizar.py`).

## O risco e a correção no instalador (J06)

O instalador da J06 (Inno, sem administrador) põe o programa em
`%LOCALAPPDATA%\Programs\InochiVTuber`, e o editor guarda a configuração em
`%APPDATA%\.inochi-creator`, fora da pasta do programa. Então o instalador não apaga a
configuração. O risco real era outro: **ao trocar de versão, o Inno só copia por cima**. Um
arquivo que a versão nova tirou (ou, ao voltar, um que só a nova tinha) ficava na pasta, e uma
DLL velha esquecida ali seria carregada pelo programa.

Correção (J06, `tools/j06_instalador.py`):

- o pacote leva `ARQUIVOS.txt`, a lista do que aquele instalador põe;
- antes de copiar, o instalador lê a lista **da versão instalada** e apaga exatamente esses
  arquivos. O resto da pasta (um arquivo do usuário, por exemplo) fica. Caminhos com `..` ou `:`
  são ignorados.

Isso vale para atualizar e para voltar de versão, sem o instalador precisar saber das outras
versões.

## Teste (`testar`, CI Windows, job windows-fork, conta comum da Q17)

Duas versões montadas do pacote da J06, que diferem como versões de verdade: a antiga tem um
arquivo que a nova tirou, e a nova tem um que a antiga não tem. Como "Júlia Teste" (sem
administrador, acento e espaço no nome):

1. instala a antiga; põe a configuração dela em `%APPDATA%` com uma chave que o editor não
   conhece, um projeto em `Projetos Ação\meu projeto.inx` e um arquivo dela na pasta do programa;
2. abre o projeto e fecha pela janela, como a pessoa (o editor grava a configuração ao fechar);
3. atualiza para a nova e abre de novo;
4. volta para a antiga e abre de novo;
5. desinstala.

Em cada passo confere: a pasta igual ao manifesto da versão (SHA-256 de cada arquivo), nenhuma
sobra da outra versão, a versão certa na pasta, a configuração com a chave desconhecida e sem
voltar à primeira configuração, o projeto com o mesmo SHA-256 e o arquivo dela na pasta.

### Resultado (CI windows-2022, commit `0e4a8da`, OpenGL por software)

| Passo | Tempo | Versão na pasta | Sobras | Projeto abriu |
|---|---|---|---|---|
| Instalar a antiga | 11,6 s | 0.9.0 | nenhuma | 3,2 s |
| Atualizar para a nova | 3,6 s | 0.9.1 | nenhuma | 2,6 s |
| Voltar para a antiga | 3,6 s | 0.9.0 | nenhuma | 2,6 s |
| Desinstalar | 2,1 s | | só o arquivo dela | |

- Configuração: a chave desconhecida e o resto continuaram depois de cada passo e de cada vez
  que o editor fechou.
- Projeto: mesmo SHA-256 do começo ao fim, inclusive depois de desinstalar.
- O editor fechou pela janela nas 3 vezes (sem precisar forçar).
- Resultado: **aprovado**.

## Falta (para a etapa real)

- Duas versões com programas diferentes de verdade (aqui o editor é o mesmo; muda só o
  conjunto de arquivos): o formato da configuração e do projeto pode mudar entre versões, e a
  versão antiga tem de abrir sem estragar o que a nova gravou.
- A mesma lista no NSIS, se a J06 escolher o NSIS (a proposta é o Inno).
- Atualizar com o editor aberto (hoje o teste fecha antes): o Inno pede para fechar; falta
  conferir a mensagem e o que acontece se a pessoa não fechar.
- Uma primeira versão publicada sem a lista não consegue limpar: por isso a lista tem de estar
  desde a 1.0.
