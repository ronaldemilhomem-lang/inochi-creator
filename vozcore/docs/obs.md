# Guia de integração com o OBS Studio

Há duas formas de usar, juntas ou separadas. Tudo começa desligado e nada sai do seu computador.

| O que você quer | O que usar | Precisa de |
|---|---|---|
| Mostrar na tela se você está falando, o volume e o som | Plugin "Indicador do VozCore" | Instalar o plugin |
| Mostrar o personagem do PNGTube | Plugin, fonte "Personagem do VozCore" | Instalar o plugin |
| Comandar o OBS com palavras | WebSocket | A senha do OBS |
| Escrever a palavra ouvida em um texto da cena | WebSocket | A senha do OBS |

Funciona do OBS 30 em diante. Testado de verdade nas versões 30.0.2 (Linux), 31.1.2 e 33.0.1 (Windows).

## Mostrar a voz

1. Feche o OBS.
2. No VozCore, abra **Integração OBS**, ligue **Mostrar a voz no OBS** e clique em **Instalar o plugin**.
3. Abra o OBS e, em **Fontes**, adicione **Indicador do VozCore**.
4. Escolha em **O que enviar** o que pode aparecer.

## Mostrar o personagem

Com o plugin instalado e o PNGTube ligado, adicione a fonte **Personagem do VozCore**. Não é preciso ligar **Mostrar a voz no OBS**: são envios separados. O fundo já é transparente, e a mesma fonte pode estar em várias cenas. As propriedades da fonte dizem se a imagem está chegando e por qual caminho.

- **Boca e voz juntas:** em **Editar, Propriedades de áudio avançadas**, ponha 100 ms em **Atraso na sincronização** do microfone.
- **Fora das cenas** o personagem nem é desenhado.

Veja o guia do PNGTube para montar o personagem.

## Comandar com palavras

1. No OBS, abra **Ferramentas, Configurações do servidor WebSocket**, ligue o servidor e copie a senha em **Mostrar informações de conexão**.
2. No VozCore, ligue **Comandar o OBS com palavras** e cole a senha.
3. Em **Quando eu disser**, escolha uma palavra do seu vocabulário; em **O OBS deve**, a ação: trocar de cena, mostrar ou esconder uma fonte, silenciar um som, começar ou parar de gravar, ou salvar o replay.
4. Clique em **Testar** para conferir sem falar.

Uma palavra pode ter vários comandos; eles são feitos na ordem da lista. A mesma palavra só vale de novo depois de 1,5 segundo.

**Não deixe nada importante depender só da voz.** O reconhecimento às vezes perde uma palavra, e às vezes ouve uma que não foi dita. Por isso não existe comando para começar ou encerrar a transmissão.

## Escrever em um texto

Escolha uma fonte de texto do OBS e o modelo, como `{estado} {palavra}`. Vale `{estado}`, `{fonema}`, `{palavra}`, `{volume}` e `{tom}`.

## Se algo der errado

| Problema | Solução |
|---|---|
| "Senha errada" | Copie a senha de novo do OBS. O VozCore tenta outra vez em 15 segundos |
| "Procurando" sem parar | O OBS está fechado, o servidor está desligado ou a porta é outra (o normal é 4455) |
| Não dá para instalar o plugin | Feche o OBS. Se a pasta exigir, peça a um administrador |
| O indicador não aparece no OBS | Confira se o OBS é 30 ou mais novo e abra-o de novo |
| "O OBS não encontrou..." | A cena ou a fonte mudou de nome no OBS. Refaça o comando |
| O personagem não aparece | Na aba **Saída** do PNGTube, veja o texto em **OBS**. O VozCore precisa estar aberto |
| O OBS travou | O VozCore continua ouvindo e se conecta de novo sozinho |

Para outros programas, o formato da conexão local está em [api-local.md](api-local.md).
