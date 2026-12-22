# B01 — identidade própria (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. Fases B–J com o Claude por decisão
  do dono (PR #28, 17/12). **A B01 continua `pendente` no plano**: ela depende da P20, e o
  validador não deixa iniciar antes. Isto é um rascunho, e o logo precisa da aprovação escrita do
  dono (U01).
- Por que: os ativos de marca do Inochi2D (logo, ícone, mascote Ada, banner e os ícones de
  diálogo) estão bloqueados para distribuição (ADR-004, item 5). Sem substitutos, não existe
  instalador.

## O que foi feito

`tools/b01_marca.py gerar` desenha uma identidade original só com formas geométricas e a Noto
Sans que já vem em `res/` (OFL-1.1), e grava em `res/marca/`, com o mesmo tamanho de cada arquivo
que substitui (ver `docs/b01/manifesto-marca.json`):

| Novo | Substitui |
|---|---|
| `icon.png`, `logo.png`, `logo_256.png`, `inochivtuber.ico` | `res/icon.png`, `res/logo.png`, `res/logo_256.png`, `build-aux/windows/inochi-creator.ico` |
| `banner.png`, `banner-logo.png` | `res/ui/banner.png`, `res/ui/banner-logo.png` |
| `ui-info.png`, `ui-warning.png`, `ui-error.png` | os ícones de diálogo do Inochi2D |
| `ui-mascote.png` | `res/ui/ui-ada.png` (a mascote Ada) |

Conceito: um rosto feito de malha (o hexágono em triângulos lembra a malha do rig), com olhos,
boca e um ponto coral de "ao vivo". Paleta: fundo #1E2230, verde #19B3A6, coral #FF6F61,
claro #F4F1EA, amarelo #FFC43D. Nome: InochiVTuber.

`verificar` regera numa pasta temporária e compara os SHA-256 com o manifesto (Pillow 13.0.0).
O teste `test_b01_marca.py` também confere que todo PNG bloqueado no inventário tem substituto.

## Aprovação

- **21/12/2026 (23h45 de 20/12 em Brasília): o dono aprovou o logo** ("aprovado"), em resposta ao
  pedido de aprovação do logo da B01. Registrado em `aprovacao_dono` no manifesto.
- **21/12/2026: cores da interface.** O dono pediu para manter as cores padrão do app ("mantenha
  a normas de cores padrão do app"). A interface fica com o tema atual do editor; a paleta da marca
  vale só para o logo e os ícones. Não haverá tema novo em `ui/tema.json`.
- O nome (InochiVTuber) não foi perguntado à parte.

## Aplicada no editor (22/12/2026)

O dono autorizou a fase B no editor antes do G0, em PRs separados e sem entrar na versão principal
até ele testar. Isto não é o G0, e a etapa segue `pendente` no plano.

- O editor embute só `res/marca/`: ícone da janela e do menu, tela inicial, avisos (informação,
  atenção, erro) e o desenho da janela Sobre.
- O nome na tela é InochiVTuber (`INC_APP_NAME` em `source/creator/config.d`). Os textos traduzidos
  mantêm o msgid original e o nome é trocado depois, então nenhum idioma perde tradução.
- A janela Sobre diz "Baseado no Inochi Creator, do Inochi2D Project", e os créditos continuam lá.
- Windows: ícone do `.exe` e nome do produto em `version.h`. O arquivo ainda se chama
  `inochi-creator.exe`, e a pasta de configuração é a mesma.
- Cores da interface: sem mudança.
- `tools/license_audit.py` reprova se um ativo marcado como fora do build voltar a ser embutido.
- Os testes do CI que esperam o título da janela aceitam o nome novo (fork) e o antigo (upstream).

Ainda do Inochi2D: os links de ajuda, site, Discord e relato de erro; o ícone do macOS e o
instalador WiX, que não usamos (o instalador é o da J06).

## Falta

- Teste do dono no Windows e a P20/G0 para concluir a etapa.
- Confirmar com o dono o nome como parte da U01, se ainda for preciso.
