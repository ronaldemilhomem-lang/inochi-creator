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

## Correção proposta (16/12)

Pedido do dono em 16/12 ("faça as correções e me avise se tudo estiver nas conformidades").
O patch fica em `patches/psd-d/0001-zip-mascara-alfa.patch` (só `source/psd/parser.d`,
função `extractLayer`) e **não** entra no BASE.lock: a ferramenta aplica numa cópia do psd-d
(`p17_psdd.py --corrigido`) e o build oficial continua com o psd-d original. Adotar é uma linha
`patches` no BASE.lock (mecanismo da ADR-007), decisão da P17 (Codex e dono).

O que o patch muda:
1. **ZIP (2) e ZIP com predição (3)** são descomprimidos (`std.zlib`; na 3, soma da linha
   anterior byte a byte, 8 bits). Compressão desconhecida lança `Exception` em vez de `assert(0)`:
   o `catch` do importador passa a mostrar erro em vez de o editor fechar.
2. **Canais de máscara (-2 e -3) são pulados.** Eles têm retângulo próprio; ler com o tamanho
   da camada estourava os vetores. O importador não usa máscara, então nada se perde em relação a
   hoje.
3. **RGBA montado por tipo de canal.** Canal de cor que falta vira 0 e transparência que falta
   vira 255 (antes ficava 0 por causa de um `c == 4` que nunca era verdade, e o índice
   `INVALID` do `findChannel` lia fora da lista). Esse caso não tem PSD de teste próprio.

Resultado, CI 49775002384 (commit `e647e4f`), igual no Linux e no Windows:

| PSD | psd-d original | psd-d com o patch |
|---|---|---|
| 3 do ag-psd (RLE) | exatos | exatos |
| `nome-longo` do PhotoshopAPI (ZIP) | cai | **exato** |
| `camadas` e `limites` do PhotoshopAPI (ZIP) | caem | **pixels exatos**; a camada base sai 1 px deslocada, igual ao que o ag-psd e o próprio PhotoshopAPI leem do mesmo arquivo (é o escritor que grava assim) |
| grupos com máscara | cai | **abre**; as 6 camadas com os pixels gravados, inclusive a da máscara |

Os achados 3 (grupo oculto) e 4 (Hue → Normal) não mudam: são do importador do editor
(`source/creator/io/psd.d`), não do psd-d, e ficam para a C/J que mexer nele.

Dados: `dados/p17-psd-d/ci-49775002384-corrigido-{linux,windows}.json`.

## Relato do dono (16/12/2026, 21:47)

O dono testou a importação de um PSD real no editor e informou **"Importar ok"** na thread do projeto. O relato veio sem arquivo, sem o programa de origem e sem o tipo de compressão do PSD, por isso não substitui a medição. Ele entra como evidência do teste com arte real que a P17 pedia, para a decisão da P17 (Codex e dono).

## Limites

Sem PSD de artista real (o piloto também não tem), sem Photoshop e Krita, sem 16 bits.
