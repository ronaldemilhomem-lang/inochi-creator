# P20 — rascunho do registro de dependências

A P20 segue pendente até o fechamento de P16–P19. A P15 já foi aceita
com transporte Spout2 por CPU. A sessão de 56 minutos registrou 100.566 quadros
e nenhuma falha de envio. A contagem de perdas do OBS ficou sem informação.
A I06 reúne os ajustes de desempenho. O transporte por textura na GPU é opcional.

- `registro.json`: cada dependência escolhida (ou rejeitada, ou plano B) pelas etapas P01–P19,
  com commit ou SHA-256, licença SPDX, obrigações, plano B e a etapa em que entra no produto.
- `tools/p20_registro.py`: confere o registro contra o arquivo de origem de cada etapa (commit,
  versão, licença e SHA-256 iguais), contra a política de licenças da P01
  (`docs/licencas/inventario.json`) e contra o estado das etapas no plano. O fluxo dedicado roda nas alterações monitoradas da PR e por acionamento manual.

O registro cobre 26 itens. Há 10 escolhas de adoção, 2 algoritmos adaptados,
4 candidatas, 1 plano B, 2 alternativas, 5 rejeições e 2 itens exclusivos de teste.
As 12 dependências diretas da base formam uma entrada agrupada.

**Candidatas da P16–P18 (16/12/2026).** As etapas do Codex ainda estão abertas, mas o que elas
mediram já está no registro com a decisão `candidata`: versão, SHA-256, licença, obrigações,
plano B e etapa de entrada conferidos pelo verificador (contra o workflow, o BASE.lock e o próprio
arquivo do patch). Quando a etapa fechar, cada candidata vira `adotar`, `alternativa` ou
`rejeitada`; enquanto houver candidata, o G0 não fica pronto.
- P16: **Rhubarb 1.14.0** (MIT), plano B o método próprio energia/formantes + bilabiais;
  eSpeak NG 1.52 é só de teste (GPL).
- P17: **psd-d 0.6.3 com o patch** de ZIP/máscara (BSD-2) para ler; **ag-psd 34.2.6** (MIT) para
  gravar, com plano B PhotoshopAPI 0.9.1 (BSD-3, alternativa).
- P18: **FFmpeg 7.1.5** perfil LGPL compilado da fonte. A LGPL está em "exige avaliação" na
  política: a avaliação escrita está no registro (DLL separada, fonte e receita junto, sem H.264
  até a E02) e a aprovação é do dono no G0.

Pendências que impedem pedir o G0 (aprovação do dono):
- P19: medição no notebook do dono;
- P16, P17, P18: etapas do Codex; ao fechar, as candidatas acima viram decisão;
- FFmpeg: aprovar a LGPL nos termos da avaliação;
- MediaPipe: a biblioteca do PyPI tenta mandar dados de uso; o produto precisa dela compilada do
  código, com commit fixado (I01/J05);
- modelos `.task` do MediaPipe: cobertura da licença do pacote (J05).

## Verificação automática

Execute `python tools/p20_registro.py --output build/p20.json` na raiz.
A saída 0 indica consistência. Com `--require-ready`, a saída 2 identifica
um registro consistente com pendências. A saída 1 indica inconsistência.

O relatório compara as 12 dependências diretas com BASE.lock e confere a origem,
a versão e o commit das 38 dependências DUB no inventário SPDX da P01.
O SBOM do produto final ainda precisa ser gerado.

A classificação proposta usa `antes_g0` para os itens que precisam de decisão
antes da aprovação e `depois_g0` para acompanhamento em etapa posterior.
Essa segunda categoria exige uma etapa aberta que dependa de P20.
As quatro candidatas também aparecem entre as sete pendências anteriores ao G0.
O relatório de prontidão não concede aprovação. A decisão continua com o dono.

## Conferência da base Windows em 17/12/2026

O verificador compara as 71 licenças concluídas e os campos de estado e distribuição
do inventário com o documento SPDX da P01. Também compara os SHA-256 de referência
de inochi-creator.exe, SDL2.dll e freetype.dll com o BASE.lock da A05. A comparação
é documental. A verificação dos binários do instalador depende do pacote final.

O campo `sbom_base` destaca os itens bloqueados na base (`imagem-banner` e
`marca-inochi2d`) e a decisão pendente sobre `runtime:msvc`. Conferir a remoção
ou substituição dos recursos bloqueados e registrar a decisão sobre o runtime
antes da distribuição. Esses dados históricos ficam separados das pendências do
G0 para que o inventário original continue auditável após a troca dos recursos.
Uma divergência entre documentos gera erro e impede sinalizar prontidão para G0.
