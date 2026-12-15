# P17 — o leitor PSD do editor (psd-d), parte do Claude

- Data: 15/12/2026. Branch `claude/project-thread-477o7t`, CI 49624572050 (commit `3d16909`).
- Pedido do dono em 15/12 ("comece outra etapa que não precise dos testes"). A P17 é do Codex
  (`COORDENACAO-IA.md`; PR #21, branch `codex/p17-piloto-psd`, parada desde 14/12). Esta parte
  não mexe no branch nem nos arquivos dele: o piloto é só executado, a partir de uma cópia do
  commit `1fce819f`. A P17 continua `pendente` no plano; a conclusão fica com o Codex e o dono.
- Por que: o piloto compara ag-psd, PhotoshopAPI, PSD SDK e GIMP, mas não o **psd-d 0.6.3**
  (`9135f90b`, BASE.lock), que é o que o importador do editor (`source/creator/io/psd.d`) usa.
  Pela regra A07, trocar a ferramenta original exige mostrar o limite dela.

## Como

`tools/p17_psdd.py` (job `psd-p17`, Linux e Windows):
1. compila `tools/p17_psdd/psdd_ler.d` com o psd-d do BASE.lock, `-release -O` como o editor;
   o leitor segue o importador campo a campo (ordem, posição, `flags & Visible`, opacidade,
   `extractLayerImage`) e refaz a montagem dele (grupos, mistura, Composite, visibilidade);
2. roda o `benchmark.py` do piloto: ag-psd e PhotoshopAPI gravam 3 documentos cada (9 camadas
   com Unicode, nomes repetidos, posições negativas, fora da tela, 1 px, opacidades e ocultas);
3. lê cada PSD em processo separado, primeiro só a estrutura e depois completo;
4. compara com a referência do piloto (o mesmo `diff` dele);
5. grava com o ag-psd um PSD com o que o piloto deixou de fora: grupo, grupo oculto, grupo com
   Multiply, Multiply e Screen em camadas, Hue (fora da tabela do editor) e uma máscara de camada,
   mais o mesmo arquivo sem a máscara como controle.

## Resultados (iguais no Linux e no Windows)

| PSD | Compressão | psd-d |
|---|---|---|
| 3 do ag-psd | RLE | **exatos** (nome, posição, tamanho, opacidade, visibilidade e todos os bytes RGBA) |
| 3 do PhotoshopAPI | ZIP com predição | **o processo morre** ao extrair: Windows `0xC000001D` (instrução ilegal), Linux SIGILL |
| grupos com máscara | RLE | **o processo morre**: Windows `0xC0000005` (acesso inválido), Linux SIGSEGV; o controle sem máscara abre |

Montagem do PSD com grupos: caminhos, grupos e modos de mistura lidos certos; o grupo com
Multiply vira Composite, como o editor faz.

Dados: `dados/p17-psd-d/ci-49624572050-windows.json` e `-linux.json`.

## Achados

1. **ZIP derruba o editor.** O psd-d só conhece compressão crua e RLE; com ZIP (2 ou 3) cai num
   `assert(0)`, que no build de release vira instrução ilegal. O `catch (Exception)` do
   importador não pega: o editor fecha sem mensagem. O PhotoshopAPI grava ZIP por padrão; outros
   programas também podem.
2. **Máscara de camada derruba o editor.** A camada passa a ter 5 canais e o psd-d indexa fora
   do vetor ao montar o RGBA; no release, sem checagem, é acesso inválido à memória. Máscara é
   comum em arte real.
3. **Grupo oculto não esconde o que está dentro.** A peça recebe só a visibilidade da própria
   camada (`part.enabled`); a do grupo se perde.
4. **Mistura fora da tabela vira Normal sem aviso** (ex.: Hue).

Os quatro ficam travados no teste: se o psd-d ou o importador mudarem, o job reprova até a
caracterização ser revista. Vão para a decisão da P17 (Codex e dono) e para a C/J que mexer no
importador: no mínimo, recusar ZIP e máscara com mensagem em vez de cair, e levar a visibilidade
do grupo para as peças.

## Limites

Sem PSD de artista real (o piloto também não tem), sem Photoshop e Krita, sem 16 bits.
