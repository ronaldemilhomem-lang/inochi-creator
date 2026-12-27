# Relatório para a versão 1.0

**A 1.0 ainda não pode ser publicada.** Falta um critério obrigatório: o teste em um notebook comum, com microfone e placa de vídeo de verdade, começou mas não terminou. A versão para continuar o teste é a 0.16.0 Beta.

## Critérios

| Módulo | Estado |
|---|---|
| Análise acústica | Aprovado, com limites em ruído forte |
| Fonemas, sílabas e palavras | Funciona; o acerto em fala contínua é baixo |
| Treinamento e perfis | Aprovado com gravações; falta alguém treinando com o próprio microfone |
| Captura do microfone | Aprovado com microfone virtual e 10 minutos com um físico; falta tirar e recolocar um físico |
| OBS | Aprovado nas versões 30.0.2, 31.1.2 e 33.0.1; a 33.0.3 funcionou no teste da pessoa |
| PNGTube: personagem, boca, expressões e camadas | Aprovado com fala real gravada; o desenho pela placa funcionou no computador da pessoa, **sem medidas ainda** |
| Interface | Aprovada; falta uma pessoa usando o Narrador |
| Segurança | Aprovada, com as limitações de [seguranca.md](seguranca.md) |
| Instalador e versão portátil | Aprovados no Windows Server 2022 e 2025; o instalador também no Windows 11 para ARM |
| Windows 10 e 11 x64 em notebook de 8 GB | **Em teste**: 10 minutos sem perder som; falta medir o consumo |

## Primeiro teste em um notebook comum (24/12/2026, com a 0.10.0)

Uma pessoa usou o programa no próprio computador, com o próprio microfone: Windows 11 (10.0.26200), 6 núcleos, 7,7 GB e OBS 33.0.3.

- **Relato dela:** o personagem apareceu no OBS e mexeu a boca com a voz, sem travar nem fechar enquanto ela falava.
- **Tela Diagnóstico, no fim:** 10 min 1 s analisados, sem interrupções, descartes, falhas ou reconexões. A análise do som levou 4,6 ms. O desenho foi pela placa de vídeo.
- **Consumo no momento da foto:** VozCore com 1,4% do processador e 501 MB; o computador inteiro com 19%. O microfone já estava desligado, então isso não mede o uso falando.
- **A investigar:** 501 MB é bem mais que os 174 MB das máquinas virtuais. Ainda não sabemos quanto disso é da placa de vídeo e quanto é do editor.
- **Falta:** o consumo falando em cada um dos três modos, uma gravação no OBS de 10 minutos confirmada, e tirar e recolocar o microfone.

| Achado | Correção na 0.10.1 |
|---|---|
| A expressão em teste sumia ao simular a fala | Ela fica até tocar em Parar |
| O personagem só reagia depois de abrir Início e iniciar | O microfone liga sozinho na tela do PNGTube |
| A palavra do perfil novo não trocava o rosto | A aba Palavras faz tudo em um lugar e diz o que falta; palavra dita sozinha é aceita com 50% de certeza |
| O plugin antigo do OBS não tinha a fonte do personagem, e nada avisava na tela do PNGTube | Aviso e botão Atualizar na própria tela |
| Interface complicada | Três abas à vista; o resto em Opções avançadas. Bocas A, E, I, O e U na primeira aba. Cada ajuste tem uma explicação |

Falta ela confirmar as correções. Os perfis, personagens e ajustes gravados pela 0.10.0 abriram iguais na 0.10.1, com dados criados pelo próprio programa.

## Novidades da 0.11.0

Menu inicial, Estúdio e **Criar personagem** no visual da Lila, com seis bocas ou duas, e reações por voz. As telas anteriores continuam.

| Conferido | Como |
|---|---|
| Lote fora de ordem, nomes duvidosos ou repetidos, PNG estragado, vazio ou de outro tamanho | Teste automático |
| Personagem antigo de duas imagens ganha reações e reabre igual | Teste automático |
| Coração de 3 s com a boca mexendo; "tchau" e "voltar"; botão de parar; intervalo; palavra no meio da frase; duas reações no mesmo lugar | Teste automático, com **palavras e fala simuladas** |
| Palavra já usada, edição cancelada, excluir sem apagar imagens nem palavras | Teste automático |
| Telas em 1366×768 com escala de 100, 125 e 150% | Fotos automáticas, sem texto cortado nem controle sem nome |
| Personagens, perfis e palavras da 0.10.0 | Dados criados pela 0.10.0 abertos na nova, sem mudança nos arquivos |
| Palavra dita por uma pessoa em um microfone de verdade, e a reação no OBS dela | **Ainda não testado** |

## Erro achado no uso da 0.11.0 (25/12/2026), corrigido na 0.11.1

Ao falar com a tela Início aberta e larga, apareciam "Recurso 'Roxo' não encontrado" e "Unable to cast object of type 'MS.Internal.NamedObject'". As duas mensagens são a mesma falha: o painel do OBS pedia uma cor que tinha mudado de nome. Os dados não foram afetados.

Os testes não pegaram porque a fala era tocada com a janela estreita, que esconde esse painel. Agora cada tela é aberta com fala tocando, em janela larga e estreita, e um teste confere se toda cor, ícone e estilo pedido existe.

## Atualização R4 (0.12.0)

A base foi a 0.11.1. O microfone, o reconhecimento, os perfis, o plugin do OBS e o editor avançado são os mesmos.

### O que mudou

- **Editor em árvore** no lugar da tela Criar personagem, com prévia sempre à vista, desfazer, refazer e recuperação do que não foi salvo.
- **Imagens:** corpo, olhos (abertos, semiabertos, fechados) e partes separados; importar, trocar, duplicar, renomear, ordenar, ver e conferir.
- **Animações:** tempo por quadro, número de voltas, inverso, ida e volta, quadros só de entrada e de saída, e término por tempo, por condição ou pelo fim da animação.
- **Piscadas** que não param a boca, com intervalo, repetição, momento e comando de voz.
- **Condições** com E e OU: silêncio, fala, vogal, volume, palavra, tempo, sorteio, tecla e outra animação.
- **Comandos de voz** em dez partes, com várias animações por comando, palavra de encerrar, perfil, condição, duração e prioridade próprias.
- **Suavização** por animação, com dissolver opcional.
- **Memória:** quadros lidos sob demanda.

### Como cada parte foi conferida

| Tipo de prova | O que cobre |
|---|---|
| **Teste automático, com imagem e voz simuladas** | 116 testes da interface e os do motor: quadros, piscadas, condições, comandos, partes, migração, recuperação, desfazer. Os do motor também rodam procurando erros de memória e de concorrência, e com milhares de arquivos estragados |
| **Telas abertas por um programa** | Todas as páginas do editor, com escala de 100, 125 e 150%, sem texto cortado nem controle sem nome |
| **Dados de versões anteriores** | Perfis, palavras e personagens criados pela 0.10.0, abertos na 0.12.0 pelo Wine, sem mudança nos arquivos do personagem e do perfil |
| **Consumo** | Comparado com a 0.11.1 em [pngtube.md](pngtube.md#etapa-16-desempenho) |
| **Windows, a cada compilação** | Instalador, versão portátil, OBS de verdade e fala gravada por um microfone **virtual**, no Windows Server |
| **Uma pessoa, com microfone e OBS reais** | **Ainda não testado na 0.12.0** |

### Erros corrigidos

| Erro | Quando aparecia |
|---|---|
| Uma animação longa ocupava a memória inteira de uma vez | Sequências com muitos quadros |
| A boca parava durante a piscada | Personagens de imagem inteira; agora os olhos podem ficar separados |
| Mudanças não salvas se perdiam se o programa fechasse | Tela Criar personagem |
| Trocar a ordem dos quadros não levava o tempo de cada um | Achado e corrigido durante a R4 |

### Limitações e pendências

- Atalhos do teclado foram testados só com teclas simuladas dentro do módulo. Falta apertar uma tecla de verdade com o OBS ou um jogo na frente. Um programa aberto como administrador pode esconder as teclas do VozCore.
- Sequências maiores que a memória reservada gastam mais processador, e em um disco lento um quadro pode durar mais que o previsto.
- O programa não cria imagens intermediárias: ou você desenha, ou usa Dissolver.
- Um personagem salvo na 0.12.0 não abre em versões anteriores. A cópia do original fica guardada.
- Movimentos, cor por cima, exportar e trazer de arquivo continuam só no editor avançado.
- Seguem de antes: consumo em notebook com microfone ligado, 10 minutos gravados no OBS, tirar e recolocar o microfone, e transmissão de horas.

## Trocar de personagem com uma tecla (0.16.0)

Ruty pediu para mudar de personagem apertando uma tecla, sem abrir o VozCore.

| O que mudou | Como foi conferido |
|---|---|
| Cada personagem pode ter uma tecla, e outra passa para o próximo. Elas ficam nas configurações, não no arquivo do personagem | Teste automático; na janela, com a tecla simulada dentro do programa |
| O personagem anterior continua na tela, no tamanho dele, até o novo estar pronto. Antes, com tamanhos diferentes, ele era refeito no tamanho do novo | Teste automático que lê a imagem que vai para o OBS |
| A tela que o OBS vê não muda com outro personagem: ele entra inteiro nela, no meio e no chão. Pode ser desligado | Teste automático que lê a imagem que vai para o OBS |
| Um personagem danificado não tira o que está na tela | Teste automático |
| No editor, estas teclas ficam desligadas | Na janela |

Medida no Linux, em uma máquina virtual, desenhando pelo processador, com dois personagens de 14 imagens de 1024 × 1536: 0,25 s na primeira troca, enquanto as imagens são lidas, e cerca de 2 ms nas seguintes, com elas ainda na memória. Falta medir em um notebook, e apertar a tecla de verdade com o OBS ou um jogo na frente.

## A expressão no lugar do personagem (0.15.2)

Depois da 0.15.1, Ruty relatou que algumas expressões ainda apareciam por cima da imagem que estava na tela, o que se nota quando os PNGs têm tamanhos diferentes. Toda expressão nova nascia "Por cima do personagem" e entrava dissolvendo.

| O que mudou | Como foi conferido |
|---|---|
| Expressões e reações por voz novas entram no lugar do personagem. Tudo o que é dele some, também partes criadas depois | Teste automático que olha as imagens na tela |
| A troca é na hora, sem misturar as duas imagens | Teste automático |
| Duas expressões assim não aparecem juntas | Teste automático |
| Um PNG de outro tamanho entra na altura do personagem e no mesmo chão. O tamanho e a posição podem ser ajustados | Teste automático; na janela, no Wine |
| Expressões de antes são acertadas ao abrir. As que têm menos de um quinto da área da imagem da fala, como uma gota, ficam por cima | Teste automático |

Animações personalizadas continuam por cima, porque servem para acenos, efeitos e objetos. O lugar pode ser trocado em cada uma. Os PNGs de Ruty não foram vistos.

## A piscada no lugar da fala (0.15.1)

Depois da 0.15.0, Ruty relatou que a piscada continuava por cima da fala. O personagem de Ruty não foi visto, então a causa exata no caso dele não está confirmada. Estes casos ainda mostravam as duas e foram corrigidos:

| Caso | Agora |
|---|---|
| A imagem da piscada tinha menos da metade da área do personagem | A fala some sempre. "Por cima da fala" é uma escolha da pessoa |
| Corpo em uma camada separada, e piscada do personagem inteiro | O corpo some junto |
| Piscada com mistura na entrada ou na saída | Troca de uma vez |
| Uma expressão que só trocava a boca | Dá a vez à piscada |
| Olhos abertos do personagem inteiro, com a pessoa calada | Também entram no lugar da fala |

Conferido nos testes automáticos do desenho, que olham as imagens na tela a cada 10 ms. Um personagem com olhos separados e sem a escolha feita perde a boca por um instante na piscada, até a pessoa escolher "Por cima da fala".

## Fala e piscada, partes e personalizadas (0.15.0)

Ruty relatou três problemas por voz e pediu um teste de todas as ferramentas.

| O que mudou | Como foi conferido |
|---|---|
| A piscada tapava a fala quando o PNG era o personagem inteiro. Agora as duas se revezam, e falar interrompe a piscada na hora | Testes automáticos do desenho; na janela, no Wine, com fala simulada |
| Olhos criados depois de um chapéu ou cabelo ficavam na frente dele | Pela leitura do código e nos testes das camadas |
| Cada parte adicional tem ativação por tecla, palavra-chave e botão na própria página | Testes automáticos; na janela, com a tecla |
| Animações personalizadas novas repetem até desligar, com entrada e saída perto do topo da página | Testes automáticos; na janela |
| Dizer de novo a palavra de uma animação que fica ligada a desliga | Testes automáticos |
| Uma parte e uma personalizada ficam ativas junto com a expressão do botão | Testes automáticos; na janela |
| O programa não percebia a pausa em volta da palavra gravada, depois de se adaptar à voz da pessoa. Agora também olha a queda do volume | Medido abaixo |
| Um clique antes da palavra recusava a gravação como saturada | Teste automático |
| Uma amostra separada, fora do treino, contava como gravada | Teste automático |
| Copiar uma expressão no editor avançado copiava também a tecla | Pela leitura do código |

**Palavras gravadas, "só quando dita sozinha", certeza de 50%:** a regra foi escolhida com os livros lidos e o LapsMail, e medida uma vez em 19 pessoas do CETUC que nunca tinham sido usadas.

| Medida | Antes | Agora |
|---|---|---|
| Certas, com até 5 amostras da pessoa (453 repetições) | 40,0% | 58,7% |
| Trocadas por outra palavra | 0 | 0 |
| Outras palavras aceitas por engano | 0,1% | 0,2% |
| Disparos errados em 1,47 h de fala | 0 | 0 |

São palavras recortadas de frases lidas, e não ditas de propósito em um microfone: o resultado em uso pode ser diferente. De uma pessoa para outra, varia de cerca de 1 a quase 8 em cada 10. Duas mudanças na adaptação à voz foram testadas e recusadas, porque melhoravam as vozes de ajuste e pioravam as de prova.

**Falta:** um microfone de verdade, e as teclas com o jogo ou o OBS na frente no Windows.

## Trocar a reação com um botão ou uma tecla (0.14.0)

O estúdio já tinha botões, mas só para testar: a reação sumia sozinha. A tecla existia só dentro das condições de uma animação.

| O que mudou | Como foi conferido |
|---|---|
| O botão troca a reação e ela fica até apertar de novo ou apertar outro | Testes automáticos do desenho; na janela, com o botão do estúdio |
| Uma tecla para cada reação, escolhida ao lado do botão | Testes automáticos e na janela, com a tecla simulada dentro do programa |
| Reação só com tecla, sem palavra | Testes automáticos |
| Uma tecla do personagem não faz mais nada na janela do VozCore, como F5, que desligaria o microfone | Na janela, no Wine, com F5 |

No Wine, a tecla apertada de verdade trocou a reação com o VozCore na frente e também com o Bloco de Notas na frente. **Falta:** o mesmo no Windows, em um computador comum, com o jogo ou o OBS na frente.

## Correções das novidades (0.14.1)

Ruty avisou de vários erros, principalmente nas telas novas. Usamos o programa como uma pessoa usaria, do primeiro uso à gravação, e revisamos o código dessas telas.

| O que acontecia | Agora | Como foi conferido |
|---|---|---|
| Rolar a página com o ponteiro em cima de uma lista trocava o que estava escolhido, ligava outra palavra ou abria a pergunta "palavra em uso" | A lista fechada não muda; quem rola é a página, em todo o programa | Na janela, na conferência automática |
| No estúdio, os botões desciam quando a reação aparecia, e o segundo toque caía em outro | Os textos que crescem ficam embaixo dos botões | Na janela, na conferência automática |
| Dentro da expressão, "Diga a palavra" e os erros da gravação apareciam no fim do quadro, fora da vista | Aparecem no cartão da palavra | Na janela, sem microfone |
| Ao gravar, o botão encolhia e o **Tirar** ia parar embaixo do ponteiro | O tamanho não muda | Na janela |
| Em **Palavras e voz**, uma palavra desligada parecia ligada, e a mesma palavra aparecia em duas expressões | Diz **desligada** e tem o botão **Ligar** | Na janela e em teste automático |
| **Testar**, em **Palavras e voz**, prendia a reação na tela e no OBS, sem prévia nem botão para parar | O botão vira **Parar o teste**, há uma prévia, e sair da tela solta a reação | Na janela, na conferência automática |
| Escolher uma tecla já usada tirava a tecla da outra reação sem avisar | Pergunta antes | Na janela |
| A tecla era ignorada em certos momentos. Com a dica de um botão aberta, 0 de 20 toques valiam | Quem olha as teclas é uma thread à parte, a cada 10 ms: 20 de 20, também com toques de 10 ms | No Wine, com toques de verdade, antes e depois; no Windows ainda não |
| Uma tecla de letra trocava a reação enquanto a pessoa escrevia no próprio VozCore | Em um campo de texto daqui, só valem F1 a F24 e as com Ctrl ou Alt | No Wine, digitando em Palavras e voz |
| Segurar o Enter ao escolher a tecla escolhia o próprio Enter | A repetição não conta | Só pela leitura do código |
| Com **Ficar até eu apertar de novo** desligado, uma reação sem duração não saía pelo botão | O segundo toque tira | Teste automático |
| O ensaio do editor não seguia essa opção | Segue | Teste automático |
| Uma expressão sem imagem, como as das palavras prontas, não tinha onde receber uma, e mudar o lugar dela escondia a personagem | Botão **Escolher imagens** | Teste automático |
| Gravar com o microfone pausado dava erro, e gravar fazia o programa esquecer que a pessoa tinha desligado o microfone | Volta a ouvir só durante a gravação e deixa como estava | Só pela leitura do código; falta um microfone de verdade |
| Trocar de perfil deixava na tela o resultado da gravação de quem saiu | Some | Só pela leitura do código |

**Falta:** saber se estes eram os erros que Ruty viu, e gravar com um microfone de verdade.

## Palavras e perfis juntos (0.13.0)

Escolher a palavra de uma expressão exigia passar por Vocabulário, Treinamento e Comandos, e mudar um nome desligava comandos sem avisar.

| O que mudou | Como foi conferido |
|---|---|
| Campo **Palavra-chave** na expressão, com todas as palavras cadastradas | Na janela: uma palavra criada fora aparece na página aberta, e escolher já a liga |
| Mudar o nome de uma palavra ou de um perfil atualiza todos os personagens, os rascunhos, o OBS e o que ainda dá para desfazer | Testes automáticos; na janela, com o personagem em uso |
| Tela **Palavras e voz**: quem fala, as palavras e o que cada uma mostra | Na janela, em 100%, 125% e 150% |
| Um toque grava até cinco amostras boas | Testes automáticos, com gravações simuladas |
| Trocar de perfil mantém as palavras do personagem; falta só gravar | Na janela |

O formato do personagem não mudou. **Falta:** gravar com um microfone de verdade.

**Reconhecimento:** o programa olhava a pausa depois da palavra cedo demais e quase nunca percebia que ela tinha sido dita sozinha. Corrigido. Com pessoas que ele nunca ouviu, os acertos entre pausas foram de 12,7% para 35,3%, sem mais disparos errados no meio das frases. Continua perdendo a maioria. Números em [etapas.md](etapas.md).

## Revisão da R4 (0.12.1)

Releitura do editor e do módulo do personagem, à procura de erros. Os que estão marcados com "sim" têm um teste automático que falhava antes da correção. Os outros são da janela e foram conferidos pela leitura do código, sem um teste que os repita.

| Erro corrigido | Teste |
|---|---|
| Excluir uma expressão fazia o comando que só encerrava ela passar a encerrar todas. Agora ele fica desligado | sim |
| Uma parte, os olhos ou o corpo criados depois apareciam por cima das expressões que trocam o personagem inteiro | sim |
| Trocar de personagem, ou a ordem das expressões, com uma delas na tela podia mostrar outra no lugar | sim |
| "Enquanto a condição valer" não começava se a condição voltasse durante o descanso entre duas vezes | sim |
| A mesma opção não terminava se a expressão tivesse sido chamada antes por uma palavra | sim |
| "Nenhuma destas", com uma condição pela metade, valia sempre | sim |
| Diminuir um intervalo só valia depois que o antigo acabasse. O ritmo das piscadas tinha o mesmo erro, corrigido junto | sim, no intervalo |
| Tirar quadros de uma animação com entrada e saída podia parar a atualização do personagem | sim |
| Parar "Ver animação" antes de as imagens carregarem a deixava presa na tela | sim |
| Imagens de uma pasta entravam como quadro1, quadro10, quadro2 | sim |
| O mesmo ao soltar vários arquivos em Corpo, Fala ou Partes | não |
| Passar por um campo de número arredondava o valor e marcava "Por salvar". "2.5", com ponto, era ignorado | só para a leitura do número, que é código novo |
| Ctrl+S não levava o número que ainda estava sendo digitado | não |
| Sair do editor durante uma importação deixava arquivos sobrando | não |
| O que se mudava enquanto as bocas carregavam se perdia. Agora os campos esperam | não |
| Uma tecla apertada antes de ser escolhida podia disparar a animação na hora | não |

Além disso, 1.800 mudanças ao acaso no personagem, com voz, palavras e teclas simuladas, não quebraram o personagem nem o desenho.

## O que o programa faz

- Mede volume, tom, entonação, timbre e formantes em tempo real.
- Reconhece fonemas, sílabas e palavras cadastradas, em português do Brasil.
- Aprende com a voz da pessoa, com versões do treino para comparar e voltar atrás.
- Mostra a voz no OBS e comanda o OBS por palavras.
- Com o PNGTube, opcional, dá vida a um personagem de imagens PNG e o leva ao OBS com fundo transparente.
- Funciona sem internet e guarda os perfis cifrados. A gravação só é guardada com autorização.

## Desempenho comprovado

Em máquinas virtuais de 4 núcleos, sem placa de vídeo:

- Do som no Windows ao fim da análise: até 13,2 ms em 99% das vezes.
- Processador: 1,5% de um núcleo minimizado; cerca de 20% com a tela inicial aberta.
- Memória: até 174 MB.
- 48 h de fala acelerada e 30 min com o OBS gravando e transmitindo, sem perder som.

## Precisão com 71 pessoas que o programa não conhecia

| | 0.9.1 | 0.9.2 |
|---|---|---|
| Fonemas errados | 55,5% | 47,6% |
| Palavras achadas em fala contínua | 14,3% | 19,9% |
| Alarmes falsos por hora | 67,2 | 11,0 |

As duas últimas linhas usam confiança mínima de 0,7.

## PNGTube

- **Boca:** a forma certa em 66,9% do tempo de fala e os lábios fechados em 76,3% dos p, b e m, com pessoas que o programa não conhecia. Atraso de cerca de 0,1 s.
- **Comandos:** 6,5 disparos errados por hora com 60 palavras cadastradas; nenhum em 18,5 minutos com **Só quando dita sozinha**.
- **Consumo no Windows, sem placa de vídeo:** de 2,6% (Econômico) a 37% (Qualidade máxima) de um núcleo a mais, com um personagem pesado.
- **Com o OBS:** 5 minutos gravando e transmitindo com o personagem na cena, sem perder som nem imagem.
- **Detalhes:** [pngtube.md](pngtube.md).

## Limitações conhecidas

- Perde a maioria das palavras ditas no meio de uma frase. Não use para nada em que uma falha cause prejuízo.
- Ruído forte, fala muito rápida ou muito lenta pioram o resultado.
- Os arquivos não têm assinatura digital, e o Windows avisa ao abrir.
- A transmissão de horas para um serviço real não foi testada.

## Para publicar

1. Instalar em um PC com Windows 10 ou 11 x64 e usar por 15 minutos com um microfone de verdade.
2. Tirar e recolocar o microfone durante o uso.
3. Ligar o PNGTube, abrir **Ver um exemplo em camadas** e falar. Na aba **Desempenho**, tocar em cada modo da aba **Saída** e anotar processador, placa, memória e desenhos por segundo.
4. Instalar o plugin, pôr a fonte **Personagem do VozCore** no OBS e gravar 10 minutos.
5. Corrigir o que aparecer, mudar a versão para 1.0.0 e criar a tag `vozcore-v1.0.0`. A compilação testa tudo de novo e só então publica.
