# InochiVTuber: roteiro de testes no notebook

**Só comece quando o notebook já estiver limpo.** Enquanto a limpeza não terminar, não rode nenhum teste: outro programa mexendo no computador estraga os resultados.

Todos os testes estão em **um programa só**. Ele explica cada passo na tela e, no fim, junta tudo em **um arquivo só** para você me mandar.

Este pacote é só para os seus testes. Não passe para outras pessoas.

## Como abrir

1. Clique no arquivo baixado com o botão direito e escolha **Extrair Tudo**. Use uma pasta nova e curta, como `C:\testes`. O caminho não pode ter acento, então não use a Área de Trabalho. Não rode nada de dentro do zip.
2. Ligue o notebook na tomada.
3. Dê dois cliques em `ABRIR-TESTES.cmd`.
4. Se o Windows avisar que não conhece o programa, clique em **Mais informações** e depois em **Executar assim mesmo**.
5. Na janela, marque **O notebook já está limpo**, no canto de baixo. Isso libera os testes.

O programa usa o **Python 3**, o mesmo dos testes anteriores.

## O que tem na janela

| Parte | Tempo | O que você faz |
|---|---|---|
| 1. Conferência automática | uns 5 min | clica em Começar e espera |
| 2. Usar o editor | uns 30 min | faz 14 itens e marca Passou, Falhou ou Pulei |
| 3. Desempenho | uns 50 min | clica em Começar e fica na frente da câmera |
| 4. Ligado 24 horas | 24 h | clica em Começar e deixa o notebook ligado |

Faça nessa ordem, um de cada vez. Você pode fechar o programa entre um teste e outro: ele lembra o que já foi feito.

## Dicas para cada parte

**1. Conferência automática.** Precisa de internet na primeira vez. O editor abre e fecha várias vezes. Não mexa no computador até terminar.

**2. Usar o editor.** Clique em **Abrir o editor**. Use os dois projetos da pasta de teste, que aparecem depois da conferência, ou **cópias** dos seus. Nunca os originais. Se algo falhar, marque **Falhou** e escreva em poucas palavras o que aconteceu.

Para o item do vídeo, o editor precisa do FFmpeg. Se **Exportar > Vídeo** estiver apagado, copie o `ffmpeg.exe` para a pasta `arquivos\1-editor` e abra o editor de novo. Se você não tem o FFmpeg, marque **Pulei**.

**3. Desempenho.** Feche os outros programas, inclusive o aplicativo Câmera. O começo é uma conferência curta, de 1 a 2 minutos. Se algo estiver errado, o teste para e avisa, sem gastar os 50 minutos. No fim ele faz duas perguntas na própria janela.

**4. Ligado 24 horas.** Deixe na tomada e com a tampa aberta. A cada hora a janela do editor diminui e volta. Isso é normal. Não feche o editor nem o programa de testes. Pode usar o computador para coisas leves.

## O que me mandar

Clique em **Mandar o resultado** e depois em **Mostrar o arquivo**. Mande o `RESULTADO-PARA-MANDAR.json` aqui no chat.

Pode mandar antes de terminar tudo. Cada vez que você fizer mais um teste, o arquivo é atualizado, e você manda de novo.

Se um teste parar no meio, mande o arquivo mesmo assim. O que já foi medido fica guardado nele. Um print do erro também ajuda.
