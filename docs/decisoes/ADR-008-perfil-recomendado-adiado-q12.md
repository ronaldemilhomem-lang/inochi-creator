# ADR-008 — Perfil recomendado adiado de novo, da P19 para a Q12

Data: 14/12/2026. Estado: **adotada** por decisão do dono do projeto (Ruty, no chat do projeto,
em 14/12/2026). Substitui o item 2 da [ADR-006](ADR-006-perfil-recomendado-adiado.md): a
etapa-prazo do perfil recomendado passa da P19 para a Q12.

## Contexto

A ADR-006 deixou a Q01 fechar só com o perfil **mínimo** (o notebook Galaxy Book4 do dono) e pôs a
P19 como prazo do perfil **recomendado**. O portão `tools/check_q01.py` recusa a P19 concluída
sem esse registro.

Ao começar a P19, em 14/12/2026, o dono continua sem um segundo PC mais forte. Runner de CI,
máquina virtual e nuvem não servem: o portão os recusa, e com razão, porque não representam o PC
de quem faz live.

## Decisão

1. A P19 fecha com as medições no perfil **mínimo** real: rastreamento, editor, envio ao OBS e
   memória, no notebook do dono, pelo método de `docs/qualidade/metas.json`.
2. A etapa-prazo do perfil recomendado passa a ser a **Q12** (performance), que depende da P19
   e já mede as mesmas metas. O registro vai em `metas.json` → `perfis_hardware` →
   `recomendado.adiado`, que agora aponta para esta ADR.
3. O portão não muda: só o recomendado pode ser adiado, a decisão tem de existir no repositório,
   e a etapa-prazo (agora a Q12) não pode ser concluída sem o registro.
4. A P19 entrega o pacote de medição pronto para rodar num segundo PC, sem mudança: quando um
   PC recomendado aparecer, basta rodar o mesmo pacote.

## Consequências

- A meta M02 no recomendado ("CPU ≤25% e GPU ≤30%") continua **provisória** até a Q12. A P19 só
  calibra a parte do mínimo ("CPU ≤50%"), a M01 e a M03 no mínimo.
- A pendência de auditoria Q01 continua `pendente`.
- A Q13, a Q19 e a Q20 dependem da Q12; então nenhuma chega ao lançamento sem o registro, como
  na ADR-006.

## Alternativas descartadas

- **Esperar um segundo PC antes de fechar a P19:** deixaria a P20 e todo o bloco B–J parados sem
  prazo.
- **Usar CI, VM ou nuvem como recomendado:** não é o PC de quem faz live, e o portão recusa.
