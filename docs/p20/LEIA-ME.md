# P20 — rascunho do registro de dependências

**A P20 ainda não começou no plano** (`docs/dependencias.csv`: pendente). O validador do plano não
deixa iniciar uma etapa antes das predecessoras, e P15 a P19 ainda estão abertas: P15 e P19
esperam os testes do dono, P16 a P18 estão com o Codex. Em 15/12/2026 o dono pediu para seguir
sem esperar os testes; por isso este rascunho junta já o que as etapas concluídas decidiram. Ele
não aprova nada.

- `registro.json`: cada dependência escolhida (ou rejeitada, ou plano B) pelas etapas P01–P19,
  com commit ou SHA-256, licença SPDX, obrigações, plano B e a etapa em que entra no produto.
- `tools/p20_registro.py`: confere o registro contra o arquivo de origem de cada etapa (commit,
  versão, licença e SHA-256 iguais), contra a política de licenças da P01
  (`docs/licencas/inventario.json`) e contra o estado das etapas no plano. Roda no CI em todo push.

Hoje: 12 itens entram no produto (10 bibliotecas ou modelos, contando as 12 dependências DUB da
base como um, e 2 algoritmos reescritos), 1 plano B, 1 alternativa, 5 rejeitados e 1 só de teste (sem contar as candidatas da P16–P18). Todas as licenças estão na política aprovada; três
são MPL-2.0 (CDT, libigl, Eigen), com a obrigação por arquivo anotada.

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
  até a E02). **O dono aprovou a LGPL do FFmpeg em 16/12/2026** (ADR-004, `aprovacao_dono` no
  registro); a aprovação vale só para o FFmpeg.

Pendências que impedem pedir o G0 (aprovação do dono):
- P19: medição no notebook do dono;
- P16, P17, P18: etapas do Codex; ao fechar, as candidatas acima viram decisão;
- MediaPipe: a biblioteca do PyPI tenta mandar dados de uso; o produto precisa dela compilada do
  código, com commit fixado (I01/J05);
- modelos `.task` do MediaPipe: cobertura da licença do pacote (J05).

Quando P15–P19 fecharem, a P20 passa a `em_andamento`, o registro ganha as linhas do Codex e o
SBOM do produto, e o dono aprova o G0 (`gate_g0`).
