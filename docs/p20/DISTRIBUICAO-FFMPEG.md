# Distribuição do piloto FFmpeg 7.1.5 no Windows x64

**Estado em 22/12/2026** — cópia de preservação conferida. A publicação no
produto depende de G0, E02 e da revisão da montagem final em J05.

## Identificação e recuperação

- [Execução 51222302952](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51222302952)
  no commit `68ae00b122eaf126537e0cf43d850aa4ec9d2a1c`.
- Artefato temporário 17617005919, preservado como
  `P20-FFmpeg-7.1.5-68ae00b.zip` fora da retenção do Actions.
- SHA-256 do ZIP de 11.110.007 bytes obtido dos metadados do GitHub
  `388ede1d05fbf7579b436930bbe2c01704c0d4c036d2c5e7ce4c65f1ef90bedc`.

Para conferir a cópia sem extrair ou executar o conteúdo, use Python 3
na raiz do repositório. A segunda chamada exige também os quatro binários
da execução original na pasta indicada.

```sh
python tools/p20_preservar.py P20-FFmpeg-7.1.5-68ae00b.zip
python tools/p20_preservar.py P20-FFmpeg-7.1.5-68ae00b.zip --binarios pasta-da-midia
```

Se houver divergência, interrompa o empacotamento. Para uma nova compilação
guarde outro pacote e outro registro de hashes, preservando a referência
anterior. Confira a [reconstrução](RECONSTRUIR.md) em ambiente limpo.
A cópia privada permite recuperação. Os destinatários precisam de acesso próprio.

## Conferências antes de distribuir

O piloto chama FFmpeg e FFprobe como processos separados. Os dois programas
usam bibliotecas estáticas do FFmpeg. A [orientação do projeto](https://ffmpeg.org/legal.html)
recomenda ligação dinâmica para aplicações que vinculam suas bibliotecas.
A revisão deste perfil considera a reconstrução dos utilitários completos
com suas bibliotecas modificadas, conforme as seções 4 e 6 da
[LGPL 2.1](https://spdx.org/licenses/LGPL-2.1-only.html). O perfil declara
LGPL 2.1 ou posterior. Reavaliar se o editor passar a vincular essas bibliotecas.

- [ ] Publicar o ZIP correspondente ao lado do instalador e da versão portátil,
  com acesso equivalente, sem depender de artefatos temporários ou de contas
  privadas. Testar o download como destinatário e conferir os hashes.
  Manter cópia independente e repetir a verificação após migrar a hospedagem.
- [ ] Incluir fontes completas dos utilitários e bibliotecas, scripts, opções,
  instruções e alterações da versão entregue. A receita atual usa a fonte
  original sem patches. Testar nova ligação após modificar uma biblioteca.
- [ ] Incluir COPYING.LGPLv2.1, LICENSE.md, créditos, avisos e localização das
  fontes na distribuição e informar o uso do FFmpeg na página de download
  e em Sobre. Conferir se os termos permitem modificação para uso próprio
  e engenharia reversa para depurar essas mudanças.
- [ ] Reproduzir integralmente libwinpthread-COPYING.txt com os binários.
  O arquivo contém os avisos do mingw-w64 e as condições da Lockless,
  incluindo restrição de endosso. Preservar zlib-LICENSE.txt e distinguir
  fontes modificadas das originais. Conferir as versões das DLLs entregues.
- [ ] Revisar também os componentes de suporte do compilador, incluindo
  a ligação com libatomic. Validar codecs e territórios em E02 antes da
  decisão de distribuição. Registrar evidências e responsável pela aprovação.

## Evidência de nova ligação e suporte do GCC

A CI gera mapas GNU ld dos dois programas originais. O artefato
`p20-mapas-religacao-windows` guarda os mapas, dados de origem do GCC,
hashes antes e depois e a lista de membros selecionados por arquivo.
Uma lista vazia em objetos.json indica que o mapa registrou a biblioteca
sem selecionar membros no cabeçalho. A seleção de um membro não comprova
que todas as suas seções permaneceram após a otimização.

Depois de guardar o pacote original, a CI insere uma mensagem em
`avutil_version()` na árvore temporária, recompila e exige que a mensagem
apareça nos dois programas. Confere a mudança dos três hashes, recodifica
o vídeo e verifica os dez quadros. O artefato de fontes não inclui essa
modificação nem os executáveis experimentais.

Para a distribuição, conferir a licença de cada arquivo efetivamente usado
e, quando aplicável, a [exceção de runtime do GCC](https://spdx.org/licenses/GCC-exception-3.1.html).
Verificar a cobertura de cada componente e a elegibilidade do processo de
compilação. O mapa sozinho não estabelece essas condições.
