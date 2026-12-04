# P05/R06 — evidências de prévia e cancelamento

Fonte validada: `176f2039682dadb60fa0a2bbe8d6705f82958400`, árvore
`dde6c101594b85e3e28c4231056472a3ad3d1275`.
[CI 47330692733](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/47330692733):
Linux e Windows aprovados. [PR #12](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/12).
Método: [SUAVIZACAO.md](../../../../../p05/SUAVIZACAO.md).

Por sistema: 51 prévias/restaurações, 152 comparações de fidelidade, 51 medições
de desvio visual, dez controles de protocolo; 89 testes P05 e 21 P04 aprovados.
Fundação: Linux 183; Windows 179 + quatro skips previstos. A campanha visual
anterior mantém suas 80 combinações/160 comparações aprovadas.

As **46 propostas reais foram recusadas**. O único aceite é um controle analítico
com defeito introduzido pelo teste; não é sucesso do solver. O controle de
interrupção também satisfaz geometria/orçamento, mas é cancelado por intenção do
teste. Todas as prévias são canceladas; não há aplicação automática nem UI nova.

## Arquivos e integridade

- `ci-linux/` e `ci-windows/`: `relatorio.json` e `host-Aka.json`/`host-Midori.json`
  mantêm os bytes dos dados numéricos originais; contêm métricas/decisões e
  coordenadas efetivamente avaliadas pelo SDK.
- `comparison-sheet.png`: bytes da prancha do CI. Colunas: antes, prévia,
  rollback. Linhas identificadas no campo `contact_sheet.rows` do relatório.
- `manifest.json`: revisões/árvores, tamanhos/SHA-256, digest do ZIP externo e
  conferência dos 154 PNGs. As 153 capturas individuais do relatório referem-se
  ao conteúdo do artefato externo, não a arquivos adicionais nesta pasta.
- `verificacoes.json`: resumo derivado e revisado do job, sem log completo.
- `local-resumo.json`: resumo derivado da execução local inicial, vinculado aos
  hashes do primeiro commit publicado. Registra o teste que detectou o metadado
  de versão alterado pela serialização e a correção no wrapper.

O INP recebe a versão canônica `v0.8.7`; o objeto original de teste mantém
`1.0-alpha` após cancelar. Ambas as versões ficam no resultado, e a igualdade de
estado inclui a preservação do metadado no objeto original. O controle interrompido
não persiste a prévia: somente os outros 50 casos exercitam essa persistência.
Todos os 51 exercitam persistência e recarga após restaurar a pose original.

Dados preservam seus bytes via `.gitattributes`; `BASE.lock` CRLF do checkout
Windows é identificado por hash, equivalente à conversão exata dos bytes LF.
Os ZIPs e logs integrais não são republicados; somente dados numéricos, capturas
licenciadas, hashes, versões e resumos revisados. Não há caminhos de usuário,
comandos completos, executáveis ou DLLs nesta pasta.

## Atribuição

**Design e rigging: seagetch.** Aka/Midori de
[Inochi2D/example-models](https://github.com/Inochi2D/example-models/tree/cd95dd00ddff63b1f7d2b84a19914c3c70d05945),
commit `cd95dd00ddff63b1f7d2b84a19914c3c70d05945`,
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/).
Capturas/geometria são adaptações de teste: partes isoladas, poses/pesos
artificiais, defeito controlado, material neutro e recorte/composição, sem
reamostragem. Não reproduzem o rig do artista. Scripts/testes próprios seguem
BSD-2-Clause. O original do artista permanece inalterado, conferido por SHA-256.

P05 continua em andamento; P06 não é liberada. Próximo: continuidade de pesos/
poses e restrições R08, com decisão documentada. Sem validação de UI, rig
original, FK/IK, Session, GPU física, instalador ou Windows limpo.
