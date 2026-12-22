# C01 — trocar texturas (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A C01 continua `pendente`** no plano
  (depende da B06 e da P20). Rascunho: levantamento do código e a regra de compatibilidade, antes
  de mexer no editor.
- Critério: preservar IDs e vínculos; prévia e desfazer. R12 (auditoria): proporção, contorno alfa,
  UV e topologia; 5%/20% só como limites iniciais; se incompatível, não destruir o rig original.

## O que já existe

Hoje há duas rotas de troca: o slot de textura do Inspector e a mesclagem de PSD/KRA. As duas
reaproveitam o mesmo nó, então o UUID da parte e os vínculos (parâmetros, deformadores, física)
continuam. Emissiva e bump de tamanho diferente do albedo são recusadas no Inspector.

## Lacunas (`docs/c01/troca-texturas.json`, presas ao código pelo `tools/c01_texturas.py check` no CI)

| Lacuna | Prioridade |
|---|---|
| Trocar o albedo aceita qualquer tamanho/proporção sem aviso nem prévia; a imagem estica na malha | alta |
| **Erro de índice**: o laço que limpa emissiva/bump usa `i` da fatia `[1..$]` a partir de 0, confere o albedo com ele mesmo e nunca confere o bump (**corrigido em 22/12/2026**, com aviso) | alta |
| Mesclar PSD troca a imagem sem conferir se combina com a malha (desde 22/12/2026 dá para desfazer) | média |
| Mesclar KRA: o mesmo | média |
| Albedo de outro tamanho apaga a emissiva em silêncio | média |
| `ex.msg[0..11]` falharia com mensagem de erro curta; conferido em 22/12/2026: não acontece hoje, a mensagem sempre traz o caminho do arquivo | baixa |
| Mesclagem com camada de outro tamanho: UV recalculada pelos vértices, imagem cortada/desalinhada sem aviso | média |
| Mesclagem troca só o albedo; emissiva e bump antigos ficam fora de lugar | média |

O desfazer dessas trocas já está na lista da B05 (`textura-slot`, `mesclar-psd`, `mesclar-kra`).

## Regra de compatibilidade (rascunho, `tools/c01_texturas.py`)

Mede três coisas entre a imagem velha e a nova; a maior decide:

- **proporção**: quanto largura/altura mudou;
- **contorno**: 1 − IoU das áreas não transparentes (a nova reamostrada para o tamanho da velha);
- **vértices fora**: parte dos vértices da malha que cai em área transparente da imagem nova
  (substitui "topologia" até a C06 ter o validador de malha).

| Risco | Classe | O editor faz |
|---|---|---|
| ≤ 5% | compatível | troca mantendo IDs, vínculos e UV; desfazer guarda a imagem velha |
| ≤ 20% | risco | prévia lado a lado e oferta de remapear UV (C02) |
| > 20% ou imagem toda transparente | incompatível | não aplica sem confirmação; rig original intacto |

Mesmo desenho em outro tamanho é compatível, mas marca `precisa_remapear_uv` para a C02.
Testes: `tests/foundation/test_c01_texturas.py` (11 casos sintéticos: mesma imagem, dobro do
tamanho, contorno 9% diferente, desenho trocado, proporção 2:1, vértices na área que sumiu, imagem
vazia, e a lista de lacunas). Os limites ficam em `heuristica` no JSON para recalibrar com modelos
reais.

## Proposta (depois da P20)

1. Um só `ivtTrocarTextura(parte, uso, imagem)` para Inspector, PSD e KRA: classifica, mostra
   prévia, registra um comando de desfazer com as texturas velhas (albedo e secundárias) e só então
   troca. Nada é liberado (`dispose`) antes de o comando sair do histórico.
2. Corrigir o `startsWith("unsupported")` (o índice foi corrigido em 22/12/2026).
3. Na janela de mesclagem, cada camada mapeada mostra a classe; as de risco/incompatíveis ficam
   desmarcadas até o usuário confirmar.
4. Aceite (R12): troca compatível mantém chaves; imagem diferente sinaliza risco; desfazer restaura
   tudo (imagem, secundárias e UV).
