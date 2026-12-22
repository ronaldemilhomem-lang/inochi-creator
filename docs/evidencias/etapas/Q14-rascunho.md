# Q14 — Funciona sem internet (rascunho)

- Data: 21/12/2026. Branch `claude/project-thread-477o7t`. **A Q14 continua `pendente`** no plano
  (depende da J06, que está em rascunho, e da P20/G0). Pedida pelo dono em 21/12 ("Próxima
  etapa"), depois da oferta de rascunhar Q13, Q14 e Q17; não está com o Codex.
- Critério: "VM sem internet, modelos locais, sem downloads implícitos".

## 1. Fonte (`python tools/q14_offline.py`, todo CI)

Por cima da lista revisada da J05:

- **Os 18 `incOpenLink` do editor só rodam depois de um clique da pessoa**: botão, item de menu,
  link de texto, item clicado ou o callback de link do markdown, nas 3 linhas logo acima da
  chamada. Um link novo sem clique reprova.
- **Os 19 endereços `http(s)://` do código** estão em constantes `INC_*` usadas só por link, em
  argumentos de `incOpenLink` ou em texto para a pessoa ler. Nenhum vai para rede ou processo. Um
  endereço novo fora disso reprova, como um download de modelo.
- **As 6 chamadas de rede do editor são todas do rastreio**, no modo de teste e no painel de
  rastreio, que a pessoa liga.

## 2. Programa de verdade (`observar`, CI Windows, job windows-fork)

O editor do build é aberto vazio e com a Aka, uma vez com a internet livre e outra com a saída
bloqueada no firewall. Enquanto ele roda (até abrir e mais 12 s), o `netstat -ano` é lido a cada
0,25 s e toda conexão TCP e porta UDP do processo é guardada. Reprova se:

- houver conexão para fora do próprio computador;
- houver porta UDP aberta sem o rastreio ligado;
- o editor não abrir sem rede.

Antes de valer, a vigia passa por um **controle**: um processo pequeno que abre uma conexão TCP e
uma porta UDP locais tem de aparecer. Sem isso, "nenhuma conexão" poderia ser só a vigia cega.

### Resultado (CI windows-2022, commit `ce08694`, OpenGL por software)

| Rodada | Abriu em | Conexões do editor |
|---|---|---|
| Vazio, internet livre | 0,65 s | nenhuma |
| Aka, internet livre | 1,05 s | nenhuma |
| Vazio, saída bloqueada | 0,27 s | nenhuma |
| Aka, saída bloqueada | 1,05 s | nenhuma |

- Controle: a vigia viu o TCP e o UDP do processo de controle.
- O cache de DNS do Windows **não serviu** no runner: nem a consulta do processo de controle
  apareceu nele. Fica no relatório, sem valer como prova. Na VM da Q17, o certo é olhar o DNS
  pelo log de eventos do cliente DNS.

## Falta (para a etapa real)

- Rodar numa VM Windows limpa e sem placa de rede (Q17), com o instalador da J06 em vez do build.
- Ligar o rastreio no teste: hoje ele só confirma que a rede do rastreio não abre sozinha.
- Repetir quando entrarem o áudio (G05/AN05), a exportação (J01/J02) e os modelos de rastreio
  dentro do editor: hoje os modelos vão no instalador (J06), mas o editor ainda não os usa.
