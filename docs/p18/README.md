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
