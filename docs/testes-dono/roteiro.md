# InochiVTuber: roteiro de testes no notebook

**Só comece quando o notebook já estiver limpo.** Enquanto a limpeza não terminar, não rode nenhum teste: outro programa mexendo no computador estraga os resultados.

Este pacote é só para os seus testes. Não passe para outras pessoas.

São três testes, nesta ordem:

| Teste | Pasta | Tempo | O que precisa |
|---|---|---|---|
| 1. Usar o editor | `1-editor` | uns 40 min | cópias dos seus projetos |
| 2. Desempenho | `2-desempenho` | uns 50 min | webcam, internet no começo |
| 3. Ficar ligado 24 horas | `3-24-horas` | 24 h | notebook na tomada |

Faça um de cada vez. Nunca dois juntos.

## Antes de começar

1. Clique no arquivo baixado com o botão direito e escolha **Extrair Tudo**. Use uma pasta nova e curta, como `C:\testes`. Não rode nada de dentro do zip.
2. Ligue o notebook na tomada.
3. Os testes 2 e 3 precisam do **Python 3**. É o mesmo que você já usou nos testes anteriores.
4. Se o Windows avisar que não conhece o programa, clique em **Mais informações** e depois em **Executar assim mesmo**.

## Teste 1: usar o editor

Use **cópias** dos seus projetos, nunca os originais. Abra com dois cliques em `1-ABRIR-EDITOR.cmd`.

Se ele abrir em inglês, vá em **File > Settings**, escolha **Brasileiro** em **Language**, feche e abra de novo.

Anote **passou** ou **falhou** em cada item.

**Visual e menus**
- [ ] 1.1 O nome InochiVTuber e o logo novo aparecem na janela.
- [ ] 1.2 Os botões **Modelagem**, **Rig**, **Animação** e **Ao Vivo**, no canto direito de cima, trocam os painéis. Ctrl+1 a Ctrl+4 fazem o mesmo.
- [ ] 1.3 Mude o tamanho de um painel, vá para outra área e volte. O painel continua como você deixou, mesmo depois de fechar e abrir o editor.
- [ ] 1.4 **Ver > Resetar Layout** arruma só a área em que você está.
- [ ] 1.5 **Ajuda > Atalhos de Teclado** mostra a lista. A tecla F centraliza o modelo.

**Copiar e desfazer** (na área Modelagem)
- [ ] 1.6 Selecione uma parte. Teste Ctrl+C e Ctrl+V, depois Ctrl+D, depois Delete. Cada Ctrl+Z desfaz uma dessas ações.
- [ ] 1.7 Mude o nome de uma parte, clique fora do nome e aperte Ctrl+Z. O nome antigo volta.
- [ ] 1.8 Mova uma parte e depois outra. O primeiro Ctrl+Z desfaz só a segunda.
- [ ] 1.9 Numa parte que tem Bumpmap, troque a textura Albedo por outra de tamanho diferente. Aparece um aviso e a Bumpmap sai. O Ctrl+Z traz as duas de volta. Se nenhuma parte tiver Bumpmap, pule.

**Máscaras**
- [ ] 1.10 Use um modelo com máscaras (a pupila cortada pelo olho, por exemplo). Vá em **Modelo > Recuperação de Puppet > Regenerar IDs de Node**, salve, feche e abra. As máscaras continuam certas.

**Salvar e recuperar**
- [ ] 1.11 Salve um projeto grande. A janela quase não para, e a barra de baixo avisa quando salvou.
- [ ] 1.12 Salve de novo. Ao lado do projeto aparece um arquivo terminado em `.inx.bak`, com a versão anterior.
- [ ] 1.13 Feche e abra o projeto. Está tudo igual.
- [ ] 1.14 Cópia automática. Ponha dois projetos diferentes com o **mesmo nome** em pastas diferentes. Em **Arquivo > Configurações**, mude o intervalo da cópia automática para 1 minuto. Abra o primeiro, mude algo sem salvar e espere aparecer "Cópia automática do projeto salva". Feche o editor pelo **Gerenciador de Tarefas**. Faça o mesmo com o segundo. Abra cada um e clique em **Restaurar**. Cada projeto volta com o próprio conteúdo.

**Vídeo** (precisa do FFmpeg)
- [ ] 1.15 Exporte a mesma animação em 15 e em 60 quadros por segundo, em **Exportar > Vídeo**. Os dois vídeos têm a mesma duração, e o cabelo e a roupa balançam igual. Se o item Vídeo estiver apagado, copie o `ffmpeg.exe` para a pasta `1-editor`, ao lado do `inochi-creator.exe`, e abra o editor de novo. Se você não tem o FFmpeg, pule.

Se o editor fechar sozinho, anote o que você estava fazendo.

## Teste 2: desempenho

1. Feche os outros programas, inclusive o aplicativo Câmera.
2. Dê dois cliques em `2-TESTAR-DESEMPENHO.cmd`.
3. Primeiro ele baixa o que precisa e faz uma conferência curta, de 1 a 2 minutos. Fique na frente da câmera. Se algo estiver errado, ele para e avisa, sem gastar os 50 minutos.
4. Depois o editor abre e fecha sozinho várias vezes. Não use o computador nessa hora.
5. Por último vêm 3 partes de 11 minutos. Fique na frente da câmera e mexa a cabeça e as mãos de vez em quando.
6. No fim, o resultado fica em `2-desempenho\resultado-p19.json`.

Para repetir o teste, mude antes o nome desse arquivo. Ele não apaga o resultado antigo.

## Teste 3: ficar ligado 24 horas

1. Deixe o notebook na tomada e com a tampa aberta.
2. Dê dois cliques em `3-TESTAR-24-HORAS.cmd` e aperte Enter quando ele pedir.
3. O editor mexe o modelo sozinho. A cada hora a janela diminui e volta. Isso é normal.
4. Não feche o editor nem a janela preta. Pode usar o computador para coisas leves.
5. No fim, o resultado fica em `3-24-horas\resultado-q13.json`.

Se o editor cair, o teste registra a causa em `falha-q13.txt` e `falha-q13.dmp`, na mesma pasta.

## O que me mandar

1. **Teste 1:** a lista do que falhou, por exemplo "1.8 falhou". Um print ajuda.
2. **Teste 2:** o arquivo `resultado-p19.json`.
3. **Teste 3:** o arquivo `resultado-q13.json`. Se o editor caiu, também o `falha-q13.txt` e o `falha-q13.dmp`.

Se um teste parar no meio, mande o arquivo mesmo assim, com um print do erro. O que já foi medido fica guardado nele.

Pode mandar cada teste quando terminar. Não precisa esperar os três.
