# ADR-006 — Perfil recomendado adiado até a P19

Data: 02/12/2026. Estado: **adotada** por decisão do dono do projeto. Afeta a Q01 e a
pendência de auditoria Q01 ("máquinas reais de referência").

> Em 14/12/2026 a [ADR-008](ADR-008-perfil-recomendado-adiado-q12.md) passou a etapa-prazo do
> recomendado da P19 para a Q12. O resto desta ADR continua valendo.

## Contexto

A Q01 exige dois perfis de hardware reais, coletados por `tools/hardware_profile.py` e
aceitos por `tools/check_q01.py`: o **mínimo** e o **recomendado**. Todas as etapas
liberadas depois dela dependem da Q01, direta ou indiretamente: A06, P19, Q12 e Q09 pela Q03.

O PC do dono é um notebook Galaxy Book4 (Intel Processor U300, 5 núcleos, 6 threads, 8 GB,
Intel UHD Graphics, OpenGL 4.6). Ele é o perfil mínimo. O dono não tem hoje um segundo PC
mais forte. O perfil recomendado proposto prevê uns 6 núcleos e 16 GB.

Em 02/12/2026, o coletor foi rodado também com a opção "recomendado" no mesmo notebook.
O portão passou a recusar o mesmo hardware nos dois perfis.

## Decisão

1. A Q01 pode ser concluída com o perfil **mínimo** real registrado e o **recomendado**
   adiado. O adiamento fica em `docs/qualidade/metas.json` → `perfis_hardware` →
   `recomendado.adiado`, com esta decisão, a data e a etapa-prazo.
2. A etapa-prazo é a **P19** (benchmarks). Ela é a primeira que mede a meta M02 no PC
   recomendado ("CPU ≤25% e GPU ≤30% no perfil recomendado"). Q12, Q13, Q19 e Q20 dependem
   dela, então nenhuma chega ao lançamento sem o registro.
3. `tools/check_q01.py` faz cumprir a decisão:
   - só o perfil recomendado pode ser adiado;
   - o adiamento exige uma decisão existente no repositório e uma etapa-prazo válida;
   - a P19 não pode ser marcada concluída sem o registro;
   - quando o registro chegar, ele passa por todas as regras normais, inclusive a recusa do
     mesmo PC nos dois perfis.

## Consequências

- A pendência de auditoria Q01 fica atendida só em parte e continua `pendente` em
  `docs/plano/auditoria.json`. Esta ADR não altera o texto da auditoria.
- As medições da A06 usam só o perfil mínimo. Nenhuma meta é declarada calibrada para o PC
  recomendado antes do registro real.
- A meta M04 ("60 FPS no hardware de referência", P10/E01) continua sem perfil definido
  para a medição. A P10 deve dizer em qual máquina mede.

## Alternativas descartadas

- **Esperar um segundo PC antes da Q01:** manteria todo o plano parado sem prazo.
- **Recomendado só no papel**, com a ficha técnica de um modelo comercial: contraria a regra
  de evidência real da Q01, porque números de catálogo não são medição.
- **Usar o mesmo notebook nos dois perfis:** não distingue as metas do mínimo e do
  recomendado. O portão recusa isso.
