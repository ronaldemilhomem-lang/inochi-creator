# Guia do PNGTube

O PNGTube é uma parte opcional do VozCore: um personagem feito de imagens PNG que mexe a boca, pisca e reage com a sua voz. Funciona sem internet e sem placa de vídeo dedicada.

O jeito mais fácil é pelo **menu inicial**, que abre com o programa. **Abrir estúdio** e **Criar personagem** ligam o PNGTube sozinhos. Para desligar, use **Ajustes, Expansão**; desligado, ele não gasta nada.

## Criar ou editar um personagem

No menu inicial, toque em **Criar personagem**, ou **Editar personagem** no Estúdio. A tela tem três partes:

- **À esquerda, a árvore.** Cada item mostra só os controles dele. A seta abre e fecha um grupo, e você pode ir e voltar em qualquer ordem sem perder nada.
- **No meio, os controles** do que está escolhido.
- **À direita, a prévia,** sempre à vista. Ela é só um ensaio: o Estúdio e o OBS continuam com o personagem salvo até você tocar em **Salvar**.

| Na árvore | Para quê |
|---|---|
| **Personagem**, Identificação | Nome, descrição e miniatura |
| **Imagens PNG**, Corpo, Bocas, Olhos, Partes adicionais | Pôr, trocar, renomear, duplicar, ordenar, ver e conferir imagens |
| **Animações**, Fala, Piscadas, Expressões, Animações personalizadas | Quadros, tempo, repetição, quando começa e termina |
| **Comandos de voz**, Palavras-chave, Treinamento, Ações, Condições | O que acontece quando você fala uma palavra |
| **Suavização**, Transições, Entrada, Saída | Como uma imagem dá lugar à outra |
| **Configurações**, Prioridades, Desempenho | Quem aparece quando duas brigam, e o peso no computador |

**Ctrl+Z** desfaz, **Ctrl+Y** refaz e **Ctrl+S** salva. Se o programa fechar no meio, ele oferece continuar de onde parou na próxima vez.

### O começo: a boca

1. Em **Imagens PNG, Bocas**, ponha seis PNGs: **Fechada, A, E, I, O, U**. Arraste cada um para o lugar, ou use **Escolher várias de uma vez**: o programa reconhece nomes como `boca_A.png` em qualquer ordem e pergunta quando tem dúvida.
2. Na prévia, toque em **Simular fala** ou **Usar o microfone**.
3. Toque em **Salvar**, depois em **Ir para o estúdio**.

O mais simples é cada PNG ser o personagem **inteiro**, com fundo transparente, do mesmo tamanho e no mesmo lugar; só a boca muda.

- **Tem só duas imagens?** Escolha **Simples**: fechada e aberta.
- **Tem só a boca recortada?** Ponha o corpo sem a boca em **Corpo**. As bocas passam a ficar por cima dele.
- **Uma imagem não serve?** O quadro dela fica vermelho e diz por quê. As outras continuam no lugar.
- **A imagem do E** também aparece nos sons em que o programa tem dúvida.

### Olhos e piscadas

1. Em **Olhos**, ponha **Fechados** e, se quiser, **Semiabertos** e **Abertos**. O programa monta a piscada.
2. A piscada entra no lugar da fala. Quando ela começa, a imagem da fala some e fica só a da piscada. A fala volta quando a piscada acaba ou assim que você falar.

   Se o seu PNG tem só os olhos, escolha **Por cima da fala** em **Animações, Piscadas, Com a fala**: os olhos piscam e a boca continua aparecendo.
3. Em **Animações, Piscadas**, mude o intervalo (sorteado ou sempre igual), a duração, quantas seguidas e em que momento. **Criar comando de voz** faz piscar quando você disser uma palavra.

### Cabelo, braços, roupas e acessórios

Em **Partes adicionais**, ponha cada parte como um PNG. Dá para mudar o lugar, a ordem, o tamanho e a transparência, e usar vários quadros.

Na mesma página, em **Ativação**, escolha como ela aparece:

- **Sempre.**
- **Só quando eu ativar:** fica escondida até você apertar a tecla, dizer a palavra-chave ou tocar no botão do estúdio. De novo, ela sai.
- **Sempre, e muda quando eu ativar:** troca para outros quadros, como um braço que acena.

Cada parte tem a própria tecla, palavra, duração, entrada e saída. Várias podem ficar ativas ao mesmo tempo.

### Animações com vários quadros

Escolha uma ou várias imagens: várias viram uma sequência. Não há um limite pequeno; um personagem pode ter até 1.000 imagens.

- Mude a ordem com as setas de cada quadro, ou Ctrl+seta. Cada quadro pode ter o próprio **Tempo**.
- **Repetição:** sem parar, uma vez, um número de vezes, de trás para a frente, ou ida e volta.
- **Onde aparece:** no lugar do personagem inteiro (o normal nas expressões: ele some e fica só a imagem nova), no lugar de uma parte, ou por cima do personagem (o normal nas animações personalizadas). Um PNG de outro tamanho entra já na altura do personagem; se não ficar bom, ajuste em **Tamanho**.
- **Fica:** repetindo até você desligar, um tempo certo, até a animação acabar, ou enquanto uma condição valer. As **animações personalizadas** novas começam repetindo: a tecla ou a palavra liga, e de novo desliga. As **expressões** novas ficam 3 segundos.
- **Entrada** e **Saída:** o efeito e o tempo de cada um.
- **Se já estiver na tela:** contar o tempo de novo, não fazer nada, começar do primeiro quadro ou esperar na fila.

**Testar** mostra com a entrada e a saída de verdade. **Segurar na tela** deixa na prévia enquanto você ajusta.

### Trocar a reação com um botão ou uma tecla

No **Estúdio**, cada expressão tem um botão em **Trocar reação**. Aperte e a personagem troca; aperte de novo e ela volta ao normal. Apertar outro botão troca direto de uma expressão para a outra. As partes e as animações personalizadas não entram nessa troca: elas se somam, e cada uma sai no próprio botão. A boca continua seguindo a sua voz se a reação aparece por cima.

- **Tecla:** toque em **Tecla**, ao lado do botão, e aperte a que quiser, como F2 ou Ctrl+F3. O **×** tira. Se outra reação já usa a tecla, o programa pergunta antes de passar para esta. Ela vale mesmo com o jogo ou o OBS na frente, e o outro programa também a recebe. Também dá para escolher na página da expressão e na **Reação rápida**.
- **Prefira F1 a F12, ou junte Ctrl ou Alt.** Uma letra sozinha trocaria a reação enquanto você digita em outro programa.
- **Ficar até eu apertar de novo:** desligado, a reação some sozinha depois do tempo dela.
- **Com a voz junto:** uma palavra ainda mostra a reação dela por um tempo, e depois a do botão volta. Se a do botão tem prioridade maior, ela continua na frente.
- **Só com tecla:** na **Reação rápida**, a palavra pode ficar vazia se houver uma tecla. Não é preciso gravar a voz.
- Um programa aberto como administrador pode esconder as teclas do VozCore.

### Trocar de personagem com uma tecla

Com dois personagens ou mais, o **Estúdio** mostra **Trocar de personagem**, embaixo das reações. Toque em **Tecla**, ao lado de um personagem, e aperte a que quiser, como F7. Depois é só apertar: ela vale mesmo com o jogo ou o OBS na frente.

- **Próximo personagem** passa por todos, na ordem da lista.
- O personagem de antes continua na tela até o outro carregar. O outro entra com o rosto normal, sem a reação que estava ligada.
- **Manter o tamanho no OBS:** o outro personagem ocupa o mesmo lugar na cena, mesmo com PNGs de outro tamanho. Desligado, cada um usa o tamanho dele. Para recomeçar do tamanho do personagem de agora, desligue e ligue de novo.
- Se a tecla já é de uma reação, em qualquer personagem, o programa pergunta antes. Ela passa a só trocar de personagem.
- Enquanto você edita um personagem, estas teclas ficam desligadas.

### Condições

Uma animação pode começar ou terminar por: silêncio, fala, vogal, volume, palavra, de tempos em tempos, tempo sorteado, atalho do teclado, ou outra animação que começou, terminou ou está na tela. Junte com **E** ou **OU**, e use **+ Grupo** para misturar os dois.

- Exemplo: 5 segundos de silêncio **e** (Ctrl+F9 **ou** "Alegria" terminou).
- **Descanso** é o menor tempo entre um começo e outro.
- **Atalhos** valem com outro programa na frente, e esse programa também recebe a tecla. O VozCore só pergunta ao Windows pelas teclas que você escolheu.

### Suavização

**Trocar na hora**, **Dissolver**, **Quadros da própria sequência** (os primeiros tocam só ao entrar e os últimos só ao sair) ou **Outras animações** antes e depois. Os seus quadros valem primeiro, e o programa nunca inventa imagens. Entre bocas, a passagem é de no máximo 60 ms, para não atrasar a fala.

### A palavra-chave da expressão

Abra a expressão e vá em **Palavra-chave**:

- **Escolher uma palavra cadastrada** mostra todas as palavras de quem está falando. Escolher já basta. Uma palavra criada em outra tela aparece aqui sem reabrir nada.
- **Criar palavra** cadastra uma nova e já a liga à expressão.
- **Gravar minha voz** grava uma vez depois da outra até completar cinco boas. Diga a palavra, espere, e repita quando o programa pedir. **Parar** guarda as que já foram feitas. Depois de três ruins seguidas ele para sozinho e diz o motivo.
- **Tirar** só desfaz a ligação. A palavra e as gravações continuam.

Uma expressão pode ter várias palavras. Se a palavra já faz outra coisa, o programa pergunta antes de trocar.

### Comandos de voz

Use quando precisar de mais do que uma palavra que mostra uma expressão.

Em **Palavras-chave**, toque em **+ Novo comando**. Um comando tem dez partes: Nome, Palavra-chave, Perfil de voz, Treinamento, Condições, Animações associadas, Duração, Encerramento, Prioridade e Teste. Só as duas primeiras e as animações são necessárias.

1. Escreva a **palavra**.
2. Marque uma ou mais **animações** que já existem. Não é preciso importar nada de novo.
3. Em **Treinamento**, toque em **Cadastrar e gravar** e diga a palavra até completar cinco vezes. Sem gravar, o programa perde a maioria.
4. Em **Teste**, use **Teste simulado** e depois **Com a minha voz**.

**O teste simulado** confere o comando e as animações. **Só o teste com a sua voz** mostra se a palavra é reconhecida. A prévia sempre diz qual dos dois está acontecendo.

O programa avisa quando a palavra é repetida, é parecida com outra, encerra outro comando, ou ainda não foi gravada. **Excluir** um comando não apaga as animações nem as palavras gravadas.

**Reação rápida** junta imagem e palavra em uma janela só, como um coração ao dizer "obrigado". As reações feitas em versões anteriores continuam aqui.

**Limites:** o reconhecimento ainda erra. Palavras curtas ou parecidas confundem mais. Teste com a sua voz antes de uma transmissão.

### Personagens de versões anteriores

Abrem iguais, com imagens, camadas, palavras e comandos. Ao salvar pela primeira vez, o programa guarda uma cópia do arquivo antigo (`personagem.formato1.json`) na pasta do personagem. Um personagem salvo na 0.12 **não abre** em versões anteriores; para voltar, use essa cópia.

## Editor avançado

**Editor avançado**, no fim da página **Personagem**, abre a tela antiga, com tudo: movimentos, cor por cima, camadas, exportar e desempenho. No começo só aparecem **Personagem**, **Palavras** e **Saída**. **Opções avançadas** mostra o resto: Imagens, Animações, Boca, Expressões, Comandos, Camadas e Desempenho.

Nele tudo é salvo sozinho, e Ctrl+Z desfaz. As imagens são copiadas para o VozCore: você pode mover ou apagar as originais.

- **Imagem com fundo colorido?** Na aba **Imagens**, escolha a cor a tirar.
- **Vários arquivos em sequência** (como quadros de uma animação) podem ser soltos juntos no mesmo lugar.
- **Trocar o desenho sem refazer nada:** na aba **Imagens**, use **Trocar pelas de mesmo nome**. Posição, animações e comandos continuam.
- **Tamanhos aceitos:** PNG de até 8192 pontos por lado e 64 MB. Mais de 1080 pontos raramente faz diferença na transmissão.

## Ajustar a boca

No editor avançado, aba **Personagem**, arraste as imagens para **Som A**, **Som E**, **Som I**, **Som O** e **Som U**. Preencha só as que tiver. A boca troca sozinha enquanto você fala. **Mais formas de boca** abre a aba **Boca**, com as outras: **Lábios juntos** (p, b, m) e **Fechada** são as que mais ajudam. Um som sem imagem usa a mais parecida.

| Se a boca... | Mude |
|---|---|
| Treme ou troca rápido demais | Aumente a **Firmeza** e a **Duração mínima** |
| Demora a acompanhar | Diminua os dois |
| Abre com barulho da sala | Suba o **Volume mínimo** |
| Mostra formas erradas | Suba a **Certeza mínima**: em dúvida, aparece a **Aberta comum** |

Nos testes com pessoas que o programa não conhecia, a forma certa apareceu em 67% do tempo de fala, e os lábios fecharam em 76% dos p, b e m.

## Movimentos

Cada camada pode respirar, balançar, flutuar, pular, tremer, levar um impacto ou crescer com o volume. Os movimentos se somam. Ajustou de um jeito bom? **Guardar estes movimentos como modelo** cria um botão que vale para todos os personagens.

## Fale uma palavra e o rosto muda

No alto, **Quem está falando** troca o perfil de voz ou cria outro. O mesmo campo está no estúdio.

Para mudar o rosto de um personagem que já existe, use **Palavras e voz** no menu inicial, ou a aba **Palavras**:

1. Em **Quando eu disser**, escreva a palavra ou frase.
2. Em **O personagem mostra**, escolha uma imagem PNG ou uma expressão que já existe, e toque em **Criar**.
3. Toque em **Gravar a minha voz** e diga a palavra, uma vez depois da outra, até completar cinco. Sem gravar, o programa perde a maioria.
4. Diga a palavra sozinha, com uma pausa antes e depois. A linha **Ouvi** mostra o que o programa entendeu.

Se ainda não há um perfil de voz, ele é criado aqui. Cada perfil guarda a voz de uma pessoa. Ao trocar, as palavras do personagem entram na lista de quem chegou, e falta só gravar.

**Cadastradas, sem expressão** mostra as palavras que ainda não fazem nada. Escolha ali o que cada uma mostra.

**Testar** mostra a reação na prévia ao lado e também no OBS, até tocar em **Parar o teste** ou sair da tela. Uma palavra **desligada** não faz nada: isso acontece quando você a deu a outra expressão. **Ligar** traz de volta e, se outra a usa, pergunta antes.

**Mudar nome** corrige a palavra em todos os personagens e no OBS, e as gravações continuam. Para dizer outra coisa, crie uma palavra nova. Mudar o nome de um perfil também não desliga os comandos presos a ele.

Um aviso amarelo diz o que falta: gravar a voz, pôr a imagem ou escolher o rosto. Palavras feitas antes da 0.10.1 pedem 70% de certeza; **Aceitar mais fácil** muda para 50%.

**Testar** mostra o rosto sem precisar falar. Se o rosto trocado precisa mexer a boca, ponha também a imagem dele falando.

## Expressões e comandos de voz

Para ajustar mais, abra **Opções avançadas**.

Uma **expressão** troca imagens, movimentos ou a cor por um tempo. Um **comando** diz quando ela aparece: ao ouvir uma palavra, ao gritar, ou quando o tom muda.

Na aba **Expressões**, **Testar** deixa o rosto na tela até você tocar em **Parar**, mesmo falando ou simulando. Saindo da tela do PNGTube, o teste acaba sozinho.

**Acrescentar palavras prontas**, na aba **Palavras**, cria Socorro (pânico), Vitória (comemoração), Dormir (olhos fechados), Obrigado (sorriso) e Triste, já com movimento e cor. Depois, ponha suas imagens em cada expressão.

**As palavras vêm do Vocabulário do VozCore.** Elas podem ser criadas e gravadas na própria expressão, em **Palavras e voz**, ou em **Vocabulário** e **Treinamento**. Sem amostras, o programa perde a maioria.

- **Dispara no meio da conversa?** Ligue **Só quando dita sozinha**. Em 18 minutos de frases reais, sem essa opção houve de 6 a 7 disparos errados por hora com 60 palavras cadastradas; com ela, nenhum.
- **Não dispara?** Grave mais amostras, ou baixe a **Certeza** do comando, que vai até 10%. Ela aparece também em cada palavra, na página da expressão. Abaixo de 50%, deixe **Só quando dita sozinha** ligado: nas medidas, com 10% ele achou 53 de cada 100 palavras (35 com 50%), com perto de 1 disparo errado por hora de frases com 10 palavras cadastradas. Sem essa opção foram 23 por hora.
- **De 50% para cima**, no meio da conversa vale também a certeza das **Configurações**. Abaixo de 50%, vale só o número do comando.
- **Palavras parecidas**, como "gato" e "pato", são avisadas na tela. Prefira palavras longas e diferentes.
- **Combinações:** escolha uma segunda palavra em **E depois**. As duas precisam ser ditas na ordem.
- **Duração zero** deixa a expressão ligada até outro comando desligar.

Volume e tom são medidas do som: o programa não sabe o que você está sentindo.

## Personagem em camadas (opcional)

Com o corpo, a cabeça, os olhos e a boca em arquivos separados, cada parte se mexe sozinha.

1. Exporte cada parte do seu programa de desenho como PNG, **todas do mesmo tamanho**, para já caírem no lugar.
2. Na aba **Camadas**, use **Uma camada para cada imagem** e escolha todas. O tipo é adivinhado pelo nome do arquivo ("olhos.png").
3. Ponha a cabeça **Dentro de** corpo, e os olhos, a boca e o cabelo **Dentro de** cabeça: quem está dentro acompanha.
4. Ajuste o **Ponto em volta do qual gira**. Para a cabeça, use o pescoço.

- **Só aparece sobre:** esconde o que sai de outra camada, como a pupila fora do olho.
- **Acompanha:** repete o movimento de outra camada, com força e atraso. Bom para cabelo e brincos.
- Em uma expressão, cada camada pode mudar, continuar igual ou sumir.

Para ver tudo montado, clique em **Ver um exemplo em camadas**.

## Levar para o OBS

1. Na aba **Saída**, com o OBS fechado, clique em **Instalar o plugin do OBS**. Quando o VozCore é atualizado, o plugin também precisa ser: aparece um aviso e o botão **Atualizar o plugin do OBS**.
2. No OBS, adicione a fonte **Personagem do VozCore**. O fundo já é transparente.
3. A boca aparece cerca de 0,1 s depois da voz. Para acertar, no OBS abra **Editar, Propriedades de áudio avançadas** e ponha **100 ms** em **Atraso na sincronização** do microfone.

A mesma fonte pode estar em várias cenas. O VozCore precisa ficar aberto, mas pode ficar minimizado; se ele fechar, o personagem some e volta sozinho depois.

## Se ficar pesado

Na aba **Saída**, escolha o modo. Medido com um personagem pesado (oito camadas, sempre em movimento), só pelo processador, em uma máquina virtual de 4 núcleos:

| Modo | Tamanho | Desenhos por segundo | Processador, de um núcleo |
|---|---|---|---|
| Econômico | até 480 | 15 | 2% |
| Equilibrado | até 720 | 30 | 13% |
| Qualidade máxima | o do personagem (1080) | 60 | 48% |

Com a placa de vídeo, mesmo integrada, o processador deve trabalhar menos. **Ainda não temos números de um notebook de verdade.** A aba **Desempenho** mostra o consumo no seu computador.

## Guardar e dividir

Na aba **Personagem**, **Exportar para um arquivo** junta tudo em um `.vozpng`. **Trazer de um arquivo** abre em outro computador. As palavras não vão junto: cada pessoa cadastra as suas.

## Se algo der errado

| Problema | Solução |
|---|---|
| O personagem não se mexe | Toque em **Ligar o microfone**, embaixo da prévia, ou use **Simular fala** |
| No OBS só há "Indicador do VozCore" | O plugin é de uma versão antiga. Feche o OBS e toque em **Atualizar o plugin do OBS** |
| Digo a palavra e nada muda | Veja a linha **Ouvi** na aba **Palavras**. Se ela não aparece, grave a palavra mais vezes; confira também se o perfil em uso é o seu |
| Não aparece no OBS | Na aba **Saída**, veja o que está escrito em **OBS**. Confira se o plugin está instalado e abra o OBS de novo |
| "Outro VozCore aberto já está enviando" | Feche a outra janela do VozCore |
| Uma imagem foi recusada | A mensagem diz o motivo. Abra e salve de novo como PNG no seu programa de desenho |
| A imagem fica preta ou some | Desligue **Desenhar com a placa de vídeo** na aba **Saída** e nos conte o modelo da placa |
