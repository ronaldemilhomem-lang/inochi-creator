# J05 — Auditoria de segurança (rascunho)

- Data: 19/12/2026. Branch `claude/project-thread-477o7t`. **A J05 continua `pendente`** no plano
  (depende da J04, da P20 e do G0).
- Critério: entradas, dependências, permissões e isolamento.

## O que foi feito (`tools/j05_seguranca.py`, passo na fundação)

Uma guarda que roda em todo CI, para a superfície de ataque só crescer com revisão:

1. **Fonte do editor.** Toda chamada que abre processo, mexe com rede ou abre link no sistema tem
   de estar em `docs/j05/permitidos.json`, com o motivo. Hoje são 14 chamadas:
   - 2 de processo (FFmpeg);
   - 6 de rede (endereços do rastreio);
   - 6 de link.

   Chamada nova sem revisão reprova. Entrada da lista que não acha mais a chamada também reprova.
   Links com texto fixo `https://` e as constantes `INC_*` passam sozinhos, e as constantes têm
   de ser `https://`.
2. **Dependências.** As 38 dependências do `BASE.lock` vêm de `https://`, fixadas por commit e
   árvore.
3. **Ações do CI.** Nos workflows desta linha (fundação e P15), toda ação externa é fixada por SHA.
   O teste confere com uma chamada nova de cada tipo, comentário e constante `http://`.

## Lacunas (`docs/j05/lacunas.json`)

| Lacuna | Prioridade |
|---|---|
| **O FFmpeg da máquina não é conferido.** O editor usa o que estiver ao lado dele ou no PATH; trocar esse arquivo já exige gravar nessas pastas. Proposta: preferir o FFmpeg do instalador, conferido pelo SHA-256 do registro P20 | baixa |
| **O rastreio escuta em todas as placas** (OpenSeeFace e VMC em `0.0.0.0`), mas só em compilação com `debug(InExperimental)`. O editor distribuído não tem essa tela nem abre a porta. Resolver antes de liberar o rastreamento: `127.0.0.1` por padrão e pareamento da I03 | baixa |
| **O .kra não tem limite de descompressão.** O kra-d expande cada membro do zip sem conferir o tamanho: bomba de zip | média |
| **Textura até 2 GiB, sem teto de quantidade.** Só vale o teto do imagefmt. Medido: zeros comprimem **1029:1** no deflate, então um .inx de 20 MB pode pedir ~20 GB. Proposta: 16384 px por lado e teto da soma por modelo | média |
| **Link de markdown sem filtro.** Os textos Sobre e de aviso abrem qualquer esquema (`file:`, programas registrados). Hoje o texto vem com o programa | baixa |

## Revisão de 22/12/2026

- **FFmpeg trocado (era alta): corrigido.** Era real: o editor chama o FFmpeg em toda abertura, só
  para listar codecs, e a pasta atual vinha na busca. Teste no Linux, com um `ffmpeg` plantado na pasta
  do projeto e uma entrada vazia ou `.` no PATH: a versão anterior rodou o plantado; a corrigida rodou o
  instalado. A regra também tem teste próprio (`creator.io.ffmpegpath`), que o CI roda no Windows.
- **Rastreio em `0.0.0.0` (era alta): menos grave do que estava escrito.** Só existe em compilação
  experimental. O programa `linux-full` não tem os textos do painel e não abre porta UDP, mesmo com
  `tracking_mode` gravado nas configurações. Código não mudado.

## Já coberto em outras etapas

| Entrada ou risco | Onde | Estado |
|---|---|---|
| .inp/.inx com tamanho estragado | Q02 (ADR-007): cada tamanho declarado é conferido contra o arquivo no SDK do fork | coberto |
| PSD com ZIP ou máscara derruba o editor (psd-d) | P17: patch `0001-zip-mascara-alfa` proposto, adoção na P20 | proposta |
| Celular na rede local | I03: consentimento, escuta só na placa da rede local, desafio por gesto | rascunho |
| `libmediapipe` do PyPI manda dados de uso para `play.googleapis.com` | P12: compilar do código na distribuição (P20/J06) | pendente |
| Licença do pacote `.task` do MediaPipe | P11: conferir cobertura | pendente |
| FFmpeg só LGPL, DLL separada | P20 e ADR-004 (aprovado pelo dono) | aprovado |

## Achado para a J06 (publicação)

Os workflows de publicação herdados do upstream usam ações soltas: 44 referências sem SHA, em 9
arquivos. Duas seguem um galho que muda sozinho:
- `thedoctor0/zip-release@main`;
- `manleydev/butler-publish-itchio-action@master`.

São esses workflows que rodam com os segredos de publicação. Antes de publicar, fixar tudo por SHA,
como na fundação.

## O que falta (quando a J05 começar de verdade)

- Fuzz do carregador do SDK e do importador de PSD/KRA no binário de verdade (Q02 já fez parte).
- Permissões do instalador (J06): sem administrador, pasta do usuário.
- Revisar o crash dump: o que vai no arquivo que o usuário é convidado a anexar numa issue pública.
