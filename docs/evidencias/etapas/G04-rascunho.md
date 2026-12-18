# G04 — Biblioteca de movimentos (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A G04 continua `pendente`** no plano
  (depende da G03, da H01 e da P20).
- Critério: clipes, busca e mapeamento de parâmetros.
- Decisões da auditoria cumpridas: AN02 (formato), AN03 (camadas e transição), AN08 (parâmetro
  que falta é listado e ignorado) e R05 (ligar por nome).

## Lacunas (`docs/g04/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| A animação guarda o uuid e a faixa do parâmetro daquele modelo: não sai de um personagem para outro; não há importar, exportar nem biblioteca | alta |
| A lista de animações não tem busca, etiquetas nem cobertura por modelo | média |
| Trocar de animação corta seco; não há camadas com peso nem transição | média |

## O que o rascunho define (`tools/g04_movimentos.py`)

- **Formato `anim/<nome>.ivtmov.json` v1:** nome, descrição, etiquetas, FPS como razão, duração em
  tiques, camada (substituir/somar e peso) e faixas por **id semântico** com valores
  normalizados (−1..1 ou 0..1) e as chaves da G03. `validar` reprova: versão desconhecida,
  referência a nó ou uuid, FPS que não divide o tique, id fora do catálogo, valor fora da faixa,
  chaves fora de ordem e modo de camada inválido.
- **Catálogo provisório (18 ids):** os papéis da D01, com os dois olhos separados. A H01 é a dona
  do catálogo; o conferidor reprova se a D01 tiver um id que ele não conhece.
- **Mapeamento:** liga por nome nas convenções do Live2D (`ParamAngleX`, `ParamEyeLOpen`…), do
  Inochi2D (`Head:: Yaw-Pitch`, 2D), em português e com termos em japonês. Dois candidatos não
  ligam nada e avisam (regra da E06). A escolha da pessoa vence o nome. Valores normalizados
  usam o padrão do parâmetro como neutro (bipolar com padrão fora do meio funciona) e a inversão.
- **Do modelo A para o B (AN08):** um movimento extraído de um modelo com nomes Live2D foi
  aplicado num modelo com nomes em português/Inochi2D, faixas diferentes (0–100, −45..45 com
  padrão 5), boca invertida e sem corpo. A única faixa listada como faltando foi
  `corpo.angulo_x`, e as outras deram o mesmo valor normalizado (diferença < 10⁻¹⁵).
- **Camadas (AN03):** substituir e somar com peso, presos na faixa. A transição é uma rampa suave
  de 0,25 s, sem salto maior que 0,02 por passo de 1/240 s. Um trecho constante (piscada, por
  exemplo) não esmaece: troca no meio da transição.
- **Busca:** por nome (prefixo), etiqueta e descrição, sem acento. Mostra a cobertura, isto é,
  quanto do movimento o modelo aberto consegue tocar, e pode filtrar por ela. O nome do arquivo
  sai do nome do movimento.

## Conferência (CI: passo "G04 (rascunho)")

`python tools/g04_movimentos.py`. Testes: `tests/foundation/test_g04_movimentos.py` (7).

## Fica para depois

- H01: o catálogo definitivo (ids, faixas e o campo no parâmetro que guarda o id, sem depender do
  nome).
- Painel Biblioteca e camadas no player em D, depois da P20.
- Movimentos de exemplo para a biblioteca inicial (com o R04/H02).
