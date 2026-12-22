# Q10 — Recuperação (rascunho)

- Data: 22/12/2026. Branch `claude/project-thread-477o7t`. **A Q10 continua `pendente`** no plano
  (depende da B06, em rascunho, e da P20/G0). Pedida pelo dono em 21/12 ("Próxima etapa"); não está
  com o Codex.
- Critério: "Disco cheio, processo morto e projeto original intacto".
- Ferramenta: `tools/q10_recuperacao.py` (testes em `tests/foundation/test_q10_recuperacao.py`);
  lacunas do código em `docs/q10/lacunas.json` (7, 4 altas), conferidas contra o código a cada CI.

## Como o editor salva hoje

`incSaveProject` grava o projeto inteiro num `<projeto>.inx.swp` com uma escrita só e depois troca
pelo nome certo (`rename`). Não força a gravação no disco antes de trocar.

## 1. Editor morto no meio de salvar (CI windows-2022, Midori, 20 MB)

O editor de automação abre uma cópia da Midori, mexe e salva por cima; o teste mata o processo
(`TerminateProcess`, como faltar luz para o programa) em 11 pontos: 4 enquanto o editor monta o
arquivo na memória (25/50/75/95% do tempo até o `.swp` aparecer, calibrado: 1,7 s), 5 pelo tamanho
do `.swp` e 1 depois da troca.

| Onde matou | Projeto depois |
|---|---|
| montando o arquivo (4 pontos) | **original**, intacto |
| `.swp` já escrito (5 pontos) | **novo**, completo (a troca já tinha acontecido: o `.swp` de 20 MB é escrito em 2 ms) |
| depois da troca | **novo** |

Nenhum ponto deixou o projeto estragado ou sumido, nem `.swp` sobrando. O que esse teste **não**
cobre: falta de luz de verdade (o Windows ainda tinha os dados no cache; sem gravar no disco antes da
troca, um desligamento pode deixar o arquivo novo vazio — lacuna `sem-gravar-no-disco-antes-de-trocar`).

## 2. Disco cheio (VHD de 64 MB, 6 MB livres, projeto de 17 MB)

- O salvar falha com mensagem na tela ("There is not enough space on the disk"); o **original fica
  intacto** e o editor continua aberto. Bom.
- **Achado (alta): depois disso nenhum salvar daquele projeto funciona mais, mesmo liberando
  espaço**, até fechar o editor. A mensagem é "The process cannot access the file because it is
  being used by another process" — e o processo é o próprio editor. Causa, no código do compilador
  (Phobos do LDC 1.40.0, `std.file.write` no Windows): a função termina com
  `cenforce(sum == size && CloseHandle(h), ...)`; quando a gravação fica curta, o `&&` não chega a
  chamar `CloseHandle`, e o `.swp` fica aberto sem compartilhamento até o programa fechar.
  Para a pessoa: ela libera espaço, tenta salvar e não consegue; se fechar o editor sem saber disso,
  perde o que não salvou.
- Proposta: gravar o `.swp` por uma função do editor que sempre fecha o arquivo e apaga o `.swp`
  curto (e avisar o Phobos/LDC). Registrado em `docs/q10/lacunas.json`
  (`swp-preso-depois-de-disco-cheio`); o CI segue verde enquanto o achado for esse mesmo, e cobra
  quando mudar.

## Lacunas do código (`docs/q10/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| a cópia automática usa o nome do projeto e apaga a mais velha antes de salvar | alta (2) |
| restaurar sem a cópia derruba o editor | alta |
| `.swp` preso depois de disco cheio (acima) | alta |
| não força a gravação no disco antes de trocar | média |
| a cópia automática congela a live enquanto grava | média |
| `.swp` pela metade fica ao lado do projeto | baixa |

## Correções no editor (22/12/2026, PR separado, a pedido do dono)

As quatro lacunas altas e o `.swp` pela metade foram corrigidos; o texto acima descreve o editor
**antes**. Detalhe em `corrigidas`, dentro de `docs/q10/lacunas.json`. Seguem abertas as duas médias.

- Cada projeto tem a própria pasta de cópias, pelo caminho completo. As cópias feitas pela versão
  anterior não são movidas: continuam no disco e no menu de cópias, mas a janela "Restaurar" não as oferece.
- A cópia antiga só é apagada depois de a nova estar salva. Por isso, durante a gravação há uma cópia
  a mais que o limite.
- Restaurar abre a cópia mais nova; sem cópia, avisa e abre o projeto salvo.
- Gravação que falha fecha o arquivo e apaga o `.swp`; a exportação `.inp` usa a mesma função.
- Teste novo no editor de verdade: `tools/q10_recuperacao.py copias` (Windows e Linux).

## Falta (para a etapa real)

- Falta de luz de verdade (desligar a VM no meio) e pendrive/rede.
