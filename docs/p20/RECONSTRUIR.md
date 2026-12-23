# Reconstruir o piloto FFmpeg 7.1.5 para Windows x64

O arquivo ffmpeg-7.1.5.tar.xz vem de https://ffmpeg.org/releases/ffmpeg-7.1.5.tar.xz.
A receita da P18 compila a árvore original sem aplicar patches. As opções
estão em build_ffmpeg.sh. A revisão da receita e os hashes dos executáveis
testados estão em inventario.json.

1. Extraia o pacote em uma pasta nova com caminho curto e sem espaços.
2. No MSYS2 UCRT64 atualizado, instale as ferramentas com o comando abaixo.
   Consulte pacotes.txt para comparar as versões com as usadas na CI.

   ```bash
   pacman -S --needed make diffutils tar xz mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-nasm mingw-w64-ucrt-x86_64-zlib mingw-w64-ucrt-x86_64-pkgconf
   ```

3. Entre na pasta extraída e execute `bash p20_reconstruir.sh`. A etapa
   confere as entradas e compila sem baixar fontes. Use uma pasta nova
   para repetir. O registro fica em reconstruido/compilacao.log.
4. Execute `reconstruido/ffmpeg-build/ffmpeg.exe -version` e
   `reconstruido/ffmpeg-build/ffprobe.exe -version` no mesmo terminal.
   Compare com ffmpeg.txt e ffprobe.txt. Para testar fora do terminal,
   coloque libwinpthread-1.dll e libz-1.dll de /ucrt64/bin junto dos dois
   executáveis e confira os hashes contra inventario.json.

O pacote inclui os avisos e os dados dos pacotes das DLLs. As ferramentas
e as DLLs são instaladas separadamente. Versões diferentes podem alterar
o resultado. Não há garantia de identidade byte a byte. Os arquivos de
configuração e linhas de ligação são registros da CI e contêm caminhos
da máquina de compilação. O script gera novos arquivos locais.
