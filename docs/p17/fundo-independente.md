# P17 — Fundo independente em grupo mascarado

O piloto acrescenta DestinationOver ao fim da lista de modos do SDK fixado. O patch 0004 é específico da P17 e fica em avaliação na branch do piloto. A ADR-007 continua referente às correções da Q02.

O importador usa esse modo quando há uma pasta transparente na frente de uma única camada raster normal dentro de um grupo com máscara de exterior preto. A pasta precisa ter conteúdo compatível com a composição em uma superfície. O editor desenha as peças, aplica a opacidade da pasta uma vez e insere o fundo atrás do resultado. A máscara do grupo é aplicada por último.

O fundo tem uma posição de desenho especial. Preserve o modo de mistura e a ordem relativos à máscara. Para projetos que utilizam esse modo, use um editor e um reprodutor com o patch. Leitores antigos podem rejeitar o modo ou exibir o fundo na frente das peças. Mantenha o PSD de origem. A interoperabilidade com outros leitores ainda precisa ser validada.

O teste deep-sibling verifica o fundo verde atrás de peças móveis durante a importação e após reabrir o INX. O cenário deep-blocked mantém o caminho anterior quando há duas camadas de fundo.
