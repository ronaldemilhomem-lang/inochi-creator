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

## Falta (depois da P20)

- Confirmar com o dono o nome como parte da U01, se ainda for preciso.
- Trocar os `import(...)` do editor (`core/package.d`, `windows/welcome.d`, `widgets/dialog.d`) e
  o `.ico` do `.rc` para `res/marca/`, tirar os ativos bloqueados do build e atualizar o
  inventário de licenças e o SBOM. O tema da interface fica o padrão do app (decisão de 21/12).
