# E03 — Controles X/Y/Z (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A E03 continua `pendente`** no plano
  (depende da E02 e da P20).
- Critério: convenção documentada, limites e reset.

## Convenção (agora num lugar só: `tools/e03_controles.py`)

- Ângulos em graus, como nos programas de VTuber.
- **X vira:** com X > 0 o nariz vai para a direita da tela.
- **Y acena:** com Y > 0 o nariz sobe.
- **Z inclina:** com Z > 0 o topo da cabeça vai para a direita da tela.
- R = Rz(−Z) · Rx(−Y) · Ry(X). Câmera de frente, em +Z, então o lado esquerdo do personagem (+X)
  aparece à direita da tela.
- Dois grupos: **cabeça** (relativa ao corpo, pivô no pescoço) e **corpo** (pivô no quadril).
  A cabeça no mundo é R_corpo · R_cabeça.
- **Y = ±90°:** aqui o X e o Z giram em torno do mesmo eixo. A leitura de volta põe Z = 0 e o
  giro todo no X, e a matriz sai igual.

O CI confere que a matriz daqui é a mesma (até 10⁻¹² em 80 poses) das duas contas que já existiam,
feitas sem olhar esta: a da cabeça de teste da P10 e a do rastreamento da P11.

## Limites e reset

| Grupo | Eixo | Limite padrão | Teto fixo |
|---|---|---|---|
| cabeça | X | ±60° | ±90° |
| cabeça | Y | ±30° | ±60° |
| cabeça | Z | ±30° | ±45° |
| corpo | X | ±30° | ±45° |
| corpo | Y | ±15° | ±30° |
| corpo | Z | ±15° | ±30° |

- O limite padrão vem da grade de poses da P11. O Z da cabeça subiu de ±25° para ±30° na E06,
  para o parâmetro Z poder chegar a 1,0 (L05: inclinação ÷ 30°). O usuário pode mudar o limite, mas não passar do
  teto.
- Valor fora do limite (slider, teclado, arquivo, parâmetro) é preso no limite **com aviso**.
- Teclado: 1° por toque, 5° com Shift.
- Reset de um eixo, de um grupo ou de tudo volta para 0°. O reset não mexe nos limites, e eles
  têm reset próprio.
- Posição do controle: linear, e o limite vira o fim do slider, também quando o limite não é
  simétrico. O valor dos parâmetros do modelo segue a L05 e fica na E06.
- Salvar e carregar com versão. Arquivo com valor fora do limite carrega preso e avisa.

## Achado

A prévia da E02 desenhava o lado esquerdo do personagem à esquerda da tela. Pela convenção da
P10, a câmera fica de frente e esse lado aparece à direita. Corrigido. Os manequins são
simétricos, então a imagem não mudou e os hashes também não.

## Falta para fechar a E03 (depois da P20)

- Os controles na interface (sliders, campos, botão de reset) no painel da referência 3D.
- Ligar no rastreamento e nos parâmetros do modelo (E06).

## Verificação

- `python tools/e03_controles.py` (passo no CI da fundação) e
  `tests/foundation/test_e03_controles.py` (13 testes).
