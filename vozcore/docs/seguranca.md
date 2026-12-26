# Segurança

Auditoria de 23/12/2026, na versão 0.9.2. Cobre o motor, os perfis, a conexão local, o plugin do OBS, o instalador e a compilação automática.

## O que se quer proteger

A voz da pessoa (amostras, modelos treinados e, se ela autorizar, as gravações), o OBS dela e o computador onde tudo roda. Consideramos arquivos feitos de má-fé, outros programas e outras contas do mesmo computador, e dados estragados por acaso. **Um programa malicioso já rodando na mesma conta do Windows fica de fora:** ele pode tudo o que a pessoa pode, inclusive abrir o microfone.

## Falhas corrigidas

| Gravidade | Problema | Correção | Prova |
|---|---|---|---|
| Alta | Se o programa caísse, o Windows poderia mandar à Microsoft um retrato da memória, com pedaços de voz | O VozCore [desliga esse relato](https://devblogs.microsoft.com/oldnewthing/20230227-00/?p=107875) para si e, por garantia, [pede que os dados fiquem de fora](https://learn.microsoft.com/en-us/windows/win32/api/werapi/nf-werapi-wersetflags) | O programa confere isso a cada meio segundo, porque a opção é do processo inteiro e outra parte do Windows pode trocá-la (visto uma vez no Windows 11 ARM). Conferido a cada compilação que ela volta a ficar desligada. Não provocamos uma queda para ver o que a Microsoft recebe |
| Alta | Um número absurdo vindo de um driver com defeito (por exemplo 1e30) ficava preso nos filtros e a análise só voltava religando o microfone | Todo valor acima de 100 vezes o máximo vira silêncio e é contado | `testes_invasao` |
| Alta | Um perfil importado podia ter um número sem limite de palavras e amostras, o que travaria o reconhecimento | No máximo 1.000 itens por perfil e 100 amostras por item; o arquivo tem limite de 256 MB, fechado e aberto | `PerfilDeMaFeNaoEntraNemPelaMetade` |
| Média | Com 200 palavras treinadas e muito parecidas, um quadro de 10 ms chegava a levar 43 ms no Windows | A nota de cada som é calculada uma vez por quadro, e no máximo 24 trechos são conferidos | `desempenho_wav --amostras 10`: de 54 para 8 ms no mesmo computador |
| Média | Uma configuração com um campo vazio derrubava os comandos do OBS | Todo campo ausente volta ao padrão | `ConfiguracaoEstragadaSempreAbre`, 5.000 arquivos |
| Média | Depois de recuperar um arquivo de perfis danificado, o antigo ficava na pasta mesmo se a pessoa apagasse o perfil | Apagar um perfil, ou retirar a autorização das gravações, apaga também esses arquivos | `ApagarOPerfilApagaTambemOArquivoDanificadoGuardado` |
| Baixa | Nomes com caracteres invisíveis podiam inverter o texto na tela e no OBS | São recusados | `PerfilDeMaFeNaoEntraNemPelaMetade` |
| Baixa | Se a DLL do motor faltasse, o Windows a procuraria em outras pastas | Só valem a pasta do programa e a do Windows | Conferido no código |
| Baixa | As DLLs próprias não usavam todas as proteções do compilador | Ligadas CFG e CET | Conferido nas DLLs a cada compilação |

## O que foi testado

- **Entradas hostis no motor:** chamadas ao acaso e modelos estragados, com ASan, UBSan e as verificações da biblioteca padrão. A cada compilação são 19.600 chamadas e 4.900 modelos em cada verificador (o outro é o TSan), além do teste comum.
- **Perfis e configuração:** arquivos sorteados e casos escolhidos, como 300 MB que cabem em poucos KB. Nenhum deixa um perfil pela metade.
- **Plugin do OBS:** 300.000 mensagens hostis lidas pelo código do plugin, com ASan e UBSan, no Linux com OBS 30.0.2. Foi uma prova avulsa, que não roda a cada compilação.
- **Análise estática:** clang-tidy (`bugprone`, `cert`, `clang-analyzer`, `concurrency`) no motor e no plugin; no C#, os avisos do compilador valem como erro.
- **PNGTube (0.10.0):** 20.000 personagens e 40.000 imagens estragados, com ASan e UBSan, sem nenhuma queda; uma amostra roda a cada compilação. Arquivos `.vozpng` de má-fé (nome que sai da pasta, arquivo gigante comprimido, imagem trocada) são recusados. O plugin confere cada número da memória que divide com o VozCore.
- **Pacotes NuGet:** nenhum com falha conhecida, direto ou indireto (`dotnet list package --vulnerable`).
- **Internet:** durante a verificação de todas as telas, com análise de voz, o Windows é consultado várias vezes por segundo sobre as conexões do programa. Nenhuma pode existir. O núcleo só tem uma forma de falar pela rede, o WebSocket do OBS, com o endereço 127.0.0.1 escrito no código; `ONucleoSoSabeFalarComEsteComputador` avisa se surgir outra. As DLLs não usam bibliotecas de rede.

## Como os dados são guardados

- Amostras, gravações e modelos: AES-256-GCM, com chave protegida pela conta do Windows (DPAPI). Copiar o arquivo para outra conta não basta para abrir.
- Perfil exportado: AES-256-GCM, com a chave tirada da senha por 600.000 voltas de PBKDF2.
- Senha do OBS: DPAPI.
- O que é apagado é sobrescrito com zeros no arquivo, e a cópia de segurança é refeita.
- Conexão local (Named Pipe): só a mesma conta, neste computador; começa desligada, e o que os outros escrevem nem é lido.

## Limitações

- **Nomes de perfis e palavras do vocabulário ficam legíveis** no arquivo de perfis.
- O disco pode guardar restos de arquivos apagados. Só a criptografia do disco (BitLocker) resolve isso.
- Os pacotes não têm assinatura digital. O Windows vai avisar, e a conferência é pelo SHA-256 publicado.
- O plugin fica em `ProgramData`, a pasta que o OBS usa. Em um computador dividido, outra conta pode criar pastas ali antes; é assim para todos os plugins do OBS.
- **O personagem que vai ao OBS** fica em uma memória que só a mesma conta do Windows abre. Outro programa dessa conta pode ver ou trocar a imagem.
- Se outro programa ocupar o nome da conexão local antes do VozCore, o plugin mostrará os dados dele. O VozCore avisa que a conexão está ocupada.
- Trocar o lugar de duas amostras cifradas dentro do arquivo não é percebido. Exige acesso de escrita à conta da pessoa.
- Instalado fora de `Arquivos de Programas`, ou na versão portátil, o programa pode ser alterado por quem escreve naquela pasta.
