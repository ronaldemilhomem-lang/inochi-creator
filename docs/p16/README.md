# P16 · Piloto de sincronização labial

Base `33b1dff86969dde367d6c8a77c0d57258673a3b5`. Avaliação do item AN07, que alimenta a G06.

O piloto compara Rhubarb Lip Sync 1.14.0 no modo fonético indicado para áudio em outros idiomas e um método acústico em Python/NumPy. O segundo usa um limiar de energia para pausas e estima os dois primeiros formantes por predição linear. Os centros de frequência são aproximados. O método acústico produz silêncio e cinco formas de boca, com cobertura limitada para consoantes. O Rhubarb também pode produzir fechamentos bilabiais (A), labiodentais (G) e a forma de L (H).

O painel de parâmetros e a timeline existentes no Creator são a referência para uma integração futura. O piloto mantém uma trilha JSON de intervalos em segundos que permite corrigir a forma, mover fronteiras e inserir intervalos. A aprovação do backend e o mapeamento para parâmetros do rig ficam para a integração. O Rhubarb é MIT e inclui avisos de terceiros no ZIP upstream. A auditoria de distribuição cabe à P20. [Documentação do Rhubarb](https://github.com/DanielSWolf/rhubarb-lip-sync/tree/v1.14.0)

## Executar

Com Python 3.12 e NumPy 2.3.5, eSpeak NG 1.52.0, FFmpeg e o executável do [Rhubarb 1.14.0](https://github.com/DanielSWolf/rhubarb-lip-sync/releases/tag/v1.14.0) da sua plataforma, rode na raiz do repositório.

```sh
python -m unittest discover -s tests/p16 -v
node --test tests/p16/test_timeline.cjs
python tools/p16/benchmark.py /tmp/p16 --rhubarb /caminho/para/rhubarb
```

A rodada sintética usa as 20 frases originais em `frases.txt`, com as duas vozes PT-BR do eSpeak (variantes m3 e f3), e acrescenta 150 ms de silêncio nas extremidades. A pasta de saída contém os WAVs, as duas trilhas de cada clipe, a prévia audiovisual `review.html` e `report.json` com métricas e hashes. Para gravar vozes reais, use as mesmas 20 frases em cada voz, salve `01.wav` a `20.wav` em duas pastas e execute com `--recordings pasta-voz1 pasta-voz2`. O FFmpeg normaliza os arquivos para WAV mono PCM16 a 16 kHz.

Para editar uma trilha, ajuste as entradas em `mouthCues` e mantenha intervalos contíguos de 0 até `duration`. Rode `python tools/p16/lipsync.py validate trilha.json` e carregue o arquivo editado na prévia do clipe correspondente. Os símbolos válidos são A–H e X, seguindo as formas do Rhubarb. A prévia usa desenhos esquemáticos.

### Incremento: candidato bilabial e edição da timeline

O detector proposto pelo Claude em `tools/p16_bilabial.py` (blob
`f76aaa43ae12792e5f142a38531bd23bf5c79069` da branch
`claude/project-thread-477o7t`, SPDX BSD-2-Clause) foi reaproveitado no piloto
como candidato opcional. Para preservar a comparação histórica, a opção padrão
continua sendo energia/formantes sem correção. Use:

```sh
python tools/p16/lipsync.py acoustic-bilabial entrada.wav trilha.json
python tools/p16/benchmark.py saida-p16 --rhubarb caminho/rhubarb --bilabial
```

O relatório indica qual candidato acústico foi utilizado. A comparação continua
com dois métodos por sessão; não misture resultados de candidatos diferentes.
Os ensaios sintéticos do Claude estão registrados em
[docs/evidencias/etapas/P16-tempo.md](https://github.com/ronaldemilhomem-lang/inochi-creator/blob/claude/project-thread-477o7t/docs/evidencias/etapas/P16-tempo.md).
O detector ainda pode confundir nasais como n/nh com m.

Na prévia `review.html`, selecione um intervalo, altere seu visema ou a fronteira
com o seguinte (em amostras de 16 kHz), divida na posição atual do áudio, una
intervalos adjacentes, desfaça edições e salve um novo JSON. Escolher outro
clipe/trilha reinicia a edição; salve antes de trocar. Importar JSON incompatível
é rejeitado. O arquivo original não é sobrescrito. A seleção de visema consulta
a posição de reprodução informada pelo áudio a cada renderização e usa limites
semiabertos, em amostras inteiras, em vez de acumular o tempo entre quadros.

Os testes de unidade simulam uma hora de posições de áudio com renderizações
irregulares, pausa, seek e retorno ao início; verificam a seleção da boca,
integridade da trilha, rejeição de operações inválidas e ida/volta JSON.
Isto não mede a latência de áudio do dispositivo, a composição visual real,
nem o relógio de saída do editor nativo (parte da G06). A comparação sintética
não substitui as duas vozes reais e os três avaliadores da P16. A avaliação
humana deve usar trilhas não editadas, antes de testar os controles de edição.

## Avaliação de coerência

Use os áudios gravados por duas pessoas e entregue a pasta de prévia a três avaliadores. Cada pessoa deve assistir às duas trilhas de cada clipe e registrar `avaliador,clipe,trilha,coerente,observacao`, com `coerente` em 0 ou 1. Considere coerente quando a boca acompanhar pausas, aberturas de vogais e fechamentos perceptíveis sem adiantamento ou atraso que distraia. Configure essa regra antes da sessão. Use as letras A/B da página e mantenha o método oculto durante a avaliação.

Depois das avaliações, A é energia/formantes nos primeiros clipes ímpares de cada voz (01, 03 etc.) e Rhubarb nos pares. B usa a ordem inversa. Calcule a porcentagem de votos coerentes por método sobre 120 avaliações por método (40 clipes × 3 pessoas). A meta inicial do plano é 80%. Registre erros comuns por fonema, voz e método e demonstre uma correção manual de fronteira e de visema em uma cópia da trilha. Para medir atraso audiovisual em relação à articulação, anote fronteiras de referência em clipes reais com imagem da boca e compare aos tempos da trilha. O início acústico nos WAVs mede somente o alinhamento inicial aproximado.

## Resultado inicial em Linux

Debian 13 x86-64, AMD EPYC 9V45, Python 3.12.14 e NumPy 2.3.5. Ambos os métodos produziram trilhas válidas nos 40 clipes sintéticos. Os tempos de processamento são por clipe, com inicialização do processo externo incluída no Rhubarb. Os percentis desta tabela usam interpolação linear. O desvio absoluto do primeiro visema mede a diferença em relação a um limiar de energia de referência de −40 dBFS a cada 10 ms.

| Medida | Energia e formantes | Rhubarb fonético |
|---|---:|---:|
| Processamento p50 / p95 | 16,65 / 19,87 ms | 629,69 / 633,01 ms |
| Desvio absoluto do primeiro visema p50 / p95 | 10 / 32 ms | 30 / 90 ms |
| Adiantamento mediano do primeiro visema | 5 ms | 30 ms |
| Número mediano de intervalos | 39,5 | 16 |
| Formas observadas | B–F e X | A–H e X |

O método acústico foi mais rápido neste lote e fez mais trocas. O Rhubarb cobriu mais formas de consoantes. A rodada sintética testa geração, temporização aproximada e cobertura da trilha. A superioridade visual em PT-BR e a meta de 80% ainda dependem das gravações e dos votos dos três avaliadores. Os tempos do Windows também estão pendentes. As métricas dos 40 clipes e os hashes estão em [medicoes-linux.json](medicoes-linux.json).

### Apuração offline

Após gerar a prévia com duas vozes reais, o responsável prepara uma pasta nova.

```sh
python tools/p16/votes.py saida-p16/report.json votos --preparar
```

Cada pessoa recebe um dos três CSVs e a prévia com os áudios. Preencha apenas
`coerente` (0 ou 1) e, opcionalmente, `observacao`. Preserve os nomes, o separador
vírgula, UTF-8 e o identificador de rodada. Reúna os arquivos e execute

```sh
python tools/p16/votes.py saida-p16/report.json votos
```

A apuração verifica o hash do relatório, a ordem da prévia e 240 votos únicos.
O alvo de 80% equivale a 96 votos entre 120 para cada método. O responsável
deve conferir a procedência das gravações e a participação de pessoas distintas.
A rotina não autentica as pessoas nem aprova a etapa automaticamente.


## Registro da decisão e robustez do piloto (16/12/2026)

A avaliação humana foi dispensada pelo dono, registrada pelo Claude no commit
`5ac927e352860c7a2efee756daeb3f6607007f24` em
[documentação da P16](https://github.com/ronaldemilhomem-lang/inochi-creator/blob/5ac927e352860c7a2efee756daeb3f6607007f24/docs/evidencias/etapas/P16-tempo.md).
As instruções de votação acima ficam disponíveis para G06/Q19; não há votos reais registrados.
Em vozes sintéticas, a medição independente do Claude (CI 49767512873) favoreceu energia/formantes
com o detector de bilabiais dele, integrado como candidato neste piloto Codex.
Foram 84/84 bilabiais fechadas, 2,3% de vogal fechada, 10/10 pausas e 0 ms de atraso mediano;
em vozes de conferência, 205/210 bilabiais. Isso mede o tempo do sintetizador, não a percepção
humana nem a reprodução do editor. A escolha proposta é o candidato acústico com bilabiais;
o Rhubarb continua disponível para comparação e não é adotado como método principal.
A G06 e Q19 ainda precisam verificar vozes naturais e sincronia audiovisual real.

O Claude registrou uma ocorrência de JSON truncado/inválido do Rhubarb no Windows, em
49715709913. O código Codex agora repete **uma vez** quando a sintaxe JSON é inválida,
com aviso e contagem de tentativas no relatório. Rejeita JSON com esquema inválido,
intervalos não finitos, booleanos, formas desconhecidas, duração divergente e lacunas.
Erros persistentes ou do processo são informados sem fabricar trilha ou trocar silenciosamente
de método. O relógio simulado e as trilhas de referência permanecem inalterados.
16 testes Python e 4 testes Node executados localmente; CI Linux/Windows em andamento após
publicação. A P16 permanece com o seu status no plano geral; nenhuma avaliação humana foi
declarada concluída. A aprovação e integração de produção não são modificadas por este piloto.

### Validação comum da trilha e da linha do tempo

O comando `validate` e a linha do tempo verificam os limites de cada posição
da boca em amostras do WAV de 16 kHz. Aceitam até 1 microssegundo de diferença
por arredondamento do JSON. Cada intervalo deve conter pelo menos uma amostra,
começar onde terminou o anterior e cobrir, com os demais, todo o áudio.
A validação preserva os tempos originais. No Rhubarb, o ajuste de até 10 ms
do fim do último intervalo ao WAV continua ocorrendo antes dessa verificação.

Os dois testes leem `tests/p16/sample_cases.json`. Esses casos verificam o
alinhamento dos dados. A sincronia percebida na reprodução real ainda depende
da integração do relógio de áudio.
