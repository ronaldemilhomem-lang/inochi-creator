# H02 — Gerador de parâmetros (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A H02 continua `pendente`** no plano
  (depende da H01, da D01 e da P20).
- Critério: assistente com prévia e prevenção de duplicidade.
- Auditoria: R04 (chaves iniciais sempre revisáveis) e R05 (100% dos parâmetros saem ligados).

## Lacuna (`docs/h02/lacunas.json`)

O menu de parâmetros só cria parâmetros genéricos ("Param #n" 1D/2D e "Mouth Shape"). Ele não
olha as camadas, não sabe o que o modelo já tem e não impede criar dois parâmetros para a mesma
coisa.

## O assistente (`tools/h02_gerador.py`)

1. **Prévia (`planejar`):** cada camada passa pela D01 (papel, lado e confiança), e os papéis
   pedem ids do catálogo da H01. Para cada id, a prévia diz o que vai acontecer:
   - **criar**: vem com o nome do parâmetro novo, as camadas que pediram e a sugestão de
     deformação, marcada "revisar" (R04);
   - **já existe**: o parâmetro já está ligado, pela seção EXT ou pelo nome;
   - **pular**: nenhuma camada pede o id, ou ele vem da física.

   Camada de confiança baixa não cria nada sozinha: vai para "confirmar".
2. **Aplicar:** só as linhas escolhidas, numa **ação só** (desfazer volta tudo). Grava os ids na
   seção EXT, inclusive dos parâmetros que já ligavam pelo nome. Assim eles deixam de depender do
   nome.

### Prevenção de duplicidade (conferida)

- Id já ligado nunca gera outro parâmetro. `ParamAngleX` pronto não ganha um segundo giro, e
  `Boca abrir\0` (com o NUL do editor) conta como a boca.
- Se o giro já existe em 1D, o aceno sai em 1D, e não um par 2D repetindo eixo.
- Um nome que já existe num parâmetro sem id ganha sufixo (" 2") e aviso, com a sugestão de
  ligar o existente.
- **Rodar de novo depois de aplicar cria 0 parâmetros.** Escolher uma linha só cria só aquele, e
  ele não volta no plano seguinte.
- Novo na H01: uma entrada `null` na seção EXT quer dizer "este parâmetro não é do catálogo".
  O nome dele deixa de ligar.

### Exemplo (11 camadas de um modelo comum)

São 11 linhas para criar: cabeça giro e aceno (par 2D), olhar (par 2D), inclinação, corpo,
os dois olhos, as duas sobrancelhas, boca abrir e forma, e respiração. Cinco linhas são puladas
(corpo Y/Z, olho sorriso, rubor e cabelo, que vem da física). Uma camada (`xyz123`) vai para
confirmar. Depois de aplicar, tudo o que foi criado liga sem aviso (R05). Na convenção Live2D,
os nomes saem `ParamAngleX`, `ParamEyeLOpen`…

## Conferência (CI: passo "H02 (rascunho)")

`python tools/h02_gerador.py`. Testes: `tests/foundation/test_h02_gerador.py` (5).

## Fica para depois

- R04: estudar os modelos de rig (Rigby2D, LibreToon, Open Bone — este sumiu na P02) e gerar as
  deformações sugeridas de verdade, com a meta de 15 min de ajuste.
- A janela do assistente em D, depois da P20.
