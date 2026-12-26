# Etapas, resultados e pendências

Uma etapa só é marcada como **concluída** quando todos os seus requisitos foram validados. Sinais gerados por fórmula conferem contas; nunca contam como resultado com voz real.

| Etapa | Estado |
|---|---|
| 1. Infraestrutura | Implementada, com pendências |
| 2. Captura de áudio com WASAPI | Implementada, com pendências |
| 3. Análise acústica | Implementada, com pendências |
| 4. Reconhecedor fonético | Implementada, com pendências |
| 5. Sílabas e palavras | Implementada, com pendências |
| 6. Treinamento com a voz da pessoa | Implementada, com pendências |
| 7. Interface | Implementada, com pendências |
| 8. Integração com o OBS | Implementada, com pendências |
| 9. Desempenho | Implementada, com pendências |
| 10. Beta 0.9.0 | Implementada e testada no Windows Server; ainda não publicada |
| 11. Auditoria técnica | Concluída; o que ficou para as próximas etapas está em [auditoria.md](auditoria.md) |
| 12. Revisão da análise acústica | Concluída, com limites em ruído forte |
| 13. Revisão do reconhecimento | Melhorou em tudo o que foi medido; o acerto de palavras ainda é baixo |
| 14. Revisão do treinamento | Implementada; falta gente treinando com o próprio microfone |
| 15. Compatibilidade | Implementada; falta um notebook comum |
| 16. Revisão do OBS | Implementada, com pendências |
| 17. Revisão da interface | Implementada; falta um leitor de tela de verdade |
| 18. Segurança | Concluída; veja [seguranca.md](seguranca.md) |
| 19. Bateria final | Passou em máquinas virtuais; **não aprovada** para PC comum e microfone físico, que faltam |
| 20. Versão 1.0 | Preparada, **não publicada**; veja o [relatório](relatorio.md) |

Os números das etapas 2 a 10 são das versões 0.9.0 e 0.9.1. Os da 0.9.2 estão nas etapas 12 a 20.

## Etapa 1: infraestrutura

| Requisito | Como é conferido |
|---|---|
| Motor em C++20 com MSVC e CMake | Compilação automática no Windows, com avisos tratados como erros |
| ABI C | `abi_c.c`, compilado como C puro |
| Comunicação entre C++ e C# | Testes em C# que passam pelo motor nativo |
| Janela em WPF | A compilação automática abre a janela, confere a resposta do motor e guarda a imagem |
| Memória e threads | Testes do motor com ASan, UBSan e TSan no Linux |

Pendências:

- Abrir o aplicativo no Windows 10 e no Windows 11. A compilação automática usa o Windows Server, que não substitui esse teste.

## Etapa 2: captura de áudio

| Requisito | O que existe |
|---|---|
| Seleção de microfones | Lista do Windows, com escolha fixa ou acompanhando o microfone padrão |
| Sensibilidade | Ganho de -20 a 40 dB |
| Buffers circulares | Filas sem travas; toda perda é contada e marcada |
| Conversão de amostragem | De 8 a 192 kHz para 16 kHz, com fase linear |
| Ruído | Corte abaixo de 60 Hz; redução opcional, limitada a 12 dB por faixa |
| Saturação | Separa som já cortado na entrada de excesso de sensibilidade |
| Atividade vocal | WebRTC VAD confirmado pela distância até o ruído de fundo (trocado na etapa 12) |
| Reconexão | Nova tentativa a cada 0,25 s a 2 s; pausa solta o microfone |

### Resultados com voz real

Corpus LapsBM do FalaBrasil: 700 frases em português brasileiro, 35 pessoas, microfones comuns e sala sem tratamento. O áudio é lido de arquivo, então isto não testa o microfone nem o WASAPI. Para repetir: `python validacao/voz_em_gravacoes.py quadros_wav pasta-do-corpus`.

| Medida (rigor 2) | Resultado |
|---|---|
| Gravações sem nenhuma voz detectada | 0 de 700 |
| Quadros altos marcados como voz | 98,1% (pior gravação: 92,8%) |
| Quadros de fundo marcados como voz | 18,2% (em 640 gravações) |

Os limites desses indicadores estão no próprio script: o corpus não traz a marcação manual de início e fim da voz.

Essas gravações mudaram o motor em dois pontos:

- Várias têm um desvio constante no sinal que escondia o volume da voz. O nível passou a ser medido depois do corte de graves.
- O WebRTC VAD sozinho marcava 38% do fundo como voz. A comparação com o ruído de fundo reduziu para 18%, e a cobertura dos quadros altos passou de 99,0% para 98,1%.

O corpus é baixado de <https://gitlab.com/fb-audio-corpora/lapsbm16k>. O FalaBrasil o publica com licença MIT no <https://huggingface.co/datasets/falabrasil/lapsbm>. O áudio não entra neste repositório.

### Falhas simuladas

Uma fonte controlada provoca microfone ausente, queda, troca de taxa e pausa. O teste confere a reconexão, a soltura do microfone, a contagem de quadros e a parada imediata.

### Pendências

- Captura contínua, latência e estabilidade com um microfone de verdade no Windows 10 e no 11. A captura pelo WASAPI só foi conferida no Windows Server, com um microfone virtual (veja a etapa 10).
- Desconectar e reconectar um microfone USB de verdade.

## Etapa 3: análise acústica

Cada quadro de 10 ms sai com nível em RMS e dBFS, espectro por FFT, frequência fundamental por YIN, três formantes por LPC, oito harmônicos, relação harmônico-ruído, timbre (centroide, corte de 85% e planura), entonação, tipo e duração do som, e pausas. Nada disso usa rede neural. A interface padronizada é a estrutura `vz_quadro`, em `motor/include/vozcore/vozcore.h`.

### Sinais de referência

`motor/testes/testes_analise.cpp` gera sinais com resposta conhecida. Tolerâncias conferidas: F0 até 1%, de 70 a 500 Hz; formantes de quatro vogais até 6% ou 40 Hz; pico do espectro até 0,1 dB; inclinação do tom até 1,5 semitom por segundo.

### Voz real, comparada com o Praat

Uma em cada cinco gravações do LapsBM (140 frases, 47.031 quadros com voz). O Praat é uma referência independente, não a verdade. Para repetir: `python validacao/analise_contra_praat.py quadros_wav pasta-do-corpus --uma-a-cada 5`.

| Medida | Resultado |
|---|---|
| Mesma decisão sobre haver vibração das pregas vocais | 90,5% |
| F0 a menos de 5% do Praat | 98,2% |
| F0 a mais de 20% do Praat | 1,3% |
| Diferença mediana em F1, F2 e F3 | 22, 28 e 55 Hz |
| F1, F2 e F3 a menos de 10% do Praat | 62,8%, 72,3% e 68,1% |

A frequência fundamental é confiável. Os formantes têm mediana próxima, mas cerca de um terço dos quadros difere mais de 10%. O reconhecimento não deve depender só deles.

### Pendências

- Entonação, timbre e pausas só foram conferidos com sinais de referência. Falta uma avaliação com voz real marcada por pessoas.
- Repetir as medidas com o microfone de quem vai usar.

## Etapa 4: reconhecedor fonético

- **Fonemas:** 35 sons do português brasileiro, mais o silêncio. O motor devolve sons, não letras. `vz_pronunciar` mostra a diferença: "chá" e "xá" viram "ʃ a".
- **Modelo:** MFCC e HMM com gaussianas, sem rede neural. O HMM foi necessário porque os formantes sozinhos não são confiáveis (etapa 3) e a comparação por DTW não separa sons dentro da fala contínua. O DTW entra na etapa 5, com as amostras da pessoa.
- **Transições:** cada fonema traz início, duração, som anterior e segunda opção.
- **Rejeição:** abaixo da confiança mínima (0,5 por padrão), o som sai marcado como rejeitado. Ruído constante não gera nenhum som aceito.
- **Atraso:** a decisão sai 160 ms depois do som.
- **Custo:** cerca de 1% de um núcleo da máquina de desenvolvimento. O modelo ocupa 0,5 MB.

### Resultados com voz real

Oito pessoas do LapsBM que não participaram do treino nem dos ajustes: 160 frases e 7.133 fonemas. A referência é o alinhamento automático entre a frase escrita e o áudio, feito pelo próprio modelo, e não a transcrição de um foneticista. Isso favorece um pouco o resultado.

| Avaliação | Resultado |
|---|---|
| Sons recortados da fala, com limites conhecidos | 69,8% certos |
| Fala contínua: taxa de erro de fonemas | 36,4% (21,9% trocados, 11,0% perdidos, 3,4% inseridos) |
| Diferença entre a confiança informada e a real | 2,8 pontos, em média |
| Com confiança de pelo menos 0,5 | 84,6% dos sons, 77,3% certos |
| Com confiança de pelo menos 0,7 | 50,7% dos sons, 87,2% certos |

| Grupo | Som certo | Grupo certo |
|---|---|---|
| Vogais | 60,3% | 74,1% |
| Vogais nasais | 62,2% | 72,1% |
| Plosivas | 75,9% | 85,3% |
| Fricativas | 80,3% | 84,6% |
| Africadas (tʃ, dʒ) | 82,8% | 84,2% |
| Nasais | 76,2% | 80,5% |
| Vibrante | 72,6% | 72,6% |
| Semivogais | 40,8% | 41,4% |
| Laterais (l, ʎ) | 39,5% | 42,4% |

Cerca de um em cada três sons ainda sai errado em fala corrida. Os pontos mais fracos são vogais vizinhas, como /a/ e /e/, semivogais e laterais.

### Pendências

- Sons ditos isoladamente. O corpus só tem frases; o teste de sons recortados não é a mesma coisa. Faltam gravações de sons soltos.
- Melhorar com mais vozes ou com a adaptação à voz da pessoa (etapa 6).

## Etapa 5: sílabas e palavras

- **Vocabulário:** só existe o que a pessoa cadastrar, com ou sem amostras da própria voz. Não há transcrição nem modelo generativo.
- **Variações:** uma palavra aceita várias formas ("você, ocê"), e a conversão para sons já prevê as mais comuns.
- **Busca:** cada palavra é uma sequência de HMM que disputa com o reconhecedor de fonemas. Ela só aparece se explicar o som quase tão bem quanto ele, e assim o que não foi cadastrado é rejeitado.
- **Palavras parecidas:** as que ocupam o mesmo trecho disputam pela confiança, som a som. O motor informa também a segunda colocada.
- **Amostras:** são comparadas por DTW. Mudam a confiança, não a busca.
- **Sílabas e palavras com menos de quatro sons:** só valem ditas sozinhas, entre dois silêncios. No meio da fala apareceriam por acaso o tempo todo.
- **Atraso:** a palavra é confirmada 240 ms depois de terminar.

### Resultados com voz real

As mesmas oito pessoas do teste da etapa 4. A referência de tempo é o alinhamento automático.

**No meio da fala**, só com a escrita. Vocabulário de 50 palavras de cinco letras ou mais, metade ausente das frases; 10 sorteios, 287 ocorrências em 2,1 h de busca, percorridas em menos de 1 minuto (`validacao/palavras.py`).

| Confiança mínima | Palavras achadas | Alarmes falsos por hora |
|---|---|---|
| 0,5 | 41,8% | 36,7 |
| 0,7 (padrão) | 27,9% | 9,1 |
| 0,8 | 19,9% | 3,3 |

**Com uma amostra da própria voz**, também no meio da fala. Doze pessoas fora do treino, 25 palavras cada, 98 repetições. Quatro dessas pessoas também serviram para calibrar a confiança (`validacao/palavras_com_amostras.py`).

| Confiança mínima | Achadas sem amostra | Achadas com uma amostra | Avisos errados, sem e com |
|---|---|---|---|
| 0,5 | 12,2% | 40,8% | 3 e 15 |
| 0,7 | 8,2% | 30,6% | 2 e 10 |

**Palavras isoladas**, só com a escrita. O corpus só tem frases, então cada palavra foi recortada e posta entre silêncios da mesma gravação. O recorte é mais curto e mais difícil que uma palavra dita sozinha. Vocabulário de 30 palavras de qualquer tamanho, incluindo "a", "de" e "em"; 1.196 cadastradas e 4.740 desconhecidas (`validacao/isoladas.py`).

| Confiança mínima | Certas | Trocadas por outra | Desconhecidas aceitas |
|---|---|---|---|
| 0,3 | 42,7% | 1,3% | 2,7% |
| 0,5 | 33,7% | 0,3% | 0,7% |
| 0,7 (padrão) | 22,8% | 0,1% | 0,2% |

Entre as palavras que a mesma pessoa repete, quase todas curtas como "se", "de" e "que", uma amostra levou os acertos com 0,7 de 4,3% para 9,0%.

**Leitura:** o reconhecedor quase não inventa palavras, mas perde muitas. Hoje ele serve para comandos escolhidos com cuidado, de preferência longos, com amostras da pessoa. Não serve para acompanhar tudo o que é dito.

### Pendências

- **Acerto baixo.** A maioria das palavras ditas ainda não é reconhecida com a confiança padrão. A etapa não pode ser dada como concluída assim.
- Medir com palavras gravadas de propósito, sozinhas, com amostras feitas nas mesmas condições. É o uso previsto e o corpus não permite testar.
- Medir pares muito parecidos, como "gato" e "pato", ditos por pessoas.

## Etapa 6: treinamento com a voz da pessoa

- **O que se cadastra:** vogais, fonemas, sílabas e palavras, com quantas amostras a pessoa quiser.
- **Efeito:** vogais e fonemas ajustam o modelo fonético. Sílabas e palavras ajustam o modelo e também passam a ser procuradas na fala.
- **Conferência da gravação:** recusa por falta de voz, duração, ruído (menos de 15 dB acima do fundo), saturação ou voz encostada no começo ou no fim. A saturação é percebida pelo topo achatado, mesmo quando o volume foi reduzido depois.
- **Melhora sem treinar tudo:** as médias do modelo são puxadas para a voz da pessoa (MLLR e MAP), sempre a partir do modelo original. Leva cerca de 2 ms por amostra nesta máquina.
- **Banco:** SQLite em `%LOCALAPPDATA%\VozCore\perfis.db`, com perfis, itens, características das amostras e o modelo ajustado. Dá para criar, editar, excluir, exportar e importar.

### Proteção dos dados de voz

- A gravação original não é guardada. Só fica se a pessoa autorizar no perfil, e retirar a autorização apaga na hora as que existem.
- Amostras, áudio e modelos são cifrados com AES-256-GCM. A chave é protegida pela conta do Windows (DPAPI), então copiar o arquivo não basta para lê-los.
- Nomes de perfis e as palavras cadastradas **não** são cifrados no banco.
- O que é excluído é sobrescrito com zeros no arquivo.
- A exportação é sempre cifrada com uma senha de pelo menos 8 caracteres. A importação confere tudo e cria um perfil novo, sem misturar com os existentes.

### Resultados com voz real

**Aceitação de amostras.** 984 palavras recortadas de frases das oito pessoas do teste, com fundo da própria gravação. As condições ruins são as mesmas gravações, estragadas de propósito (`validacao/gravacoes.py`).

| Condição | Aceitas | O esperado |
|---|---|---|
| Como foram gravadas | 94,8% | Todas |
| Ruído a 5 dB da voz | 0,0% | Nenhuma |
| Saturadas | 0,0% | Nenhuma |
| Começo perdido | 6,0% | Nenhuma |

**Ganho com o ajuste do modelo.** Erro de fonemas em 10 frases por pessoa que não entraram no ajuste (`validacao/adaptacao.py`).

| Palavras de exemplo | Erro médio |
|---|---|
| 0 | 37,9% |
| 10 | 37,5% |
| 30 | 36,8% |
| 60 | 36,6% |

O ganho é pequeno, e uma das oito pessoas piorou (de 37% para 39%). O ganho das amostras no reconhecimento de palavras é bem maior e está na etapa 5.

### Pendências

- Gravar amostras pelo microfone, com uma pessoa cadastrando a própria voz do começo ao fim.
- Medir o ganho com vogais e sons soltos; o corpus não tem essas gravações.

## Etapa 7: interface

Segue a referência aprovada: tema escuro, detalhes roxos e navegação lateral. O mascote ficou de fora, porque as diretrizes desta versão não permitem personagens.

| Tela | O que faz |
|---|---|
| Início | Liga, pausa e encerra a captura; volume, tom, entonação, timbre, atividade, fonemas, sílabas, palavras, histórico, latência, espectrograma e espectro |
| Análise de voz | Dez segundos de volume, tom e espectrograma, e todas as medidas do quadro atual |
| Treinamento | Grava, confere e exclui amostras de sons, sílabas e palavras |
| Vocabulário | Cadastra, edita e exclui sílabas e palavras, mostrando como cada uma soa |
| Perfis | Cria, renomeia, exclui, importa e exporta; autorização para guardar gravações |
| Integração OBS | Ver a etapa 8 |
| Configurações | Microfone, sensibilidade, limpeza do som, rigor, confiança mínima e ritmo do desenho |
| Diagnóstico | Captura, perdas, tempo de resposta e consumo, com relatório para copiar |

- Todo número vem do motor ou do sistema. O que não existe aparece como "–", nunca como zero ou exemplo.
- "Transcrição", na referência, virou **Histórico**: só entram as palavras cadastradas.
- A latência mostrada soma a medição do motor e os 160 ms que o reconhecedor espera para decidir um fonema.
- "Voz escura" e "voz brilhante" são os 10% de cada ponta entre as 35 pessoas do LapsBM.
- O desenho roda de 10 a 60 vezes por segundo e para quando a janela é minimizada. A leitura do motor tem thread própria e não depende dele.

### Como é conferida

A compilação automática abre o programa no Windows, cadastra sete palavras, passa uma frase real do LapsBM pelo caminho do microfone, exige que alguma palavra seja reconhecida e guarda a imagem de cada tela.

### Pendências

- Usar com microfone em um Windows 10 e um Windows 11 de verdade, com telas em 100%, 125% e 150%.
- Leitor de tela: os controles têm nome, mas falta testar com o Narrador.

## Etapa 8: integração com o OBS

| Requisito | Como ficou |
|---|---|
| API local | Named Pipe só de leitura, com atividade, volume, tom, entonação, fonemas e palavras ([formato](api-local.md)) |
| Plugin nativo | Fonte "Indicador do VozCore": microfone, falando ou silêncio, volume, som atual e última palavra |
| Comandos | OBS WebSocket: trocar de cena, mostrar ou esconder uma fonte, silenciar, começar e parar de gravar, salvar o replay |
| Informações transmitidas | Cada dado liga e desliga; tudo começa desligado |
| Fontes do OBS | O plugin, ou uma fonte de texto comum com um modelo |
| Reconexão | O plugin tenta a cada 1 s; os comandos, de 1 a 10 s |
| Diagnóstico | Estado das conexões, versão do OBS, comandos feitos e o último recusado, com o motivo |
| Proteção | Só a mesma conta do Windows, sem rede; senha do OBS cifrada pelo Windows |
| Sem GPU dedicada | O plugin desenha no processador; nos testes o OBS roda com vídeo por software |

- **Começar ou encerrar uma transmissão não é um comando disponível.** O reconhecedor ainda confunde palavras, e um engano colocaria a pessoa no ar.
- A mesma palavra só repete o comando depois de 1,5 s.

### Conferência em um OBS de verdade

`VozCore.ProvaDoObs` abre o OBS, passa uma frase real do LapsBM pelo motor e confere 19 pontos: conexão com senha, imagem do plugin mudando com a fala, três comandos disparados por palavras da frase, fechamento e volta dos dois programas e senha errada.

| OBS | Resultado |
|---|---|
| 30.0.2 no Linux | 19 de 19 |
| 33.0.1 no Windows Server 2022 e 2025 | 19 de 19 |

### Pendências

- Instalar o plugin pelo botão do VozCore em um OBS instalado (o teste usa o OBS portátil).
- Usar durante uma gravação ou transmissão real, com microfone.

## Etapa 9: desempenho

Medido na compilação automática, em máquinas virtuais de 4 núcleos (Xeon 8370C, 2,8 GHz) sem placa de vídeo, com 50 frases reais do LapsBM.

### Motor

Tempo médio de processador para cada 10 ms de som, no Windows Server 2022:

| Situação | Antes | Depois |
|---|---|---|
| Sem palavras cadastradas | 184 µs | 69 µs |
| 30 palavras | 191 µs | 78 µs |
| 200 palavras | 243 µs | 131 µs |
| 30 palavras e redução de ruído | 204 µs | 91 µs |

- 62% do tempo ia para dois laços: a busca do tom (YIN) e a pontuação dos fonemas. O compilador não os acelerava, porque isso muda a ordem das somas. `lote.hpp` faz as contas de quatro em quatro, com instruções que todo processador de 64 bits tem.
- Os resultados são os mesmos: em 23.358 quadros, 9 mudaram, sempre no último algarismo mostrado. As palavras e os fonemas reconhecidos foram os mesmos.
- Com 30 palavras, o motor usa menos de 1% de um núcleo. Dividir o trabalho em mais threads só gastaria mais, então o motor continua com uma thread para a captura e uma para a análise.

### Interface

Quase todo o consumo do programa é o desenho da tela inicial. Medido na 0.9.2, em máquinas virtuais de 4 núcleos, sem placa de vídeo. O processador é o de uma rodada, com até 11 pontos a menos na seguinte; a memória cobre as duas:

| Modo | Windows Server 2022 | Windows Server 2025 | Memória |
|---|---|---|---|
| Minimizada, com a análise ligada | 1,5% de um núcleo | 1,4% de um núcleo | 124 a 133 MB |
| Leve | 11,4% | 12,8% | 136 a 142 MB |
| Completo | 19,2% | 20,9% | 131 a 153 MB |
| Completo, 60 desenhos por segundo | 27,9% | 32,4% | 125 a 174 MB |
| Completo, com a placa imitada pelo Windows | 53,3% | 53,1% | 145 a 181 MB |

- As medidas da 0.9.0 e da 0.9.1 eram menores e **estavam erradas**. Usavam o tempo que o Windows cobra a cada batida do relógio, que não vê trabalho curto e chegou a marcar 0,0% com a tela desenhando. Agora o VozCore conta ciclos do processador, e um teste confere a conta.
- Sem placa de vídeo, o Windows imita uma no processador, e isso gasta mais do que o dobro do desenho por software do WPF. O programa reconhece esse caso e escolhe o desenho por software.
- O **modo leve** desenha 10 vezes por segundo e desliga o espectro da tela inicial. O reconhecimento e o OBS não mudam.
- Os números da tela passaram a mudar 10 vezes por segundo, e o espectrograma é copiado em blocos. Isso reduziu a memória pedida por segundo de 2,5 para 2,1 MB, mas, sozinho, **não baixou o processador de forma clara**.
- Em um computador com vídeo integrado, o desenho fica com ele e o processador deve gastar menos. Isso ainda não foi medido.

### Estabilidade

`VozCore.ProvaLonga` passa fala real pelo motor, pelo painel e pela conexão local, mais rápido que o tempo real, trocando uma palavra do vocabulário a cada frase.

| Onde | Som | Perdas | Memória |
|---|---|---|---|
| Linux, 700 frases | 24 h | 0 de 8.640.327 quadros | de 564 para 565 MB, com as frases carregadas |
| Windows Server 2025, 100 frases | 3 h | 0 de 1.080.319 quadros | de 96 para 91 MB |

O maior tempo para 100 ms de som foi de 17 ms.

### Pendências

- Medir em um notebook comum de 8 GB, com Windows 10 e 11.

## Etapa 10: Beta 0.9.0

| Requisito | Como é conferido |
|---|---|
| Compilação para Windows x64 | Compilação automática no Windows Server 2022 e 2025 |
| Instalador MSI | Instala, abre, reconhece uma frase, repara e remove; os perfis da pessoa ficam |
| Versão portátil | Abre de uma pasta com espaço e acento e guarda tudo nela |
| Captura real | `VozCore.ProvaDoMicrofone`: a frase toca na saída de som e volta pelo WASAPI, por um cabo de áudio virtual |
| Falhas de dispositivo | Durante o uso, o microfone é desativado e reativado duas vezes, e o serviço de áudio do Windows é parado e religado uma vez; o motor também tem testes com microfone mudo, ocupado e com erro |
| Documentação | [Guia](guia.md), com requisitos, instalação e problemas conhecidos |

### Resultado da captura

Medido em 23/12/2026, com a mesma frase do LapsBM tocada sem parar por três minutos, confiança mínima de 0,5 e três palavras cadastradas. O cabo virtual passa pelo WASAPI de verdade, mas não tem o ruído, a distância e o driver de um microfone físico.

| | Windows Server 2022 | Windows Server 2025 |
|---|---:|---:|
| Tempo para abrir o microfone | 0,29 s | 0,30 s |
| Frases com as três palavras | 29 de 29 | 29 de 29 |
| Som perdido em 3 min | 0 | 0 |
| Do som no Windows ao fim da análise, mediana | 12,1 ms | 2,5 ms |
| O mesmo, em 99% das vezes | 12,3 ms | 12,4 ms |
| O mesmo, no pior caso | 13,3 ms | 13,4 ms |
| Volta depois de reativar o microfone | 0,5 s | 0,5 s |
| Volta depois de religar o serviço de áudio | menos de 0,1 s | 0,1 s |

A mediana muda entre execuções, conforme o alinhamento dos blocos de som: no Windows Server 2022, outra execução deu 2,4 ms. A frase é sempre a mesma, então o acerto dela não representa o reconhecimento em geral, que está na etapa 5.

### Critérios para publicar

A versão só é publicada se toda a compilação automática passar. Cada pacote publicado é o mesmo que passou nos testes.

### Pendências

- Instalar e usar em um Windows 10 e um Windows 11 comuns, em um notebook de 8 GB. A compilação automática só oferece o Windows Server.
- Usar com um microfone físico e tirar o cabo durante o uso.
- O reconhecimento de palavras sem treinamento ainda erra bastante (etapa 5).
- Os arquivos não têm assinatura digital, e o Windows pode avisar ao abrir.

## Etapa 12: revisão da análise acústica

O WebRTC VAD deu lugar a um detector próprio, treinado com as vozes do corpus. Justificativa: o antigo perdia mais da metade da fala de quem fala baixo ou longe do microfone, e tomava ruído por voz depois de um silêncio digital. A mudança também baixou o custo do motor de 1,07% para 0,75% de um núcleo.

Oito pessoas, 80 gravações reais; o volume e o ruído são acrescentados por conta (`validacao/analise_em_condicoes.py`). "Pausa" é a parte das pausas marcada como voz: quanto menor, melhor. As oito pessoas não treinaram o detector.

| Condição | Fala achada, antes | Agora | Pausa, antes | Agora |
|---|---|---|---|---|
| Gravação original | 96,1% | 96,7% | 8,3% | 8,9% |
| 35 dB mais baixa | 45,1% | 96,6% | | 8,3% |
| Ruído branco, 20 dB | 81,2% | 92,2% | | 4,9% |
| Ruído branco, 10 dB | 36,0% | 84,2% | | 1,6% |
| Ruído branco, 5 dB | 16,1% | 66,5% | | 0,5% |
| Ventilador, 10 dB | 88,5% | 75,2% | 26,2% | 12,3% |
| Outras pessoas falando, 10 dB | | 98,2% | 19,0% | 23,1% |
| Depois de 5 s em silêncio digital | | 96,7% | 25,5% | 8,9% |

- **Tom:** a mais de 20% do Praat em 1,0% dos quadros (era 1,3%); com ventilador a 10 dB, 11,8% (era 22,8%).
- **Formantes em vogais** a menos de 10% do Praat: F1 76%, F2 88% e F3 81% (eram 73%, 85% e 77%). Nas vozes graves, de 60%, 70% e 58% para 76%, 86% e 82%.
- **Vozes agudas e trechos fracos** continuam mais difíceis: F1 certo em 68% e 41%.
- **Som cortado por excesso** estraga os formantes (56%). O programa avisa da saturação.
- **Volume:** 0,10 dB de diferença para o Praat, na mediana. **Entonação:** mesma direção em 89,9% dos trechos, em 140 frases.

**Pioraram:** o ventilador forte esconde mais fala, em troca de metade dos falsos avisos; e outras pessoas falando ao fundo passam um pouco mais por voz.

## Etapa 13: revisão do reconhecimento

Modelo novo, com mais vozes, cópias com ruído e velocidades diferentes, e um ajuste final que corrige as confusões entre sons parecidos. Continua sendo HMM com gaussianas.

**A prova usa gente e gravações novas:** 71 pessoas do corpus CETUC, 994 frases e 46.232 fonemas, que não entraram no treino, na calibração nem na escolha dos limites. A versão 0.9.1 inteira foi medida nas mesmas gravações. A referência é o alinhamento automático entre a frase e o áudio, que não foi conferido por foneticistas.

| Fala contínua | 0.9.1 | 0.9.2 |
|---|---|---|
| Erro de fonemas | 55,5% | 47,6% |
| Vogais certas | 60,8% | 65,5% |
| Vogais nasais | 35,9% | 46,8% |
| Fricativas | 59,0% | 67,5% |
| Nasais | 44,1% | 53,5% |
| Certos, com confiança de 0,7 ou mais | 67,5% | 76,2% |

| Condição (213 frases, 3 por pessoa) | Erro na 0.9.1 | Na 0.9.2 |
|---|---|---|
| Normal | 54,5% | 46,3% |
| 25% mais rápida e aguda | 67,1% | 60,2% |
| 20% mais lenta e grave | 76,4% | 60,1% |
| 20 dB mais baixa | 58,4% | 46,3% |
| Ruído, 20 dB | 66,0% | 56,4% |
| Ruído, 10 dB | 78,3% | 69,9% |

**Palavras no meio da fala**, só com a escrita: vocabulário de 50 palavras, 251 ocorrências em 5,7 h de busca.

| Confiança mínima | Achadas, 0.9.1 | 0.9.2 | Alarmes falsos por hora, 0.9.1 | 0.9.2 |
|---|---|---|---|---|
| 0,5 | 23,9% | 30,3% | 137,7 | 31,7 |
| 0,7 (padrão) | 14,3% | 19,9% | 67,2 | 11,0 |
| 0,8 | 10,4% | 14,7% | 43,7 | 5,1 |

**Palavras recortadas e ditas sozinhas**, só com a escrita: vocabulário de até 30 palavras por pessoa, 7.188 cadastradas e 5.048 desconhecidas.

| Confiança mínima | Certas, 0.9.1 | 0.9.2 | Trocadas, 0.9.1 | 0.9.2 | Desconhecidas aceitas, 0.9.1 | 0.9.2 |
|---|---|---|---|---|---|---|
| 0,5 | 21,0% | 26,9% | 1,2% | 0,4% | 1,0% | 1,1% |
| 0,7 (padrão) | 13,7% | 19,0% | 0,7% | 0,2% | 0,4% | 0,4% |

Os números da 0.9.1 aqui são piores que os da etapa 5 porque o corpus é outro. É a medida mais justa para quem nunca foi ouvido pelo programa.

**Pendências:** o acerto de palavras ainda é baixo; não sabemos o sotaque de cada pessoa, então não há resultado por região; falta gente dizendo palavras soltas de propósito.

### Pausa em volta da palavra (0.13.0)

O programa sabia que a palavra foi dita sozinha olhando os 120 ms logo depois dela. Ali o som ainda ecoa, e a busca demora a voltar ao silêncio: nas gravações de ajuste, só 20% das palavras certas entre pausas eram marcadas. Agora ele olha de 80 a 200 ms depois, dentro do tempo que já esperava para confirmar. Não há atraso novo.

A regra foi escolhida com os livros lidos (Constituição e Código de Defesa do Consumidor) e medida uma vez, sem mudar mais nada, em pessoas do CETUC escolhidas antes. São 11 pessoas com palavras a medir, 10 palavras cadastradas para cada uma, 425 repetições. Cada palavra foi recortada de uma frase lida e posta entre pausas. As versões ouviram os mesmos sons.

| Com 50% de certeza e **Só quando dita sozinha** | 0.12.1 | 0.13.0 |
|---|---|---|
| Certas, com 5 amostras da pessoa | 12,7% | 35,3% |
| Certas, sem amostras | 15,8% | 32,2% |
| Trocadas por outra cadastrada | 0% | 0% |
| Outras palavras ditas sozinhas, aceitas por engano (1.060) | 0,3% | 0,6% |
| Disparos errados em 4,3 h de frases inteiras | 1 | 1 |

Nenhuma pessoa piorou. **Ainda é pouco**, e o recorte de uma frase lida é mais difícil que uma palavra dita de propósito: falta medir com isso. Estes números não se comparam com os de tabelas anteriores, que usaram outras pessoas e outras palavras.

**Certeza até 10%.** Antes o comando aceitava no mínimo 50%, e a sessão jogava fora o que viesse abaixo disso. Agora a pessoa escolhe até 10%. Nas mesmas gravações, com 5 amostras:

| Certeza | Certas, só sozinha | Erradas por hora de frases | Certas, em qualquer lugar | Erradas por hora de frases |
|---|---|---|---|---|
| 50% | 35,3% | 0,2 | 38,6% | 2,8 |
| 30% | 44,5% | 0,2 | 49,2% | 6,0 |
| 20% | 48,2% | 0,7 | 54,1% | 11,3 |
| 10% | 52,7% | 0,9 | 60,5% | 23,3 |

São 4,3 h de frases com 10 palavras cadastradas; as contas de "só sozinha" vêm de 1 a 4 disparos, então são aproximadas. De outras palavras ditas sozinhas, 2,0% foram aceitas com 10%, contra 0,6% com 50%. O padrão continua 50%.

**Tentado e deixado de fora:** dar mais peso às amostras da pessoa quando a palavra é dita sozinha. O acerto só subia junto com os enganos. Repetir: `validacao/alinhar.py` e `validacao/entre_pausas.py`.

## Etapa 14: revisão do treinamento

- **Conferência:** uma amostra que não parece com o que está escrito, ou que piora as já aprovadas, fica separada e não muda nada. A tela diz o motivo e a pessoa pode usá-la mesmo assim.
- **Versões:** até 20 por perfil. Dá para comparar uma antiga com a de agora, item por item, e voltar a ela.
- **Cópia de segurança:** uma por dia, cifrada. Se o arquivo de perfis se estragar, o programa oferece a cópia.

`VozCore.ProvaDoTreino` treina com palavras recortadas de gravações reais, pelo mesmo caminho do aplicativo. São 14 pessoas do CETUC que ficaram fora da prova da etapa 13. Os limites vieram principalmente das 4 pessoas de calibração do LapsBM, mas algumas escolhas também foram feitas olhando para estas 14; por isso o resultado pode ser um pouco otimista.

| Medida | Resultado |
|---|---|
| Amostras certas aceitas | 156 de 168 (92,9%) |
| As mesmas, 9 dB mais baixas | 49 de 54 (90,7%) |
| As mesmas, 20% mais rápidas | 34 de 35 (97,1%) |
| Amostras trocadas aceitas por engano | 3 de 84 (3,6%) |
| Palavra certa em primeiro lugar, sem treino | 85,9% |
| Depois de treinar com outras palavras | 90,0% (melhorou em 4 pessoas e piorou em 2) |
| Com amostras trocadas no meio, com e sem a conferência | 90,5% e 90,7% |

Nesse último teste a conferência **não fez diferença mensurável**: seis amostras trocadas em um perfil quase não estragam o modelo. O ganho dela é não deixar a amostra errada na comparação da própria palavra.

**Pendência:** nota mínima para fonemas isolados, que nenhum corpus permitiu medir.

## Etapa 15: compatibilidade

- **Ajuste automático:** o programa olha o uso do computador e desenha 30, 15 ou 10 vezes por segundo. Com até dois núcleos, já começa leve. O reconhecimento não muda.
- **Microfones:** formatos incomuns são convertidos pelo Windows. Com vários canais, um canal mudo ou invertido não apaga a voz. Um microfone que avisa e não entrega som é reaberto depois de 2 s.
- **Formatos provados:** com o microfone virtual no Windows Server 2022 e 2025, o programa acompanhou em 0,3 s a troca entre nove formatos, de 8 a 192 kHz, com um e dois canais, em 16 e 24 bits. Ouviu as três palavras em todos.
- **Vocabulário grande:** com 200 palavras e 10 amostras cada, o motor gasta 1,3% de um núcleo; o pior quadro de 10 ms levou 1,9 ms na máquina de desenvolvimento.

Os requisitos comprovados estão no [guia](guia.md).

**Pendência:** notebook comum de 8 GB, com microfone USB de verdade.

## Etapa 16: revisão do OBS

- Os comandos de uma palavra são feitos na ordem. "Começar a gravar" só conta quando o OBS está mesmo gravando: ao fechar um arquivo, ele responde que sim e não grava.
- Um OBS travado é percebido em até 21 s, sem perder som no VozCore.
- Uma palavra renomeada leva os comandos junto, e um comando não passa para outra palavra se o banco for trocado.

| OBS | Resultado |
|---|---|
| 30.0.2 no Linux, 30 min gravando e transmitindo com x264 | 28 de 28; 0 de 54.084 quadros perdidos; 339 de 339 frases ouvidas |
| 31.1.2 no Windows Server 2022 e 2025, 1 min | Passou; 0 quadros perdidos; 12 de 12 frases |
| 33.0.1 no Windows Server 2022 e 2025, 5 min | Passou; 0 quadros perdidos; 57 de 57 frases |

Com o OBS codificando pela CPU, o VozCore gastou de 2,4% a 3,2% de um núcleo, e o OBS, de 86% a 92%. A transmissão foi para um servidor na própria máquina. As duas versões no Windows são testadas de novo a cada compilação.

**Pendência:** transmissão de horas, para um serviço real.

## Etapa 17: revisão da interface

- A janela cabe em uma tela de 1366 por 768 com o Windows em 100%, 125% e 150%. Estreita, o menu mostra só os desenhos, com o nome ao passar o mouse.
- Atalhos: F5 liga e encerra, F6 pausa, Ctrl+1 a Ctrl+9 trocam de tela, F1 abre Sobre.
- Problemas do microfone são explicados em português, com o que fazer.
- A cada compilação, todas as telas são desenhadas nas três escalas, e texto cortado, botão cortado ou controle sem nome reprova a versão.

**Pendência:** uso com o Narrador do Windows por uma pessoa. O teste só confere que todo controle tem nome.

## Etapa 18: segurança

Relatório, provas e limitações em [seguranca.md](seguranca.md).

## Etapa 19: bateria final

As diretrizes não deram metas em números. A comparação é com o que elas pedem.

| O que as diretrizes pedem | Medido | Aprovado? |
|---|---|---|
| Tempo real | 99% das vezes, até 13,2 ms entre o som chegar ao Windows e a análise ficar pronta; pior caso, 19,2 ms | Sim, com microfone virtual |
| Só CPU | De 0,8% a 2,1% de um núcleo para o motor; cerca de 20% com a tela inicial aberta | Sim, em máquina virtual |
| Notebook de 8 GB | Até 174 MB no programa inteiro | **Não: nenhum notebook foi testado** |
| Windows 10 e 11 x64 | Windows Server 2022 e 2025; Windows 11 para ARM, com o programa traduzido | **Não: falta um PC comum** |
| Sem internet | 208 e 175 consultas ao Windows durante o uso, nenhuma conexão | Sim |
| Sem perder som | 48 h de fala acelerada: 17.280.214 de 17.280.214 quadros | Sim |
| Sem vazar memória | Na mesma prova, de 558 para 566 MB, com as frases de teste carregadas; parada em 566 MB nas últimas 18 h | Sim |
| Funcionar com o OBS | 30 min gravando e transmitindo, sem perdas (etapa 16) | Sim |
| Recuperar de falhas | Microfone desativado, serviço de áudio parado, OBS travado e OBS fechado: volta sozinho em todos | Sim, sem um cabo USB de verdade |
| Processador disputado | Um núcleo só, dividido com três contas pesadas, 1 min: nenhuma perda | Sim, em máquina virtual |

Em 15 min seguidos com o microfone virtual, ele ouviu 143 de 143 frases no Windows Server 2022 e 142 de 142 no 2025, sem perder som. No 2022 a memória subiu 48 MB, porque o .NET só limpa quando precisa. Repetido no Linux por 8 min, com a limpeza forçada no fim, o que estava em uso foi de 36,1 para 36,2 MB. A prova agora força essa limpeza antes de medir: repetida nos dois Windows, a memória não subiu.

Regressões achadas e corrigidas: o medidor de consumo marcava zero (etapa 9); fonemas e palavras que não cabiam na fila sumiam sem entrar na conta de perdas; o título das amostras ficava cortado em 125% e 150%.

A fala das provas é gravação real de um corpus. As 48 h rodaram mais rápido que o relógio, em 20 minutos, sem microfone.

A precisão com pessoas desconhecidas está na etapa 13. **O acerto de palavras em fala contínua é baixo**: com confiança mínima de 0,7, acha 2 em cada 10 palavras cadastradas, com 11 alarmes falsos por hora.

## Etapa 20: versão 1.0

- **Guias:** [uso](guia.md), [treinamento vocal](treinamento.md) e [OBS](obs.md), também copiados para a pasta do programa.
- **Pacotes:** instalador MSI, versão portátil, `SHA256SUMS.txt` e inventário de dependências no formato CycloneDX.
- **Instalação, atualização, reparo e remoção** são testados a cada compilação. Na atualização, uma versão antiga dá lugar à nova, e os perfis ficam.

A 1.0 não foi publicada. O que falta está no [relatório](relatorio.md).
