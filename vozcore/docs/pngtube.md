# VozCore PNGTube

Expansão opcional do VozCore: um personagem feito de imagens PNG, que se mexe com a voz. Começa desligada. Liga em **Configurações, Expansão, PNGTube**.

## Desenho

```
microfone → motor vocal (C++) → SessaoDeVoz → Distribuidor ─┬→ conexão local e OBS
                                                            └→ ModuloVisual (C#) → fila → módulo visual (C++)
```

- **Uma captura só.** O módulo recebe a mesma leitura que já vai para o OBS. Ele não se liga ao motor e não usa nenhuma função de áudio.
- **Sem espera.** `vp_publicar` copia os eventos para uma fila sem travas e volta. Outra thread os usa no ritmo do desenho. Se a fila de 1024 eventos enche, a perda é contada.
- **Separado de verdade.** Desligado, nem a biblioteca C# nem a DLL são carregadas. O VozCore abre sem esses arquivos. Um erro na expansão desliga só a expansão.
- **Microfone parado.** Depois de 500 ms sem quadros o módulo considera a voz encerrada, para a boca não ficar aberta.

## Eventos do motor

| Evento | De onde vem no motor | Campo em `vp_evento` |
|---|---|---|
| Volume | `vz_quadro.rms_dbfs` | `volume_dbfs` |
| Atividade vocal | `vz_quadro.voz` | `voz` |
| Silêncio | `vz_quadro.em_pausa` | `silencio` |
| Frequência vocal | `vz_quadro.f0_hz` | `frequencia_hz` |
| Entonação | `vz_quadro.entonacao` e `inclinacao_st_s` | `entonacao`, `inclinacao_st_s` |
| Fonemas | `vz_quadro.palpite` e `vz_fonema` | `som`, `rejeitado` |
| Palavras e frases | `vz_palavra` | `palavra` |
| Confiança | `vz_quadro.confianca_do_palpite`, `vz_fonema.confianca` e `vz_palavra.confianca` | `confianca` |

**Limites do motor que valem aqui:**

- O fonema definitivo chega com 160 ms de atraso, e a confiança dele só vem quando ele termina. Para a boca, o motor também dá um palpite com 70 ms de atraso (etapa 5).
- Uma frase é cadastrada no Vocabulário como uma palavra. O motor a procura como uma sequência única de sons, sem pausa no meio.
- O reconhecimento em fala contínua acha cerca de 2 em cada 10 palavras de quem não treinou o programa ([relatório](relatorio.md)).

## Editor em árvore (0.12.0, R4)

- `EditorDaLila` mostra só os controles do item escolhido. Cada página é refeita quando muda o que ela depende, e o resto se atualiza no lugar.
- `EdicaoDoPersonagem` trabalha em um rascunho, com outro módulo de desenho por CPU e sem OBS. Salvar troca o personagem em uso de uma vez; cancelar apaga só o que o rascunho importou. O que não foi salvo é gravado à parte e oferecido na próxima abertura.
- `MontagemDaBoca` guarda os arquivos escolhidos por posição e só mexe nas posições que mudaram. A boca aberta do modo Simples e o E do modo Vogais usam a forma `Desconhecido`.
- `ReacaoRapida` junta uma expressão, um comando, uma animação e uma camada, com os mesmos IDs a cada edição. O motor não sabe que ela existe.

### Formato 2

| Onde | Campos novos |
|---|---|
| Personagem | `descricao`, `miniatura` |
| Animação | `duracoes` (ms de cada quadro), `vezes`, `inverso`, `suavizacao`, `quadrosDeEntrada`, `quadrosDeSaida`, `entradaId`, `saidaId` |
| Camada | `olhosSemi`, `olhosFechados`, `piscadaLigada`, `piscadaVezes`, `piscadaDuracaoMs`, `piscadaQuando` |
| Expressão | `personalizada`, `duracaoPelaAnimacao`, `comecar`, `terminar`, `enquantoValer`, `seJa`, `intervaloMs` |
| Comando | `perfil`, `condicao`, `duracaoMs`, `prioridade`, `encerrar` |

Um arquivo do formato 1 abre com o mesmo comportamento de antes. Abrir não grava. O primeiro salvamento guarda o original em `personagem.formato1.json`, e as imagens que só ele usa não são apagadas. A 0.11 recusa o formato 2, em vez de abrir pela metade.

### Palavras da expressão (0.13.0)

O campo **Palavra-chave** da expressão não guarda nada novo: `PalavrasDaExpressao` lê e escreve comandos de voz comuns, os mesmos da lista de comandos. A palavra continua citada pelo texto, então `Citados` troca o nome em todos os lugares: palavras, encerramento e condições. Um comando preso a outro perfil não muda. `Oficina.MudarEmTodos` aplica a troca também nas listas de desfazer, e `Estante.MudarTodos` nos personagens do disco e nos rascunhos.

### Botão e tecla da reação (0.14.0)

`tecla`, na expressão, é o número da tecla no Windows, com 256 para Ctrl, 512 para Shift e 1024 para Alt; zero é nenhuma. O campo é opcional e o formato continua 2. `vp_trocar_expressao` (ABI 4) liga a expressão sem duração e solta a do outro botão; na mesma, desliga. Ela ignora a condição de terminar e o prazo de quem a chamar pela voz, mas uma palavra de encerrar e **Parar reação** a tiram. `OpcoesDoPersonagem.ReacaoFica` falso usa `vp_ativar_expressao`, com a duração de sempre. Uma thread só para isso pergunta ao Windows pelas teclas a cada 10 ms (0.14.1); sem nenhuma tecla escolhida, ela dorme.

### Fala e piscada, partes com ativação (0.15.0)

`piscadaEFala`, na camada, diz se a piscada entra no lugar da fala (padrão desde a 0.15.1, seja qual for o tamanho da imagem) ou por cima dela. O valor `Automatico`, da 0.15.0, é lido como no lugar. Para o módulo vão `reveza` (a camada da fala), `revezaCorpo` (a do corpo separado, quando a piscada tem pelo menos metade da área dele) e `cobreAFala` (os olhos abertos também tapam a boca). Durante a piscada essas camadas não são desenhadas, mesmo com uma expressão trocando a boca, e a troca não tem mistura; com voz, a piscada para no mesmo quadro e nenhuma outra começa.

`noLugar`, na expressão (0.15.2), diz que a imagem, em uma camada só dela, entra no lugar do personagem: ao montar a cena, `Aparicoes.Trocas` esconde todas as camadas dele e as das outras expressões iguais. Nulo é de um arquivo antigo, e `Aparicoes.DeAntes` decide ao abrir.

### Trocar de personagem (0.16.0)

`vp_carregar_com_desenho` troca o personagem e o desenho de uma vez, sem um quadro com um no tamanho do outro. `tela_largura` e `tela_altura`, no desenho, são a tela que o OBS vê; zero usa a do personagem. `Oficina` guarda a do primeiro quando entra outro de outro tamanho (`MesmaTela`), então a saída não é anunciada de novo e a fonte do OBS não muda. As teclas ficam em `OpcoesDoPersonagem`, em `configuracao.json`, pelo Id do personagem.

`parte`, na expressão, é a camada que ela ativa; `soQuandoAtivar`, na camada, a esconde sem a expressão. O nome e as imagens da ativação seguem a camada (`Partes.EmDia`). Excluir a parte exclui a ativação, e uma parte sem ativação nunca fica escondida. O formato continua 2: uma versão anterior ignora os campos e mostra a parte sempre.

### Condições

Uma árvore de até quatro níveis, com 12 condições em cada grupo, juntas por `E` e `OU`. Estados (silêncio, fala, vogal, volume, outra na tela) valem enquanto acontecem. Acontecimentos (palavra, tecla, tempo, outra começou ou terminou) contam por `memoriaMs`, para combinar com os outros. A expressão começa quando a condição **passa** a valer, respeitando o descanso. Duas que chamam uma à outra são limitadas pelo mesmo descanso, sem laço sem fim.

### Imagens sob demanda

O começo de cada sequência, oito quadros, fica sempre pronto. O resto é lido até o limite de memória do modo; depois disso, outra thread lê os quadros pouco antes de aparecerem, e os que ninguém mostra saem. Se um quadro ainda não chegou, continua o anterior.

## Etapas

| Etapa | Estado |
|---|---|
| 1. Infraestrutura e eventos | Pronta |
| 2. Importar e gerenciar PNG | Pronta |
| 3. Animação por imagens completas | Pronta |
| 4. Motor gráfico | Pronto; **falta medir em uma placa integrada de verdade** |
| 5. Sincronização labial | Pronta e medida com vozes reais |
| 6. Expressões por palavras | Pronta e medida em fala contínua |
| 7. Camadas | Pronta |
| 8. Interface | Pronta; falta uma pessoa usando em um notebook comum |
| 9. OBS | Pronta e provada com o OBS de verdade |
| 10. Beta | Pacote pronto; não publicado |
| 11 a 19 | Feitas junto com as anteriores; ver abaixo |
| 20. Versão 1.0 | **Não publicada:** falta o teste em Windows 10 ou 11 comum, com microfone e placa integrada |

### Etapa 1: infraestrutura

- `pngtube/`: módulo em C++20, com ABI C própria e testes.
- `interface/VozCore.PngTube/`: ponte em C#.
- Os testes passam sons gerados por fórmula pelo motor e pelo módulo de verdade, e conferem que nada se perde, que todos os 35 sons atravessam sem mudar e que desligar no meio de uma leitura não derruba a análise.
- No Windows, a compilação automática analisa uma frase real do corpus LapsBM com a expansão ligada, compara a contagem de quadros e palavras dos dois lados, e repete com os arquivos da expansão apagados.

### Etapa 2: o personagem no disco

```
personagens/<id>/personagem.json            o projeto, com o número do formato
personagens/<id>/personagem.json.anterior   a versão do salvamento de antes
personagens/<id>/imagens/<sha256>.png       cada imagem uma vez só
```

- **Limites:** 8192 pontos por lado, 40 milhões de pontos e 64 MB por imagem; 1.000 imagens por personagem. O PNG é conferido por inteiro (assinatura, soma de cada bloco e fim) antes de ser aberto.
- **Trocar uma imagem** muda só o arquivo; posição, escala, animações e comandos continuam.
- **Arquivo estragado:** o programa usa o salvamento anterior. Ligações quebradas e valores absurdos são corrigidos ao abrir.
- **Levar para outro computador:** um arquivo `.vozpng`, que é um ZIP com o projeto e as imagens. Ao trazer, os nomes são conferidos, cada imagem precisa bater com o próprio resumo e nada do arquivo escolhe onde gravar.

### Etapa 4: o desenho

- **Placa de vídeo:** Direct3D 11 e Direct2D, na placa que gasta menos. Cada imagem vai para a placa uma vez; a cópia da memória é solta.
- **Processador:** o mesmo desenho, com instruções SSE2. Entra quando não há placa ou depois de três falhas seguidas dela.
- **Sem trabalho à toa:** se nada mudou, ou se ninguém está vendo, o quadro não é desenhado.
- **Conferido:** cinco cenas em três tamanhos, desenhadas dos dois jeitos no Windows. A maior diferença em um ponto foi 3 de 255. O Direct3D usado nesses testes é o que o Windows imita, porque as máquinas do GitHub não têm placa.

### Etapa 5: a boca

O motor já calculava, a cada 10 ms, a chance de cada som. A função nova só lê essa conta mais cedo: 70 ms depois do som, em vez de 170. O reconhecimento não mudou, e os testes dele são os mesmos.

| Situação (CETUC, pessoas que o motor nunca ouviu) | Forma certa | p, b e m com os lábios fechados | Trocas por segundo |
|---|---|---|---|
| Voz normal, 213 frases, 849 s | 66,9% | 76,3% | 12,9 |
| Lenta (0,7 vez) | 61,3% | 69,8% | 10,8 |
| Rápida (1,4 vez) | 64,0% | 63,6% | 14,8 |
| Suave (20 dB a menos) | 64,6% | 73,5% | 13,2 |
| Intensa (15 dB a mais, com estouro) | 64,5% | 66,7% | 12,7 |
| Com ruído | 61,2% | 71,7% | 13,1 |

- Atraso da boca em relação à voz: **70 ms** no motor e no módulo. Somam-se a captura, cerca de 10 ms, e até um quadro do desenho.
- Esperar 100 ms a mais só melhoraria a forma certa de 70,6% para 72,7%, antes da estabilização. Por isso o palpite.
- A velocidade, o volume e o ruído foram mudados por programa nas mesmas gravações; não são pessoas falando assim. As linhas lenta, suave, intensa e com ruído são de antes do último ajuste dos lábios, e usam metade das frases.
- A referência é o alinhamento automático da frase com o áudio, que nenhum foneticista conferiu.
- **Em dúvida**, a boca mostra a forma comum em vez de chutar. **Sem os sons**, ela segue o volume, que fecha nas quedas entre as sílabas.
- Repetir: `VozCore.ProvaDaBoca` e `validacao/boca.py`.

### Etapas 6 e 13: expressões e comandos

- **Gatilhos:** palavra do Vocabulário, até oito palavras em ordem, volume, tom ou entonação. Volume e tom são medidas; o programa nunca diz que a pessoa está com raiva ou triste.
- **Conflitos:** quando duas expressões mexem na mesma camada, vale a de maior prioridade e, no empate, a mais nova. A outra continua por baixo e volta se ainda tiver tempo.
- **Só quando dita sozinha:** o motor já sabia se a palavra veio entre dois silêncios, e agora diz isso (ABI 8). O comando pode exigir.
- **Palavras parecidas:** o editor compara os sons das palavras dos comandos e avisa, como "gato" e "pato".
- **Palavra dita sozinha:** para o personagem, basta 50% de certeza. No histórico e no OBS continua valendo a certeza das Configurações, 70% no padrão. Com pessoas que o motor não conhecia e sem treino, isso subiu os acertos de 19,0% para 26,9%, e palavras de fora do vocabulário aceitas por engano foram de 0,4% para 1,1%.
- **Teste de expressão:** a expressão em teste fica por cima das outras até a pessoa parar, mesmo falando ou editando (ABI 2 do módulo).
- **Comandos prontos:** socorro, vitória, dormir, obrigado e triste, criados com um clique.

**Medido em conversa de verdade** (`VozCore.ProvaDosComandos`): 213 frases de 25 pessoas do CETUC que o motor nunca ouviu, emendadas, 18,5 minutos. Sessenta comandos de uma palavra, só pela escrita, sem treino. Em 100 vezes uma dessas palavras foi dita.

| Certeza mínima | Achadas | Disparos errados por hora, com os 60 comandos |
|---|---|---|
| 50% | 26 | 25,9 |
| 60% | 21 | 9,7 |
| 70% (padrão) | 13 | 6,5 |
| 80% | 8 | 3,2 |
| 90% | 4 | 0 |
| 50% ou 70%, só quando dita sozinha | não se aplica: nenhuma foi dita sozinha | 0 |

Com seis comandos, a conta cai para menos de um engano por hora. O acerto é baixo sem treino; quem treina as palavras tem resultado melhor, como mostra a [etapa 5 do motor](etapas.md). **Falta** medir pessoas dizendo comandos de propósito.

### Etapas 7 e 15: camadas

Grupos (uma camada dentro de outra), ordem, máscara, ligação de movimento com força e atraso, ponto de giro, e troca de imagens por camada em cada expressão. Um personagem de imagem inteira é só um personagem de uma camada: não há dois caminhos no código. As bordas vazias de cada imagem são cortadas antes de ir para a memória.

### Etapa 8: interface

Nove abas com prévia ao vivo. Cada mudança é salva em um segundo e pode ser desfeita, até 200 vezes. A cada compilação, o Windows abre todas as abas com o exemplo simples e com o de camadas, em 1280 x 728, 1093 x 566 (escala de 125%) e 910 x 464 (150%), e reprova se houver texto cortado, controle sem nome ou personagem parado.

### Etapa 9: OBS

```
módulo visual → 3 texturas divididas na placa ──┐
              → ou 3 imagens na memória ────────┴→ fonte "Personagem do VozCore"
```

| Opção avaliada | Decisão |
|---|---|
| Plugin próprio com texturas Direct3D divididas | **Escolhida:** a imagem não passa pelo processador |
| Plugin próprio com memória dividida | **Escolhida como reserva:** quando não há placa ou ela não divide |
| Spout2 | Faz o mesmo que as texturas, com mais um plugin para instalar |
| Página no navegador do OBS | Abre um navegador inteiro para mostrar uma imagem |

- O protocolo está em `pngtube/include/vozcore/saida.hpp`, usado pelos dois lados. O nome só abre para a mesma conta do Windows, e o plugin confere cada número antes de usar.
- Se a placa do OBS não consegue abrir as texturas, ele pede a memória e tudo continua.
- Sem nenhuma cena mostrando o personagem, nada é desenhado.
- Fechar o VozCore, travar ou fechar o OBS, trocar a qualidade: tudo volta sozinho. O motor vocal nunca espera pelo OBS.
- Provado com `VozCore.ProvaDoObs`: OBS 30.0.2 no Linux, pela memória; OBS 33.0.1 e 31.1.2 no Windows, pelas texturas.

### Etapa 14: animação

Seis curvas, cinco efeitos de entrada e saída, sete movimentos que se somam, e modelos próprios guardados para todos os personagens.

### Etapa 16: desempenho

`VozCore.ProvaDoConsumo` usa o motor vocal com fala real, no ritmo real, e um personagem pesado: oito camadas de até 1080 pontos, seis bocas e movimento sem parar. Só pelo processador, em uma máquina virtual de 4 núcleos (Linux). As porcentagens são de **um** núcleo.

| Modo | Antes | Depois | Memória |
|---|---|---|---|
| Só a voz | 2,2% | 2,5% | 91 MB |
| Econômico, 480 pontos, 15 por segundo | +3,1% | +2,3% | +18 MB |
| Equilibrado, 720 pontos, 30 por segundo | +16,7% | +13,3% | +33 MB |
| Qualidade máxima, 1080 pontos, 60 por segundo | +64,1% | +47,6% | +44 MB |

**0.11.1 e 0.12.0**, medidas uma depois da outra na mesma máquina (Linux, 4 núcleos, 12 s cada, sem placa). Esta máquina estava mais lenta que a da tabela de cima; compare só as duas colunas.

| Caso | 0.11.1 | 0.12.0 |
|---|---|---|
| Só a voz | 2,6%, 82 MB | 2,7%, 84 MB |
| Econômico | +3,8%, 101 MB | +3,3%, 103 MB |
| Equilibrado | +20,0%, 117 MB | +18,0%, 124 MB |
| Qualidade máxima | +67,7%, 128 MB | +62,7%, 135 MB |
| Uma animação de 240 quadros de 720 pontos, 12 por segundo | +2,2%, **652 MB** | +8,0%, **298 MB** |

A sequência longa usa menos da metade da memória e gasta mais processador, porque os quadros são lidos de novo a cada volta. As diferenças nas outras linhas são pequenas para uma medida só.

No Windows Server 2022, a 0.12.0 usou, além da voz: Econômico 2,5%, Equilibrado 11,0%, Qualidade máxima 39,2% e a sequência de 240 quadros 5,3% de um núcleo, com 222 MB no total. Nenhum desenho atrasou.

O ganho da etapa 16 veio de misturar quatro pontos por vez e de pular as partes vazias também nas camadas giradas.

No Windows Server 2022, em outra máquina virtual de 4 núcleos e também só pelo processador (depois):

| Modo | Processador | Memória | Da voz ao desenho |
|---|---|---|---|
| Só a voz | 1,5% | 75 MB | |
| Econômico | +2,6% | +8 MB | 30 ms |
| Equilibrado | +10,1% | +24 MB | 15 ms |
| Qualidade máxima | +37,0% | +36 MB | 9 ms |

Nenhum desenho atrasou. Da voz ao desenho é só o tempo do desenho; a boca inteira leva cerca de 0,1 s.

**VozCore, PNGTube e OBS juntos**, na mesma máquina, com o OBS 33.0.1 gravando e transmitindo a 30 quadros por segundo com x264 por 5,1 minutos: VozCore 6,3% de um núcleo, OBS 94%. Foram 9.290 imagens do personagem, sem falhas e sem atraso, 57 de 57 frases ouvidas e nenhum som perdido. O personagem desse teste é pequeno (400 pontos).

### Etapas 11 e 19: auditoria e segurança

| Gravidade | Problema achado | Correção |
|---|---|---|
| Alta | Uma camada desenhada atrás do próprio grupo nunca carregava a imagem | A escala é calculada do grupo para dentro; teste novo |
| Média | O processador gastava tempo com partes vazias de camadas giradas | Ver etapa 16 |
| Baixa | Um teste dependia da velocidade da máquina | Reescrito |

- **Entradas hostis:** 20.000 personagens e 40.000 imagens sorteados e estragados, com ASan, UBSan e conferência de números que não cabem. Nenhuma queda. Uma amostra menor roda a cada compilação (`testes_invasao_pngtube`).
- **Arquivos `.vozpng`:** nomes, tamanhos e resumos conferidos; nada do arquivo escolhe onde gravar. Há testes com arquivo gigante comprimido, nome que sai da pasta e imagem trocada.
- **Memória dividida com o OBS:** o leitor recebe cabeçalhos sorteados nos testes e recusa os impossíveis.
- **Horas de uso:** `VozCore.ProvaLonga` passa fala real pelo motor com o personagem ligado e editado a cada frase, e reprova se a memória crescer.
- **Análise estática:** clang-tidy sem falhas, só avisos de estilo.

### Etapa 17: compatibilidade

- **Placa:** na falha, o desenho recomeça e, depois de três seguidas, passa para o processador. Isso é testado derrubando a placa de propósito.
- **Sem Direct3D 11:** vai direto para o processador.
- **O que falta:** nenhuma placa de vídeo de verdade foi usada. As máquinas do GitHub só têm a que o Windows imita.
