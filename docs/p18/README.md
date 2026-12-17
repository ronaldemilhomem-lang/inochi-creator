# P18 · Piloto de exportação MP4 e GIF

Base `33b1dff86969dde367d6c8a77c0d57258673a3b5`. O piloto avalia E02 antes da integração na J01/J02. Usa uma animação 2D sintética com movimento, cores sólidas, transparência parcial e dois tons de referência no áudio.

- **MP4:** MPEG-4 Part 2 com áudio AAC mono a 48 kHz. Os quadros RGBA são compostos sobre fundo opaco antes de codificar. A avaliação cobre decodificação, dimensões, contagem de quadros, FPS, duração, sincronismo dos tons e PSNR RGB em três quadros por arquivo.
- **GIF:** paleta gerada em uma passagem e aplicada em outra. Cada passagem recebe os quadros pelo pipe e mantém um quadro de entrada por vez no gerador. A verificação usa Pillow quadro a quadro, com limiar alfa 128. O plano de GIF usa 24 e 30 FPS e a duração segue a resolução de centésimos de segundo do formato. O MP4 cobre também 60 FPS.
- As saídas são gravadas em um arquivo temporário ao lado do destino. O piloto troca o arquivo de destino depois que o processo termina com sucesso. A política de fila, recursos e cancelamento do aplicativo segue na J01/J02/Q12.

## Como repetir

Em Linux, use GCC, GNU Make, NASM (x86), cabeçalhos do zlib, Python 3.12, NumPy 2.3.5 e Pillow 13.0.0. Use FFmpeg e FFprobe do sistema para leitura de referência e GNU time para medir o processo de codificação. Em Windows, ainda é preciso validar a compilação e executar o mesmo piloto com o binário correspondente. O argumento de medição de RSS é opcional.

```sh
curl -fLO https://ffmpeg.org/releases/ffmpeg-7.1.5.tar.xz
sha256sum ffmpeg-7.1.5.tar.xz
tar -xf ffmpeg-7.1.5.tar.xz
bash tools/p18/build_ffmpeg.sh ffmpeg-7.1.5 /tmp/p18-build
python -m unittest discover -s tests/p18 -v
python tools/p18/pilot.py /tmp/p18-media --ffmpeg /tmp/p18-build/ffmpeg \
    --time-binary /usr/bin/time --with-4k
```

SHA-256 do arquivo-fonte usado: `de668509caf9e35e3cd162473441fdb29538c6d96ed080292b3cf9e6fc5d558f`. O diretório de saída recebe os arquivos, os hashes, os metadados e o relatório de verificação.

## Licença e compatibilidade

A compilação mínima do FFmpeg 7.1.5 declara LGPL 2.1 ou posterior e usa zlib para o PNG intermediário. O script fixa GPL, nonfree e version3 como desabilitados e usa componentes nativos do FFmpeg para codificar. Antes de distribuir, a P20 deve registrar os avisos, a fonte correspondente, a receita de compilação e os termos de redistribuição, além da avaliação dos codecs e das patentes aplicáveis. H.264 permanece pendente da decisão prevista em E02. O MPEG-4 Part 2 é a alternativa testada para MP4 e precisa de verificação nos leitores e plataformas alvo. [FFmpeg legal](https://ffmpeg.org/legal.html) · [Política do projeto](../decisoes/ADR-004-licencas-e-ativos.md)

## Resultado em Linux

Debian 13 x86-64, AMD EPYC 9V45. FFmpeg 7.1.5 com GCC 14, NASM 2.16.03 e dois threads de codificação. A medição é uma rodada curta. O tempo inclui a geração dos quadros do piloto. O RSS é o pico do processo FFmpeg. Para GIF, o tempo soma as duas passagens e o RSS é o maior pico entre elas.

| Arquivo | Duração | Tempo | RSS do FFmpeg | Tamanho |
|---|---:|---:|---:|---:|
| MP4 320×180 · 24 FPS | 2 s | 0,070 s | 12,3 MiB | 58.454 bytes |
| MP4 1280×720 · 30 FPS | 2 s | 0,426 s | 42,5 MiB | 339.156 bytes |
| MP4 1920×1080 · 60 FPS | 2 s | 1,979 s | 85,6 MiB | 1.098.020 bytes |
| MP4 3840×2160 · 60 FPS | 1 s | 3,500 s | 313,8 MiB | 2.038.233 bytes |
| GIF 320×180 · 24 FPS | 2 s | 0,035 s | 9,6 MiB | 48.338 bytes |
| GIF 640×360 · 30 FPS | 2 s | 0,101 s | 23,5 MiB | 125.698 bytes |

Os quatro MP4 mantiveram a contagem de quadros e a duração esperadas. O PSNR dos quadros amostrados ficou entre 36,47 e 44,02 dB, acima do limiar de 32 dB adotado para este clipe. Os tons de 440 e 880 Hz apareceram nas janelas previstas e o áudio começou no intervalo de 100 ms. Os 108 quadros de GIF preservaram a cor da área visível e a máscara alfa binária. O maior desvio acumulado de tempo foi 5 ms. Os quatro testes automatizados passaram. [Dados por arquivo](medicoes-linux.json)

O FFplay 7.1.5 do Debian abriu os seis arquivos em display virtual com áudio de teste via SDL e terminou com código 0 em todos. A checagem de áudio audível vem da análise PCM, pois o dispositivo virtual descarta a saída sonora.

Um controle com o mesmo código do FFmpeg compilado sem NASM usando `--disable-x86asm` produziu valores de crominância saturados na conversão RGB→YUV e cerca de 3,92 dB no MP4 320×180. A conversão com `-cpuflags 0` recuperou os valores esperados nesse controle. A receita medida usa NASM e passou a validação visual numérica. Esse achado vale para a combinação de compilador e CPU testada.

Faltam medição com projetos reais, clipes longos, validação de desempenho no notebook e reprodução no Windows. A integração ao exportador e a aprovação para distribuição seguem pendentes.

## Continuação — 16/12/2026

Esta revisão mantém o piloto isolado e acrescenta:

- Cancelamento por `threading.Event`, inclusive durante uma escrita bloqueada no pipe; o
  supervisor encerra o processo (grupo privado POSIX quando usado GNU time). O arquivo final
  só é substituído após sucesso e uma última conferência de cancelamento. Falha ou
  cancelamento preserva o arquivo anterior e remove os temporários. O callback de progresso
  recebe quadros entregues ao pipe, não quadros já codificados. Começar outro trabalho após
  a publicação não desfaz o arquivo final.
- Validação de dimensões/FPS/quadros, MP4 sem faixa de áudio, áudio WAV gerado em blocos de um
  segundo, e 4K a 24/30/60 FPS (clipes de 1 s). WAV RIFF tem limite de tamanho inerente ao
  contêiner; a J01 precisa usar uma entrada de áudio sem esse limite para a produção.
- Teste independente de sincronismo em 600 s a 30 FPS, com marcadores visuais e sonoros
  previstos em 1 s, 300 s e 599 s. Confere todos os PTS, 18.000 quadros, duração das duas
  faixas, desvio dos marcadores e picos RSS amostrados a cada 50 ms durante a codificação.
  A análise de PCM é uma ferramenta de teste, não parte do exportador.

```sh
python -m pip install numpy==2.3.5 Pillow==13.0.0 psutil==7.2.2
python -m unittest discover -s tests/p18 -v
python tools/p18/pilot.py build/p18-results/short --ffmpeg /tmp/p18-build/ffmpeg --with-4k
python tools/p18/long_sync.py build/p18-results/long --ffmpeg /tmp/p18-build/ffmpeg
```

O fluxo `.github/workflows/p18-media.yml` compila o FFmpeg 7.1.5 a partir da fonte com SHA-256
conferido (Linux GCC e Windows UCRT64), roda a suíte de testes, oito clipes de verificação e
o clipe de sincronismo de 10 minutos. O FFmpeg completo externo serve somente de leitor
independente. O workflow retém relatórios e clipes sintéticos, não distribui binários
nem homologa licenças. A instalação da toolchain e do leitor usa o repositório de pacotes
do runner; as versões e configuração do encoder aparecem no relatório,
mas a toolchain do workflow ainda não é um build de produção reproduzível.

Controle local adicional no Linux: FFmpeg 7.1.6 do sistema (GPL, **somente para testes**,
opção explícita `--test-only-encoder`). Não substitui a execução do perfil LGPL nem torna
esse binário elegível para distribuição. Os resultados desta rodada estão em
[medicoes-linux-continuacao.json](medicoes-linux-continuacao.json).

Ainda faltam comprovação do novo workflow no Windows, leitores nativos/plataformas alvo
com MPEG-4 Part 2, exportações com projetos reais, memória total do editor em 4K e revisão
P20 de distribuição/codecs/patentes. GIF tem alfa binário e duração quantizada a centésimos
de segundo; paletas podem reduzir cores de projetos reais. A política de fila e integração
com o renderizador continua na J01/J02. Não se calibra M03/M05/M09 para o hardware do dono
com este piloto sintético em CI.

### Proteção contra arquivos incompletos

Com base nos casos de cancelamento da PR #24, o piloto confere o tamanho de cada
quadro enviado e exige o último registro de progresso do FFmpeg com a contagem
esperada antes de substituir o destino. A paleta PNG gera apenas um quadro.
A saída de erro fica separada do progresso. O cancelamento é consultado de novo
antes da troca. A contagem informada pelo encoder não substitui a leitura de
qualidade por FFprobe feita nos testes de mídia.

Os testes incluem um produtor que entrega um quadro vazio após seis válidos
e um processo que retorna sucesso com relatório ausente, curto ou incompleto.
Para MP4, GIF e paleta, a simulação cobre destino ausente e preexistente.

### Validação independente antes da publicação (Codex)

O piloto agora verifica o arquivo temporário com o FFprobe antes de substituir
o destino. Exige leitura sem erros, contêiner, codec, dimensões, número de
quadros decodificados e faixas esperadas. No MP4 verifica também FPS, duração,
formato de pixel e, quando há áudio, AAC a 48 kHz e duração. No GIF verifica
repetição infinita e cadência com tolerância acumulada de 20 ms; a paleta PNG
é aberta e verificada pelo Pillow. Falha do leitor, timeout de 120 s ou
cancelamento durante a leitura preserva o destino anterior e remove temporários.
O tempo da verificação é registrado separadamente do tempo de codificação.
É uma proteção do piloto; a leitura completa pode adicionar custo em clipes
longos. O limite de 120 s precisa ser revisto para produção e o teste de
qualidade de imagem/áudio específico dos clipes continua separado.

Controle local: 14 testes aprovados, oito clipes verificados (incluindo 4K a
24/30/60 FPS), e 600 s com 18.000 quadros e desvio A/V de 0 ms nos três
marcadores. FFmpeg 7.1.6 de sistema, somente teste. Evidência:
[medicoes-linux-validacao.json](medicoes-linux-validacao.json).
O workflow do perfil candidato executará novamente a suíte em Linux e Windows.
