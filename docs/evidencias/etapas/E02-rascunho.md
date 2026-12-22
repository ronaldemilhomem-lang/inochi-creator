# E02 — Modelos anatômicos (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A E02 continua `pendente`** no plano
  (depende da E01 e da P20).
- Critério: chibi/anime, medidas ajustáveis e ativos próprios. L02: três manequins (adulto
  feminino, adulto masculino e chibi) que abrem, giram e têm licença e hashes registrados.
  L03: proporções ajustáveis com faixa e teste, valores salvos, sem distorção não intencional.

## O que o rascunho faz (`tools/e02_manequins.py`)

- **Três manequins próprios**, gerados por código (fonte editável, BSD-2-Clause, sem ativo de
  terceiros), em glTF binário, o formato que a P10 escolheu ler com o cgltf. São feitos de
  elipsoides, como a cabeça de teste da P10.
- **21 marcos anatômicos** em cada um (topo, queixo, olhos, nariz, boca, orelhas, ombros,
  cotovelos, pulsos, umbigo, quadris, joelhos, tornozelos). Eles ficam como nós `marco:<nome>`
  no arquivo, para as guias da E04 e a sobreposição da E05.
- **10 controles** com faixa: altura em metros, altura em cabeças, pernas, ombros, cintura,
  quadril, braços, largura da cabeça, altura e tamanho dos olhos.
  - Valor fora da faixa, controle desconhecido ou medidas incoerentes (sobra pouco tronco) dão
    erro. Nada é corrigido escondido.
  - As medidas salvam e carregam com versão, e a ida e volta dá o mesmo texto.
- **Sem distorção não intencional:** cada controle declara o que pode mexer. O teste muda um
  controle de cada vez nos três manequins e confere que todo o resto fica exatamente no lugar.
  A altura em metros escala tudo por igual.
- **Hashes registrados** (`docs/e02/manequins.json`): o .glb sai com os mesmos bytes sempre, e
  o CI gera de novo e confere o SHA-256. O .glb não fica no repositório.
- **Leitura conferida:** cabeçalho, pedaços, acessores dentro dos dados, índices válidos e nós
  consistentes. Arquivo cortado, tamanho errado e índice fora reprovam.
- **Prévia:** `--previa arquivo.png` desenha os três de frente, com os marcos em vermelho.

| Manequim | Altura | Cabeças | Tronco (cabeças) |
|---|---|---|---|
| adulto-feminino | 1,65 m | 7,0 | 2,1 |
| adulto-masculino | 1,78 m | 7,5 | 2,4 |
| chibi | 0,90 m | 2,5 | 0,6 |

## Falta para fechar a E02 (depois da P20)

- Abrir e girar os três no editor, pela referência 3D da E01, e conferir no leitor cgltf.
- Formas mais bonitas (malha contínua em vez de elipsoides) e um estilo anime com rosto, se o
  dono quiser.
- O painel com os controles na interface.

## Verificação

- `python tools/e02_manequins.py` (passo no CI da fundação) e
  `tests/foundation/test_e02_manequins.py` (12 testes).
