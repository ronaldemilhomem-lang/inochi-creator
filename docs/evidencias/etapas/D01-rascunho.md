# D01 — associar camadas e parâmetros (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A D01 continua `pendente`** no plano
  (depende da C06, da H01 e da P20). Rascunho: o reconhecimento das camadas e a medida de acerto.
- Critério: nomes, seleção guiada e confirmação. R03: nome e geometria, dicionário PT-BR/EN/JA,
  confirmação manual, sem IA online; meta inicial ≥ 90% em fixtures padronizadas, com amostra
  assimétrica e nomes fora do padrão; tudo corrigível à mão.

## O que existe hoje

O editor não tem nada disso. Parâmetro novo nasce "Param #N" e é ligado à mão. O que ajuda: a
importação do PSD/KRA guarda o caminho de grupos de cada camada (`layerPath`), e é ele que o
reconhecimento usa.

## Como decide (`tools/d01_associar.py`, dicionário em `docs/d01/dicionario.json`)

1. **Papel pelo nome**: 24 papéis (íris, branco do olho, pálpebra, cílio, sobrancelha, olho, dente,
   língua, lábio, boca, nariz, bochecha, orelha, cabelo da frente/lado/trás, cabelo, cabeça,
   pescoço, braço, mão, perna, roupa, corpo), do mais específico para o mais geral, em português,
   inglês e japonês (kanji, kana e romaji). Primeiro o nome da camada, depois os grupos acima.
2. **Lado**: pelo nome (L/R, E/D, esq/dir, left/right, 左/右, hidari/migi) ou, se o nome não
   diz, pela posição. Convenção: lado **do personagem** (à esquerda de quem olha é o direito).
3. **Confiança**: alta quando o nome explica tudo e concorda com a posição; média quando o papel
   veio do grupo, o lado veio só da posição ou sobraram palavras desconhecidas; baixa sem papel ou
   com nome e posição em conflito. Média e baixa vão para a lista de confirmação.
4. **Parâmetros sugeridos** por papel (nomes neutros, ainda sem o formato final): olho → abrir e
   sorriso; íris → olhar X/Y; boca → abrir e forma; cabeça → ângulos X/Y/Z; corpo → ângulo e
   respiração; cabelo → física.

## Resultado nas fixtures (`docs/d01/fixtures.json`, 69 camadas)

| Grupo | Acerto |
|---|---|
| Padrão PT | 12/12 |
| Padrão EN | 13/13 |
| Japonês | 10/10 |
| Camada sem nome útil dentro de grupo com nome | 5/5 |
| Fora do padrão (`olhoE`, `eyeR_white`, `MouthClosed`…) | 10/10 |
| Assimétrico (lado só pela posição) | 5/5 |
| Sem papel (tem de ficar sem papel) | 4/4 |
| **Difícil, escrito depois do dicionário e não usado para ajustá-lo** | **7/10** |
| Total | 66/69 = 95,7% (28 pedem confirmação) |

Os três erros do grupo difícil: `Hairband` saiu como cabelo, `Earring L` ficou sem papel e
`目のハイライト右` saiu como olho, e não como íris. Nenhum saiu com confiança alta: os dois que
saíram com papel errado têm palavras que o dicionário não explica, e isso já manda para a
confirmação. O check do CI reprova se a meta cair abaixo de 90% **ou** se algum erro sair com
confiança alta.

Limite honesto: as fixtures foram escritas por mim. A medida que vale é a da D01 com modelos reais
de artistas (os da P02/P04 e os do dono).

Testes: `tests/foundation/test_d01_associar.py` (10 casos).

## Proposta (depois da P20)

1. Janela "Associar camadas": tabela camada → papel → lado → parâmetros, com as de confiança média
   e baixa no topo; seleção guiada (clicar na linha destaca a camada no viewport); nada é ligado
   sem "Confirmar".
2. Correções do usuário viram sinônimos no dicionário do projeto (sem rede, sem IA).
3. Medir nos modelos reais; a meta de 90% é inicial (R03).
