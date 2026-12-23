# Auditoria técnica da Beta (23/12/2026)

Base: commit 940d855, versão 0.9.0. As correções estão na versão 0.9.1.

Como foi feita: leitura de todo o código próprio (motor, núcleo C#, janela, plugin, instalador e compilação automática), clang-tidy no motor, ASan e UBSan nos testes, consulta de falhas conhecidas nos pacotes NuGet e testes novos para cada suspeita que dava para provocar.

**Gravidade:** crítica impede o uso ou perde dados; alta quebra uma função importante; média tem efeito limitado ou raro; baixa é incômodo ou limpeza.

## Corrigido na 0.9.1

| Gravidade | Problema | Impacto | Correção e prova |
|---|---|---|---|
| Crítica | Uma amostra danificada ou inválida no perfil fazia o programa parar ao abrir | A pessoa não conseguia mais abrir o VozCore nem consertar o perfil | O item estragado fica de fora, a palavra continua valendo pela escrita e um aviso diz o que regravar. Se o perfil todo falhar, o programa abre sem ele. `UmItemEstragadoNaoImpedeOPerfilDeAbrir` |
| Alta | Depois de um erro na leitura, o microfone continuava aberto e não ligava mais | Só fechar o programa resolvia, com o microfone em uso até lá | A sessão solta o microfone ao falhar. `DepoisDeUmErroDaParaLigarDeNovo` confere que dá para recomeçar; a soltura do microfone em si foi conferida pela leitura do código |
| Alta | Um erro que se repetisse no desenho abria uma janela de aviso por cima da outra | A tela ficaria presa | Só um aviso por vez, e o erro vai para `falhas.txt` |
| Alta | Ao desligar e ligar o microfone, o tempo de resposta sumia da tela e a análise continuava o som anterior | Medida ausente, e sons das duas vezes emendados | O contador passou a ser do motor, e cada captura recomeça limpa. `ligar_de_novo_mede_o_tempo_certo` falhava antes em 84 quadros |
| Média | Erros do banco apareciam em inglês técnico (disco cheio, arquivo em uso) | A pessoa não sabia o que fazer | Cada caso tem um texto em português com a saída |
| Média | Não havia registro de falhas inesperadas | Impossível descobrir a causa em outro computador | `falhas.txt`, só local, com o tipo e o lugar do erro, sem mensagem, voz ou palavras |
| Média | Reinstalar outra compilação da mesma versão criaria duas entradas no Windows | Desinstalação confusa | Cada pacote entregue passa a ter um número novo |
| Baixa | Um "é" digitado como duas letras perdia o acento | Pronúncia errada e palavra repetida | O texto é unificado antes de guardar |
| Baixa | A tela do OBS lia o plugin inteiro duas vezes por segundo | Gasto à toa | Uma vez por segundo |
| Baixa | Código sem uso: `Distribuidor.Ativos`, `Contexto.AvisarMudanca` e um ramo repetido em `fonemas.cpp` | Manutenção | Removido |

**Depois da auditoria:** os itens abaixo marcados para Análise acústica, Treinamento, Compatibilidade, OBS e Interface foram tratados na 0.9.2. O resultado de cada um está em [etapas.md](etapas.md), etapas 12 a 17.

## Funções incompletas

| Gravidade | O que falta | Onde entra |
|---|---|---|
| Alta | Nunca foi usado em Windows 10 ou 11 comuns nem com microfone físico | Compatibilidade |
| Alta | Reconhecimento de palavras: 27,9% de acerto sem amostras, com 9,1 alarmes por hora | Reconhecimento |
| Média | Não há cópia de segurança dos perfis nem como voltar a um treino anterior | Treinamento |
| Média | Gravar uma amostra com o microfone pausado ou desconectado espera sem fim, até a pessoa cancelar | Treinamento |
| Média | Leitor de tela e telas em 125% e 150% não foram testados | Interface |
| Média | Os pacotes não têm assinatura digital | Versão 1.0 |

## Resultados inconsistentes

| Gravidade | Problema | Onde entra |
|---|---|---|
| Média | Depois de um silêncio digital (microfone com botão de mudo), o detector pode tomar o ruído da sala por voz, porque o fundo conhecido sobe só 2 dB por segundo | Análise acústica |
| Média | 18,2% dos quadros de fundo ainda são marcados como voz | Análise acústica |
| Média | Um terço dos formantes difere mais de 10% do Praat | Análise acústica |
| Média | O uso de processador com muitas palavras treinadas (DTW) nunca foi medido, só com palavras escritas | Compatibilidade |

## Riscos de estabilidade que continuam

| Gravidade | Risco | Situação |
|---|---|---|
| Baixa | Se faltar memória dentro da análise, o motor encerra o programa | Aceito por enquanto: ficaria sem saída útil |
| Baixa | Um driver que avisa sem entregar som não seria visto como microfone mudo | Compatibilidade |
| Baixa | Se a fila de palavras ou de fonemas encher, a perda não é contada | Desempenho |
| Baixa | Se o arquivo de perfis for apagado à mão, comandos antigos do OBS podem apontar para outra palavra | OBS |

## Dependências

Nenhum pacote NuGet, direto ou indireto, tem falha de segurança conhecida, e todos estão na última correção da série 10 (`dotnet list package --vulnerable` e `--outdated`). clang-tidy só apontou avisos de estilo e acessos já protegidos por verificação. ASan e UBSan passaram.

## Prioridades

1. Uso em um Windows 10 ou 11 comum, com microfone físico.
2. Acerto das palavras e alarmes falsos.
3. Silêncio e ruído, que afetam tudo o que vem depois.
4. Cópia de segurança e volta a um treino anterior.
5. Acessibilidade e escala da tela.
