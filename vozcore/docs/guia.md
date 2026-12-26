# Guia do VozCore 0.15.0 Beta

Veja também os guias de treinamento vocal (`treinamento`), do OBS (`obs`) e do personagem animado (`pngtube`), na pasta `guias` do programa.

O VozCore ouve o microfone e mostra, na hora, o volume, o tom, a entonação, os sons do português (fonemas) e as palavras que você cadastrou. Funciona sem internet e não envia nada para fora do computador.

## O que você precisa

- Windows 10 (versão 1607 ou mais nova) ou 11, de 64 bits.
- Um microfone.
- 8 GB de memória. O programa usou menos de 200 MB nos testes.
- Não precisa de placa de vídeo.
- Para usar com transmissões: OBS Studio 30 ou mais novo. Testado nas versões 30.0.2 (Linux), 31.1.2 e 33.0.1.

**O que foi comprovado até agora:** instalação e uso no Windows Server 2022 e 2025 e no Windows 11 para ARM, sempre em máquinas virtuais, com um microfone virtual. Falta um notebook comum.

## Instalar

**Instalador:** abra `VozCore-0.15.0-beta-x64.msi`. Ele pede permissão de administrador e cria o atalho no menu Iniciar.

**Portátil:** extraia o ZIP em uma pasta sua e abra `VozCore.exe`. Os perfis ficam na pasta `dados`, ao lado do programa.

Os arquivos ainda não têm assinatura digital. O Windows pode mostrar "O Windows protegeu o computador"; se você baixou da página oficial e o código SHA-256 bate com `SHA256SUMS.txt`, escolha **Mais informações** e **Executar assim mesmo**.

Para remover, use **Configurações, Aplicativos**. Seus perfis continuam em `%LOCALAPPDATA%\VozCore`; apague essa pasta se quiser removê-los também.

## O menu inicial

O programa abre em um menu com botões grandes: **Abrir estúdio**, **Testar microfone**, **Criar personagem**, **Palavras e voz** e **Configurar OBS**. No alto ficam **Ajuda**, com os primeiros passos, e **Ajustes**. **Menu inicial** volta de qualquer tela.

As telas completas, com os gráficos e o treinamento, estão em **Ajuda, Todas as telas**, ou em Ctrl+1 a Ctrl+9.

## Primeiro uso

1. Em **Configurações**, escolha o microfone e ajuste a sensibilidade até a fala normal ficar perto de -20 dBFS.
2. Em **Perfis**, crie o seu. Com o PNGTube, **Palavras e voz** reúne os passos 2 a 4 em uma tela só.
3. Em **Vocabulário**, cadastre as palavras que quer reconhecer. Prefira palavras longas e diferentes entre si.
4. Em **Treinamento**, grave amostras de cada uma com a sua voz. Uma só já ajuda bastante. Uma amostra que não parece com a palavra fica separada, com o motivo; se estiver certa, escolha **Usar**.
5. Em **Início**, clique no microfone.

O programa se ajusta sozinho ao computador. Para fixar o **modo leve**, veja Configurações.

**Atalhos:** F5 liga e encerra, F6 pausa, Ctrl+1 a Ctrl+9 trocam de tela, F1 abre Sobre.

**Treinou e piorou?** Em **Treinamento, Versões do treino**, compare com uma versão anterior e volte a ela.

## Usar com o OBS

1. Em **Integração OBS**, ligue **Mostrar a voz no OBS** e clique em **Instalar o plugin**, com o OBS fechado.
2. No OBS, adicione a fonte **Indicador do VozCore**.
3. Para comandar o OBS com palavras, ligue o servidor WebSocket no OBS (Ferramentas, Configurações do servidor WebSocket) e copie a senha para o VozCore.

## Personagem animado (PNGTube)

É opcional: um personagem de imagens PNG que mexe a boca com a sua voz e reage a palavras. Comece por **Criar personagem** ou **Abrir estúdio**, no menu inicial, e veja o guia `pngtube`.

## Seus dados

- As gravações originais só são guardadas se você autorizar em **Perfis**.
- As amostras e o áudio guardado ficam cifrados com uma chave presa à sua conta do Windows. Por isso a pasta `dados` da versão portátil **não abre em outro computador**. Para levar um perfil, use **Exportar**, que pede uma senha.

- O VozCore guarda uma cópia de segurança dos perfis por dia, na mesma pasta e também cifrada. Se o arquivo se estragar, ele oferece a cópia ao abrir.
- Veja o que protegemos e o que não protegemos em [seguranca.md](https://github.com/ronaldemilhomem-lang/inochi-creator/blob/vozcore-v0.15.0-beta/vozcore/docs/seguranca.md).

## Se algo der errado

- **Diagnóstico, Copiar relatório** junta as medidas do computador. Não leva sua voz, suas palavras nem o nome do perfil.
- Falhas inesperadas ficam anotadas em `falhas.txt`, na pasta `%LOCALAPPDATA%\VozCore` (ou em `dados`, na versão portátil). O arquivo só sai do computador se você o enviar.

## Problemas conhecidos

- **O reconhecimento de palavras ainda erra bastante.** Nos testes com 71 pessoas que o programa não conhecia, sem treino, ele achou 20 de cada 100 palavras ditas no meio de frases, com 11 enganos por hora. Veja os números em [etapas.md](https://github.com/ronaldemilhomem-lang/inochi-creator/blob/vozcore-v0.15.0-beta/vozcore/docs/etapas.md).
- Sílabas e palavras curtas só são aceitas quando ditas sozinhas, e poucas passam.
- Barulho forte, como um ventilador perto do microfone, faz perder parte da fala. Crianças, canto e o efeito de cada sotaque não foram avaliados.
- O programa ainda não foi testado com leitor de tela.
