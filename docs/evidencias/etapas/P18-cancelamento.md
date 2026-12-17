# Etapa P18 — cancelar a exportação MP4/GIF (parte do Claude)

- Data: 16/12/2026.
- Branch: `claude/project-thread-477o7t`. A P18 é do Codex (PR #22 e branch
  `codex/p18-validacao-windows-modelos`). Esta parte usa uma cópia só de leitura do piloto, no
  commit `89fb69bdda475a08059e55b4f0e8f45e3dca9f3e`, e o mesmo FFmpeg 7.1.5 (perfil LGPL,
  compilado com o `build_ffmpeg.sh` do piloto e a fonte conferida pelo SHA-256 dele).
- O critério da P18 inclui o **cancelamento**, que o piloto deixou para a J01/J02. O Ruty pediu
  (16/12, 09:20) uma etapa sem os testes dele, e depois (09:21) que os problemas achados fossem
  corrigidos.
- CI: run 49767512873, job `cancelar-p18` (ubuntu-24.04 e windows-2022). Dados em
  `dados/p18-cancelar/`.
- **Estado da P18: continua pendente, com o Codex** (leitores no Windows, clipes longos e
  revisão de codecs na P20).

## Como foi medido

`tools/p18_cancelar.py` chama a função `encode` do piloto sem mudar nada nela. Ela exporta um
MP4 de 1280x720 a 30 FPS, com 300 quadros e áudio, e um GIF de 640x360 com 150 quadros. Em
cada exportação, a ferramenta cancela de quatro jeitos:

- **cancelar**: a pessoa aperta Cancelar com 40% dos quadros mandados (o aplicativo levanta
  uma exceção no laço);
- **parar de mandar**: o aplicativo para de mandar quadros com 40% e fecha a entrada do FFmpeg.
  É o jeito "educado" de parar um processo por pipe;
- **cancelar no fim**: a pessoa aperta Cancelar junto com o último quadro, e o FFmpeg é morto
  20 ms depois, enquanto fecha o arquivo. Foram 5 repetições, porque é uma corrida;
- **sem cancelar**: controle.

Cada caso rodou com o destino **ausente** e com um destino **que já existia** (uma exportação
anterior que a pessoa quer manter). A ferramenta confere:
- o destino: tem de ficar como estava;
- se sobrou arquivo na pasta;
- se o FFmpeg ainda está vivo;
- se a função avisou que não exportou;
- quanto tempo ela levou para voltar;
- quantos quadros tem o destino, quando ele mudou.

O mesmo teste roda na **versão corrigida** (`tools/p18_exportar.py`).

## Resultados (Linux e Windows iguais)

| Caso | Piloto do Codex | Corrigido |
|---|---|---|
| Cancelar no meio | ok: destino intacto, nada sobrando, FFmpeg morto, volta em 1–4 ms | ok, 1–4 ms |
| Parar de mandar | **destino trocado por um arquivo curto** (MP4 com 120 de 300 quadros, GIF com 60 de 150), e a função volta como se tivesse exportado | ok: `ExportacaoIncompleta`, destino intacto |
| Cancelar no fim (MP4) | **10 de 10 vezes o arquivo foi trocado** mesmo com o Cancelar apertado; no Linux local, só algumas vezes | ok 10/10: `Cancelado`, destino intacto |
| Cancelar no fim (GIF) | ok no Linux; 1 de 10 trocado no Windows | ok 10/10 |
| Sem cancelar | ok: MP4 em ~1,6 s, GIF em ~0,15 s | ok, mesmo tempo (+5%) |

Nos dois sistemas, nenhum caso deixou arquivo temporário na pasta nem FFmpeg vivo. A limpeza do
piloto (matar, esperar e apagar o temporário) funciona inclusive no Windows.

## Achados

1. **Parar de mandar quadros gera um vídeo curto e válido no lugar do certo.** O FFmpeg trata
   o fim da entrada como fim do vídeo. O piloto confere só o código de saída e o tamanho, então
   aceita o arquivo e apaga a exportação anterior. Na J01, qualquer caminho que interrompa o
   laço de quadros sem levantar exceção (um `break`, um erro tratado, uma janela fechada) cai
   nisso.
2. **Cancelar no fim é uma corrida que o piloto perde.** O MP4 com `+faststart` termina em
   poucos ms depois do último quadro. Se o Cancelar chega nesse intervalo, o piloto não sabe dele
   e troca o destino.
3. O `ffprobe` do perfil mínimo não conta os quadros de um GIF (`nb_read_frames` vazio). O piloto
   já usa o Pillow para isso; esta ferramenta também.

## Correção proposta (`tools/p18_exportar.py`)

A linha de comando do FFmpeg é a mesma do piloto. Mudam quatro regras:
1. Cancelar mata o FFmpeg e espera ele sair antes de apagar o temporário.
2. Os quadros mandados são contados. Se faltou algum, o arquivo vai fora
   (`ExportacaoIncompleta`).
3. O pedido de cancelamento é conferido de novo depois que o FFmpeg termina, logo antes de
   trocar o destino.
4. Os quadros gravados são conferidos pelo `-progress` do próprio FFmpeg antes da troca, que é
   um `os.replace` atômico na mesma pasta.

**Com a correção, os 32 casos da versão corrigida passam nos dois sistemas.** Fica como proposta para a J01/J02: a
branch do Codex não foi alterada.

## Como rodar

```sh
python tools/p18_cancelar.py --piloto <checkout do piloto em 89fb69bd> --ffmpeg <ffmpeg do perfil> \
    --ffprobe <ffprobe> --work <pasta> --output p18-cancelar.json
python -m unittest discover -s tests/foundation -p test_p18_cancelar.py
```

O comando falha se a versão corrigida falhar em qualquer caso ou se alguma das duas falhar sem
cancelamento. Os problemas do piloto são o achado e não derrubam o job.

## Relato do dono (16/12/2026, 21:47)

O dono exportou vídeo de um projeto real e informou **"vídeos ok"** na thread do projeto. O relato veio sem arquivo e sem duração ou formato, por isso não substitui a medição. Ele entra como evidência do teste com projeto real que a P18 pedia, para a decisão da P18 (Codex e dono).
