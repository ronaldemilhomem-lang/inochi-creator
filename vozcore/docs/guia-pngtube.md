# Guia do PNGTube

O PNGTube é uma parte opcional do VozCore: um personagem feito de imagens PNG que mexe a boca, pisca e reage com a sua voz. Funciona sem internet e sem placa de vídeo dedicada.

O jeito mais fácil é pelo **menu inicial**, que abre com o programa. **Abrir estúdio** e **Criar personagem** ligam o PNGTube sozinhos. Para desligar, use **Ajustes, Expansão**; desligado, ele não gasta nada.

## Criar o seu personagem

1. No menu inicial, toque em **Criar personagem**.
2. Ponha seis PNGs: **Fechada, A, E, I, O, U**. Arraste cada um para o lugar, ou use **Escolher várias de uma vez**: o programa reconhece nomes como `boca_A.png` em qualquer ordem e pergunta quando tem dúvida.
3. Toque em **Testar** em cada boca, depois em **Simular fala** ou **Testar com o microfone**. Nada é salvo nem vai para o OBS ainda.
4. Toque em **Salvar personagem**. Ele abre no **Estúdio**.

**Como devem ser as imagens:** cada PNG é o personagem **inteiro**, com fundo transparente, do mesmo tamanho e no mesmo lugar; só a boca muda. Se você tem só a boca recortada, use **Montar em camadas**.

- **Tem só duas imagens?** Escolha **Simples**: Fechada e Aberta. As outras ficam guardadas se você voltar para **Vogais**.
- **Uma imagem não serve?** O quadro dela fica vermelho e diz por quê. As outras continuam no lugar; troque só essa.
- **A imagem do E** também aparece nos sons em que o programa tem dúvida.
- **Mudar depois:** no Estúdio, **Editar bocas e reações**. Cancelar deixa tudo como estava.

## Reações por voz

Na mesma tela, em **Reações por voz**, toque em **+ Adicionar reação**. Exemplo: dizer "obrigado" e aparecer um coração por 3 segundos.

1. Escolha um PNG, ou vários para uma animação.
2. Diga **onde** aparece. **Por cima do personagem** deixa a boca continuar falando. **No lugar do personagem inteiro** cobre tudo, inclusive a boca.
3. Escreva a **palavra** e toque em **Cadastrar no meu perfil** e **Gravar a minha voz**. Grave umas cinco vezes: sem gravar, o programa perde a maioria. **Testar** funciona mesmo sem gravar.
4. Escolha a duração. Em **Até eu cancelar**, a reação fica até você dizer a palavra de encerrar ou tocar em **Parar reação**, no Estúdio.

**Só quando dita sozinha** vem ligado: diga a palavra com uma pausa antes e depois. Se a palavra já chama outra coisa, o programa avisa e você decide. **Desligar** e **Excluir** uma reação não apagam suas imagens nem as palavras gravadas.

**Limites:** o reconhecimento ainda erra. Palavras curtas ou parecidas confundem mais, e o ideal é testar com a sua voz antes de uma transmissão.

## Editor completo

No Estúdio, **Editor completo** abre a tela antiga, com tudo: movimentos, expressões, camadas e desempenho. No começo só aparecem **Personagem**, **Palavras** e **Saída**. **Opções avançadas** mostra o resto: Imagens, Animações, Boca, Expressões, Comandos, Camadas e Desempenho.

Nele tudo é salvo sozinho, e Ctrl+Z desfaz. As imagens são copiadas para o VozCore: você pode mover ou apagar as originais.

- **Imagem com fundo colorido?** Na aba **Imagens**, escolha a cor a tirar.
- **Vários arquivos em sequência** (como quadros de uma animação) podem ser soltos juntos no mesmo lugar.
- **Trocar o desenho sem refazer nada:** na aba **Imagens**, use **Trocar pelas de mesmo nome**. Posição, animações e comandos continuam.
- **Tamanhos aceitos:** PNG de até 8192 pontos por lado e 64 MB. Mais de 1080 pontos raramente faz diferença na transmissão.

## Ajustar a boca

No editor completo, aba **Personagem**, arraste as imagens para **Som A**, **Som E**, **Som I**, **Som O** e **Som U**. Preencha só as que tiver. A boca troca sozinha enquanto você fala. **Mais formas de boca** abre a aba **Boca**, com as outras: **Lábios juntos** (p, b, m) e **Fechada** são as que mais ajudam. Um som sem imagem usa a mais parecida.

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

Para mudar o rosto de um personagem que já existe, use **Criar comando de voz** no menu inicial, ou a aba **Palavras**:

1. Em **Quando eu disser**, escreva a palavra ou frase.
2. Em **O personagem mostra**, escolha uma imagem PNG ou uma expressão que já existe, e toque em **Criar**.
3. Toque em **Gravar a minha voz** e diga a palavra. Repita umas cinco vezes. Sem gravar, o programa perde a maioria.
4. Diga a palavra sozinha, com uma pausa antes e depois. A linha **Ouvi** mostra o que o programa entendeu.

Se ainda não há um perfil de voz, ele é criado aqui. As palavras são guardadas no perfil em uso: ao trocar de perfil, o botão **Cadastrar** traz as que faltam, e é preciso gravá-las de novo.

Um aviso amarelo diz o que falta: gravar a voz, pôr a imagem ou escolher o rosto. Palavras feitas antes da 0.10.1 pedem 70% de certeza; **Aceitar mais fácil** muda para 50%.

**Testar** mostra o rosto sem precisar falar. Se o rosto trocado precisa mexer a boca, ponha também a imagem dele falando.

## Expressões e comandos de voz

Para ajustar mais, abra **Opções avançadas**.

Uma **expressão** troca imagens, movimentos ou a cor por um tempo. Um **comando** diz quando ela aparece: ao ouvir uma palavra, ao gritar, ou quando o tom muda.

Na aba **Expressões**, **Testar** deixa o rosto na tela até você tocar em **Parar**, mesmo falando ou simulando. Saindo da tela do PNGTube, o teste acaba sozinho.

**Acrescentar palavras prontas**, na aba **Palavras**, cria Socorro (pânico), Vitória (comemoração), Dormir (olhos fechados), Obrigado (sorriso) e Triste, já com movimento e cor. Depois, ponha suas imagens em cada expressão.

**As palavras vêm do Vocabulário do VozCore.** Cadastre cada uma em **Vocabulário** e grave algumas amostras em **Treinamento**. Sem amostras, o programa perde a maioria.

- **Dispara no meio da conversa?** Ligue **Só quando dita sozinha**. Em 18 minutos de frases reais, sem essa opção houve de 6 a 7 disparos errados por hora com 60 palavras cadastradas; com ela, nenhum.
- **Não dispara?** Grave mais amostras, ou baixe a **Certeza mínima** do comando. Ela não pode ficar abaixo da certeza das **Configurações**.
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
