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
base como um, e 2 algoritmos reescritos), 1 plano B, 1 alternativa, 5 rejeitados e 1 só de teste. Todas as licenças estão na política aprovada; três
são MPL-2.0 (CDT, libigl, Eigen), com a obrigação por arquivo anotada.

Pendências que impedem pedir o G0 (aprovação do dono):
- P15 (Spout2): teste de 1 h no PC do dono com OBS;
- P19: medição no notebook do dono;
- P16, P17, P18: etapas do Codex, que acrescentam as dependências delas a este registro;
- MediaPipe: a biblioteca do PyPI tenta mandar dados de uso; o produto precisa dela compilada do
  código, com commit fixado (I01/J05);
- modelos `.task` do MediaPipe: cobertura da licença do pacote (J05).

Quando P15–P19 fecharem, a P20 passa a `em_andamento`, o registro ganha as linhas do Codex e o
SBOM do produto, e o dono aprova o G0 (`gate_g0`).
