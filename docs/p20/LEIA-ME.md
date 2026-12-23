# P20 — rascunho do registro de dependências

A P20 segue pendente até o fechamento de P16–P19. A P15 já foi aceita
com transporte Spout2 por CPU. A sessão de 56 minutos registrou 100.566 quadros
e nenhuma falha de envio. A contagem de perdas do OBS ficou sem informação.
A I06 reúne os ajustes de desempenho. O transporte por textura na GPU é opcional.

- `registro.json`: cada dependência escolhida (ou rejeitada, ou plano B) pelas etapas P01–P19,
  com commit ou SHA-256, licença SPDX, obrigações, plano B e a etapa em que entra no produto.
- `tools/p20_registro.py`: confere o registro contra o arquivo de origem de cada etapa (commit,
  versão, licença e SHA-256 iguais), contra a política de licenças da P01
  (`docs/licencas/inventario.json`) e contra o estado das etapas no plano. O fluxo dedicado roda em cada envio para codex/p20-verificacao, nas alterações monitoradas da PR e por acionamento manual.

O registro cobre 26 itens. Há 10 escolhas de adoção, 2 algoritmos adaptados,
2 candidatas, 1 plano B, 2 alternativas, 5 rejeições e 4 itens exclusivos de teste.
As 12 dependências diretas da base formam uma entrada agrupada.

## Revisão dos pilotos

- P16. Rhubarb 1.14.0 e eSpeak NG 1.52 ficam restritos a testes. A
  [decisão registrada pelo Claude](https://github.com/ronaldemilhomem-lang/inochi-creator/blob/5ac927e352860c7a2efee756daeb3f6607007f24/docs/evidencias/etapas/P16-tempo.md)
  dispensa a votação. As medições sintéticas favorecem o método próprio de
  energia e formantes com detector de bilabiais. A verificação com vozes naturais
  e a integração no editor seguem para G06 e Q19. A P16 continua aberta no plano.
- A P17 usa **psd-d 0.6.3 sem patch** para a estrutura do documento.
  O editor decodifica os canais de imagem. O ag-psd 34.2.6 continua
  candidato à exportação, com PhotoshopAPI 0.9.1 como alternativa.
- P18: **FFmpeg 7.1.5** perfil LGPL compilado da fonte. A LGPL está em "exige avaliação" na
  política. O piloto usa dois executáveis separados. A decisão continua com o dono no G0.

Pendências que impedem pedir o G0 (aprovação do dono):
- P19: medição no notebook do dono;
- P16 a P18 precisam de fechamento no plano, com decisão sobre as candidatas de P17 e P18.
- FFmpeg: aprovar a LGPL nos termos da avaliação.

## Verificação automática

Execute `python tools/p20_registro.py --output build/p20.json` na raiz.
A saída 0 indica consistência. Com `--require-ready`, a saída 2 identifica
um registro consistente com pendências. A saída 1 indica inconsistência.

O relatório compara as 12 dependências diretas com BASE.lock e confere a origem,
a versão e o commit das 38 dependências DUB no inventário SPDX da P01.
O SBOM do produto final ainda precisa ser gerado.

A classificação proposta usa `antes_g0` para os itens que precisam de decisão
antes da aprovação e `depois_g0` para acompanhamento em etapa posterior.
Essa segunda categoria exige uma etapa aberta que dependa de P20.
As duas candidatas continuam pendentes antes do G0.
O relatório de prontidão não concede aprovação. A decisão continua com o dono.

## Conferência da base Windows em 17/12/2026

O verificador compara as 71 licenças concluídas e os campos de estado e distribuição
do inventário com o documento SPDX da P01. Também compara os SHA-256 de referência
de inochi-creator.exe, SDL2.dll e freetype.dll com o BASE.lock da A05. A comparação
é documental. A verificação dos binários do instalador depende do pacote final.

O campo `sbom_base` destaca os itens bloqueados na base (`imagem-banner` e
`marca-inochi2d`) e a decisão pendente sobre `runtime:msvc`. Conferir a remoção
ou substituição dos recursos bloqueados e registrar a decisão sobre o runtime
antes da distribuição. Esses dados históricos ficam separados das pendências do
G0 para que o inventário original continue auditável após a troca dos recursos.
Uma divergência entre documentos gera erro e impede sinalizar prontidão para G0.


## Origem dos arquivos dos pilotos

O teste cruza cada ZIP do Rhubarb com a URL e o SHA-256 registrados para
a plataforma. Para eSpeak NG e FFmpeg, confere os comandos de download e
de verificação do arquivo local correspondente. Para ag-psd e PhotoshopAPI,
confere o nome e a versão no comando de instalação. O teste lê o formato
atual de foundation.yml e pode exigir ajuste se os comandos forem reescritos.
Essa conferência documental não baixa nem executa os pacotes.

## Rastreamento do pacote P19

O verificador compara a versão do MediaPipe instalada na P11 e na P19 com
o registro da P20. Para cada modelo da P19, confere a URL e o SHA-256
pelo nome do arquivo. O rosto vem da P11. A pose lite e as mãos vêm da P12.
As variantes full e heavy da P12 ficam fora do pacote de medição.

## Fichas dos modelos em 22/12/2026

As páginas do Google para [rosto](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker#models),
[pose](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker#models)
e [mãos](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker#models)
indicam as fichas usadas abaixo. O registro guarda as URLs, os identificadores
de licença e os hashes publicados na data da consulta. A comparação usa os
manifestos da P11 e da P12, sem baixar os binários nos testes de rotina.

| Arquivo local | Ficha com licença Apache-2.0 | SHA-256 |
| --- | --- | --- |
| face_landmarker.task | [Rosto](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker) | Coincide |
| pose_lite.task | [Pose Lite](https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Lite) | Coincide |
| hand.task | [Mãos](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) | Coincide |
| pose_full.task | [Pose Full](https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Full) | Diverge |

### Comparação do Pose Full

A [execução 51108777862](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51108777862)
conferiu o pacote da P12 (versão 1, SHA-256 iniciado por `5134a3aa`) e o
da ficha (alias `latest`, iniciado por `4eaa5eb7`). Cada arquivo continha
apenas dois componentes. Os hashes de ambos os componentes descompactados
coincidiram entre as versões. Consulte [os hashes completos](pose-full.json).

A [orientação do projeto MediaPipe](https://github.com/google-ai-edge/mediapipe/issues/6355#issuecomment-5997480830)
e a ficha acima fundamentam a classificação documental. A
[consulta sobre a versão 1](https://github.com/google-ai-edge/mediapipe/issues/6438)
identifica o mesmo arquivo da P12. A auditoria de distribuição dos modelos
continua na J05. A variante Heavy fica fora da seleção. Nenhum modelo foi trocado.

Para repetir a comparação com rede, execute `python tools/p20_pose.py`.
Se o alias mudar, o verificador recusa o novo download e exige revisão.
O fluxo manual também repete a comparação. A verificação local de rotina
cruza os hashes salvos com o registro e a P12.

## Fonte da biblioteca MediaPipe

A P20 fixa a [revisão v1.3.0](https://github.com/google-ai-edge/mediapipe/tree/dd1d0716a979cc3c94803df6c65c0cde3c53726e)
usada como referência de versão na P11 e na P19. A P12 observou tentativas
de envio no pacote pronto. A [resposta dos mantenedores](https://github.com/google-ai-edge/mediapipe/issues/6291)
orienta compilar a biblioteca a partir do código para evitar a telemetria.

O arquivo `mediapipe/tasks/c/BUILD` permite que o alvo Windows copie uma
DLL pré-compilada. Para a I01, usar Bazel 7.7.0 e selecionar diretamente
`//mediapipe/tasks/c:mediapipe_source`. A revisão de `task_runner.cc` e das
regras de compilação mostrou que a fábrica pública de eventos cria
`TasksDummyLogger`, cujos métodos de registro descartam os eventos.

A CI obtém sete arquivos da revisão fixada e compara os hashes com
[mediapipe.json](mediapipe.json), normalizando CRLF para LF. A conferência
pode ser repetida sem rede com `python tools/p20_mediapipe.py CAMINHO`
sobre uma cópia Git local desse commit. Ela cobre apenas o trecho revisado.

A I01 deve compilar a DLL e testar os modelos locais com entrada sintética.
Na J05, verificar a origem do binário distribuído e monitorar as tentativas
de conexão, inclusive as que falharem, durante inicialização, rastreamento
e encerramento. A aprovação do G0 e a distribuição continuam pendentes.

## Importador PSD em 22/12/2026

A [execução no editor Windows](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51167811296)
do [PR #21](https://github.com/ronaldemilhomem-lang/inochi-creator/pull/21)
usou a biblioteca da base sem o patch experimental. O editor lê os canais
RGB de 8 bits, alfa e máscaras. As texturas de ZIP, ZIP com predição e
compressão mista coincidiram com a referência sem compressão. Cinco entradas
ZIP inválidas foram rejeitadas preservando o projeto aberto.

A P20 mantém o patch apenas no teste comparativo do leitor legado. A CI
confere os dois arquivos BASE.lock e os hashes do importador e dos testes
da revisão fixada em [psd.json](psd.json). Para repetir a conferência, use
`python tools/p20_psd.py CAMINHO` indicando uma cópia da revisão da P17.

O importador ainda precisa ser integrado pelo PR #21. A compatibilidade
com arquivos externos e a escolha do exportador continuam em avaliação.

## Exportador PSD com runtime privado

O [piloto Windows e Linux](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51183025584)
executou o adaptador da P17 como processo separado. A preparação copia o
executável do Node 24.24.0, o adaptador e os módulos para uma pasta temporária.
O adaptador roda pelo caminho absoluto, com PATH vazio, sem NODE_PATH e sem
busca global. A preparação usa rede. No Linux, a execução do teste usa um
espaço de rede isolado. O Python coordena o ensaio da P17.

Na [execução 51191720481](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51191720481),
a VM Windows Server 2022 confirmou uma conexão TCP de controle com o GitHub.
Uma regra temporária de saída do firewall bloqueou apenas o node.exe privado.
As sondas com o mesmo executável e endereço receberam EACCES imediatamente
antes e depois do ensaio. A remoção da regra restabeleceu a conexão.
A sonda não envia arquivos. Um timeout não comprova o bloqueio.

A exportação, a releitura e o controle de falha passaram com a regra ativa.
O teste demonstra que o adaptador funciona com a saída de rede bloqueada.
Ele não monitora todas as tentativas de comunicação nem isola o editor inteiro.
O bloqueio é aplicado somente na VM de CI do GitHub.

O PSD sintético RGB8 de 8 × 8 tem três camadas raster, grupo, nome acentuado,
camada oculta, deslocamento negativo e uma máscara de 16 pixels. O teste
confere a árvore, os 12 canais, a máscara e a composição pelo Pillow.
A classificação de incompatibilidade do leitor legado é esperada para a
máscara. A releitura deste caso no editor final continua pendente.
Sem a cópia local do ag-psd, a operação deve falhar e preservar o destino.

O lock fixa ag-psd 34.2.6, base64-js 1.5.1 e pako 2.1.0. A CI usa npm ci
sem scripts de instalação. A J03 deve ligar a saída de arte do editor ao
exportador. A escolha final depende do encerramento da P17 e da decisão do G0.
Nenhum binário é publicado pelo teste.

## Revisão documental do exportador em 22/12/2026

A [execução 51193979825](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51193979825)
produziu cinco avisos com os mesmos hashes no Windows e no Linux.
O [manifesto](avisos-psd.json) registra o commit do Node e os hashes dos
textos normalizados para LF. A CI verifica os arquivos antes e depois da
exportação e guarda uma cópia dos avisos como artefato por 14 dias.

| Componente | Evidência incluída em licenses |
| --- | --- |
| Node.js 24.24.0 | [LICENSE integral](https://github.com/nodejs/node/blob/5ce7963b998f5e944b6f18def1dbe23e7e2e164d/LICENSE), com 44 seções de terceiros |
| ag-psd 34.2.6 | Licença MIT do pacote instalado |
| base64-js 1.5.1 | Licença MIT do pacote instalado |
| pako 2.1.0 | Licença MIT e aviso Zlib do cabeçalho de lib/zlib/deflate.js |

O lock do npm fixa as três dependências JavaScript e a integridade dos arquivos
baixados. O script recusa módulos adicionais, versões ou licenças diferentes
e alterações nos textos. Os avisos são reunidos antes do teste sem rede.

O LICENSE do Node contém referências à GPL para aclocal.m4 e config.guess
na seção ICU, com exceções descritas no próprio arquivo. O ensaio conserva
o texto completo e copia somente o executável do runtime. A revisão não
atribui uma única licença a todos os componentes do Node. Na J05, confrontar
o binário e os arquivos efetivamente entregues com os avisos e o inventário
final. Esta verificação não aprova a distribuição nem encerra a P17.

## Auditoria do piloto de mídia Windows

A P18 chama ffmpeg.exe e ffprobe.exe em processos separados. A P20 verifica
a receita e o arquivo fonte 7.1.5 antes de compilar. Ela verifica as opções
efetivas em config.h e config_components.h, a identificação de licença dos
programas e a tabela de importações de cada executável. O perfil inclui
NASM e o parser GIF. Sem esse parser, o leitor do piloto falhou na
[decodificação LZW](https://github.com/ronaldemilhomem-lang/inochi-creator/actions/runs/51197033165)
apesar do sucesso anterior com o leitor externo.

A verificação usa o FFprobe recém-compilado para validar um GIF e um MP4
MPEG-4 Part 2 com áudio AAC. O artefato de revisão guarda inventário, hashes,
receita, licença e avisos por 14 dias. Ele não inclui os executáveis nem
substitui a entrega das fontes correspondentes.

### DLLs auxiliares no Windows

A CI consulta o pacman para confirmar o pacote UCRT64 de cada DLL e de seu
aviso original. O artefato guarda a ficha do pacote, o aviso, a versão e
os hashes SHA-256 da DLL e do aviso em cada execução.

| DLL | Pacote UCRT64 | Aviso |
| --- | --- | --- |
| libwinpthread-1.dll | mingw-w64-ucrt-x86_64-libwinpthread | libwinpthread/COPYING |
| libz-1.dll | mingw-w64-ucrt-x86_64-zlib | zlib/LICENSE |

O teste confere as importações dos quatro arquivos com objdump, recusa
dependências desconhecidas e executa os dois programas em uma pasta nova
com apenas as duas DLLs ao lado deles e PATH vazio. O Windows ainda fornece
as bibliotecas do sistema. As versões vêm do ambiente da execução e podem
mudar entre compilações. A revisão deve ser repetida para a versão distribuída.

### Fontes e componentes internos

A CI usa o [roteiro de reconstrução](RECONSTRUIR.md) do pacote de fontes.
O artefato p20-ffmpeg-7.1.5-fontes-windows reúne o arquivo original,
scripts, versões dos pacotes, avisos, configurações, comandos de ligação
e hashes durante 14 dias. Não contém executáveis do piloto.

A auditoria compara as 15 categorias do resumo de configuração com o perfil
revisado. Entre os componentes adicionais estão H.263, o parser AC-3 e o
multiplexador MOV. A presença do parser não implica um codificador AC-3.
Os comandos de ligação devem listar avcodec, avdevice, avfilter, avformat,
avutil, swresample e swscale. A lista indica os arquivos estáticos oferecidos
ao vinculador e não identifica cada objeto incorporado ao executável.

A [revisão da distribuição e recuperação do ZIP](DISTRIBUICAO-FFMPEG.md)
identifica a cópia preservada do piloto, os comandos de verificação e as
condições a conferir para a versão que chegar aos usuários.

### Pendências para distribuição

- Preservar as fontes e os avisos da versão final além da retenção da CI.
  Conferir as condições da forma de ligação escolhida usando
  a [orientação do FFmpeg](https://ffmpeg.org/legal.html) e o
  [texto da LGPL 2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html).
- Avaliar os codecs na E02. H.264 fica fora desta receita. A P18 e a decisão
  do G0 continuam abertas.
