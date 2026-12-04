# P05 — evidências numéricas e capturas reais

Fonte validada no CI: `00f076f1d920151e68bdba0ffae2c3781b168887`, árvore
`616618234ebac8d913c15406850eb34e3e97dceb`.
[Execução 47320445431](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/47320445431):
Linux e Windows aprovados. PR: [#11](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/11).
Método completo: [VISUAL.md](../../../../../p05/VISUAL.md).

Cada sistema: 80 combinações, 160 comparações M13 e 24 controles aprovados;
76 testes P05 e 21 P04 aprovados. Fundação: Linux 183; Windows 179 + 4 skips
previstos. Há achados de inversão/redução de influências descritos no relatório;
fidelidade aprovada não seleciona a política de pesos nem conclui P05.

## Arquivos

- `local-linux/`: relatório e PNG de uma execução local inicial, antes das
  correções Windows; manifest relaciona os hashes de fontes à revisão publicada.
- `ci-linux/` e `ci-windows/`: `relatorio.json` mantém os bytes do relatório
  numérico original; `comparison-sheet.png` mantém os bytes da captura composta.
  `verificacoes.json` é um resumo derivado dos resultados do job, sem logs completos.
- `manifest.json` em cada pasta: revisão/árvore, tamanhos, SHA-256 e, nos CIs,
  digest do ZIP externo e verificação dos 241 PNGs. Os caminhos das 240 capturas
  individuais no relatório referem-se ao conteúdo do artefato, não a arquivos
  adicionais publicados nesta pasta.
- `tentativas.json`: resumos das duas execuções Windows que falharam; não são
  contadas como validações aprovadas.

O ZIP CI completo e os logs integrais não são republicados. Relatórios novos não
contêm comandos completos nem caminhos de usuário/ambiente; somente dados numéricos,
revisões, versões gráficas, caminhos relativos dos artefatos e resumos revisados.
`BASE.lock` usa CRLF no checkout Windows; o manifest registra essa diferença de
bytes e a equivalência exata com os bytes LF do commit. Nenhum hash foi substituído.

## Atribuição das imagens

**Design e rigging: seagetch.** Aka e Midori, projeto
[Inochi2D/example-models](https://github.com/Inochi2D/example-models/tree/cd95dd00ddff63b1f7d2b84a19914c3c70d05945),
commit `cd95dd00ddff63b1f7d2b84a19914c3c70d05945`,
licença [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/).
Capturas adaptadas pelo laboratório InochiVTuber: Parts isoladas, material neutro,
pesos/poses artificiais, recorte e composição; não reproduzem o rig do artista.

Linhas das pranchas: VR01 (Aka/cabelo), VR02 (Aka/sobrancelha), VR03 (Midori/cabelo),
VR04 (Midori/olho). Colunas: identidade/manual, local/manual, local/harmonic,
local/harmonic reduzido para quatro. Nenhuma reamostragem ou imagem gerada por IA.
Scripts, testes e dados numéricos próprios seguem BSD-2-Clause do repositório.

Não há executável de produto, instalador, medição em GPU real, teste de Session
ou validação em Windows limpo neste pacote. Próxima tarefa: propostas de
suavização em arte real com comparação antes/depois e rollback no piloto P05/R06.
