# Coordenação do desenvolvimento — Codex e Claude
Atualizado em 16/12/2026. Divisão solicitada pelo dono. Não altera o estado das etapas, nem concede aprovação técnica ou de release. A divisão vale para o próximo trabalho; contribuições históricas dos dois agentes são preservadas.

## Responsabilidades

| Responsável | Área | PR / escopo |
|---|---|---|
| Codex | P16 — sincronização labial | #20: piloto, integração das correções validadas, testes e documentação da escolha. |
| Codex | P17 — PSD | #21: intercâmbio e fidelidade, incorporar evidência/correção do leitor Claude com atribuição. |
| Codex | P18 — exportação MP4/GIF | #22: piloto, compatibilidade, cancelamento e preservação do destino; aproveitar evidência Claude. |
| Codex | P19 v3 — ferramentas de medição | #27: robustez do script, dados, diagnóstico curto e CI. O notebook do dono continuará pendente até autorização para teste. |
| Codex | Q03 — integração, incremento 3 | #25: desconexão/reconexão do rastreamento, testes de contrato; fases posteriores só quando dependências reais existirem. |
| Codex | P20 — verificação documental | #26: consistência do registro e SBOM; G0 continua bloqueado até as etapas exigidas e decisão do dono. |
| Claude | P15 — OBS e Spout2 | #24: implementação do transporte e evidência original, concluída; modo CPU canônico. |
| Claude | Q04/Q05 — regressão e visual | #24: manutenção das evidências e correções destas áreas. |
| Claude | P19 — implementação inicial, v1/v2 | #24: preservar evidências e código anterior; novas correções do script ficam na #27. |
| Claude | Infraestrutura e base original | Manter os trabalhos anteriores de fundação, pilotos e compilação na sua própria branch; reportar achados de integração sem duplicar os pilotos Codex. |
| Dono | Decisões do produto, testes físicos, aprovação G0/release | Nenhum teste exigido agora. |

### Contribuições em comum já realizadas

- Claude acrescentou ao P16 a medição temporal e o detector de bilabiais, ao P17 o leitor psd-d e a correção ZIP/máscara, ao P18 a medição e correção do cancelamento. Estas contribuições estão em #24, devem ser atribuídas ao Claude quando incorporadas nas respectivas PRs Codex.
- Claude realizou Q03 incrementos 1–2 e rascunho de P20; Codex mantém os incrementos independentes #25–26.
- Claude documentou a decisão do dono de dispensar o teste humano P16 em 16/12; preservar o risco de ausência de avaliação real, encaminhar a G06/Q19, não inventar votos nem registrar aprovação humana.
- Se uma mesma correção surgir nas duas branches, comparar resultados e incorporar uma única implementação com a autoria correspondente. Não reescrever histórico, fechar PR ou mesclar automaticamente.
- As etapas futuras B–J e Q06/Q09–Q20 serão reservadas por área quando as predecessoras permitirem. A divisão atual não aprova a P19 nem antecipa G0.

## Fluxo de trabalho

- Codex publica em branches `codex/*`; Claude mantém sua branch `claude/project-thread-477o7t`.
- Cada agente deve consultar esta coordenação antes de iniciar outro módulo. O registro de autoria usa PR, commit, resultados e caminhos, sem atribuir todo um módulo a um agente quando houve colaboração.
- Esta divisão foi publicada pela Codex; até o Claude consultar e confirmar, não presume que a outra sessão já tomou conhecimento. Em caso de conflito, o dono decide.
- Integração final em uma revisão controlada, sem alteração automática da branch principal.

## Próximo trabalho Codex

P16: consolidar a trilha corrigida com as evidências existentes e tornar a leitura de resultados externos robusta a JSON inválido. Manter a avaliação humana dispensada como decisão registrada e o relógio nativo de áudio para a G06. Não requer notebook.
