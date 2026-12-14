# Q15 · Procedimento de resposta a relatos de segurança

O item Q09 do Plano Mestre define GitHub Security Advisories como canal privado, confirmação em até 72 horas, correção grave em até 14 dias e aviso público após a correção. O critério de conclusão exige publicar a política na branch padrão e testar o canal uma vez. [Plano Mestre, item Q09](https://github.com/ronaldemilhomem-lang/inochi-creator/blob/33b1dff86969dde367d6c8a77c0d57258673a3b5/docs/plano/auditoria.json)

## Preparação do canal

1. O proprietário define quem recebe e acompanha os relatos e verifica a entrega das notificações. O GitHub permite configurar notificações de relatos privados na página do repositório.
2. Em **Settings → Advanced Security** do repositório, abra a opção **Private vulnerability reporting** e habilite o recebimento. Os nomes dos menus podem variar conforme a configuração da conta.
3. Confirme como administrador que o endpoint `GET /repos/ronaldemilhomem-lang/inochi-creator/private-vulnerability-reporting` retorna `enabled: true`. Com uma conta autenticada sem acesso de manutenção, confirme que o botão **Report a vulnerability** aparece na página de advisories.
4. Publique o `SECURITY.md` na branch padrão quando o canal estiver disponível. Confirme que o link da política abre os advisories do repositório correto.

[Configuração do canal e das notificações no GitHub](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository)

## Fluxo de resposta

| Momento | Ação dos mantenedores |
|---|---|
| Recebimento | Registre em UTC a data do relato e atribua um mantenedor. Restrinja acesso ao relato, aos anexos e ao trabalho de correção às pessoas necessárias. |
| Até 72 horas do recebimento | Confirme pelo advisory privado que o relato chegou. Peça só as informações necessárias e indique quando haverá nova atualização. |
| Triagem | Determine o impacto, as versões afetadas e a gravidade. Registre a decisão no advisory. Caso a falha afete dependência ou fork de origem, coordene em privado com os responsáveis e combine a divulgação. |
| Falha grave confirmada | Trate 14 dias corridos desde o recebimento como prazo de correção. Prepare e teste a correção em ambiente restrito. Se o prazo estiver em risco, avise o proprietário e a pessoa que relatou, registre a mitigação disponível e informe a nova previsão em privado. |
| Correção disponível | Confirme que a atualização está acessível. Revise o aviso com versões afetadas e corrigidas, mitigação, instrução de atualização e crédito consentido. O proprietário aprova a publicação do advisory. |
| Encerramento | Confirme a notificação à pessoa que relatou e registre os prazos realizados e as ações pendentes. Mantenha dados sensíveis no histórico privado. |

## Teste de ponta a ponta

Use um relato controlado, identificado como **Teste interno do canal Q15**, sem dados de segurança reais. Combine a janela com o proprietário e use uma conta de teste autenticada que possa atuar como relatora externa ao projeto.

1. A conta de teste abre o link da política e envia o relato privado pelo formulário.
2. O mantenedor verifica a notificação e confirma o recebimento no próprio relato. A conta de teste confirma que recebeu a resposta e consegue acessá-la.
3. Uma sessão sem acesso ao relato verifica que o conteúdo privado permanece indisponível. O mantenedor fecha o teste em privado, com o motivo de teste de canal.
4. Registre data e hora UTC do envio, da notificação e da resposta, resultado da verificação de acesso e responsáveis envolvidos. Para a evidência no repositório, use apenas um resumo sem dados pessoais ou conteúdo do relato privado.

## Evidência inicial · 14/12/2026

- A API autenticada do GitHub respondeu `enabled: false` para o canal do repositório. A branch padrão informada pelo GitHub é `v0_8`.
- A política e o procedimento foram preparados para revisão. A ativação, o envio controlado e a publicação na branch padrão estão pendentes.
