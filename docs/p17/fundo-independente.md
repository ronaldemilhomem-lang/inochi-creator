# P17 — Fundo independente em grupo mascarado

O piloto acrescenta DestinationOver ao fim da lista de modos do SDK fixado. O patch 0004 é específico da P17 e fica em avaliação na branch do piloto. A ADR-007 continua referente às correções da Q02.

O importador usa esse modo quando há uma pasta transparente na frente de uma ou mais camadas raster no modo Normal dentro de um grupo com máscara de exterior preto. A pasta precisa ter conteúdo compatível com a composição em uma superfície. O editor desenha as peças, aplica a opacidade da pasta uma vez e insere as camadas de fundo da mais próxima à mais distante. A máscara do grupo é aplicada por último.

O importador mantém as pastas aninhadas do fundo e a ordem das camadas no INX. A pasta da frente continua móvel quando uma pasta de fundo tem opacidade reduzida ou máscara raster. O importador incorpora a máscara e a compensação de sobreposição às texturas do fundo nas posições originais. Mover as peças do fundo entre si pode expor diferenças de cor. Uma pasta sem máscara com uma única peça pode transferir sua opacidade diretamente à peça se a composição superior permitir.

O fundo tem uma posição de desenho especial. Preserve o modo de mistura e a ordem relativos à máscara. Para projetos que utilizam esse modo, use um editor e um reprodutor com o patch. Leitores antigos podem rejeitar o modo ou exibir o fundo na frente das peças. Mantenha o PSD de origem. A interoperabilidade com outros leitores ainda precisa ser validada.

O teste deep-sibling verifica o fundo verde atrás de peças móveis durante a importação e após reabrir o INX. O teste deep-stack compara três camadas de fundo, duas semitransparentes, com a composição calculada na ordem do PSD. O teste deep-nested-stack compara sete capturas com as mesmas camadas distribuídas em duas pastas. O cenário deep-faded-back verifica a opacidade de duas peças sobrepostas no fundo. O cenário deep-masked-back acrescenta uma máscara deslocada e uma peça semitransparente. Ambos comparam duas amostras RGBA por captura com a composição calculada separadamente.
