# Arquitetura

| Módulo | Pasta | Responsabilidade |
|---|---|---|
| Motor | `motor/` | Todo o processamento de voz, em C++20. Gera `vozcore_motor.dll`. |
| ABI C | `motor/include/vozcore/vozcore.h` | Única entrada do motor para outros programas. |
| Núcleo C# | `interface/VozCore.Nucleo/` | Traduz a ABI para C#, guarda os perfis de voz e distribui os resultados. Não depende de WPF. |
| Aplicativo | `interface/VozCore.App/` | Janela em WPF. Não faz contas de áudio. |
| Testes C# | `interface/VozCore.Testes/` | Exercitam o motor nativo de verdade, através da ABI. |

## Regras da ABI

- Só passam tipos de C, estruturas de tamanho fixo e um identificador opaco. Exceções de C++ não saem do motor.
- Toda mudança em função ou estrutura existente aumenta `VZ_VERSAO_ABI`. Até a Beta 0.9.0 a ABI ainda pode mudar; depois dela, recursos novos entram só como funções novas.
- O C# compara a versão da ABI ao iniciar e recusa um motor incompatível.
- `motor/testes/abi_c.c` é compilado como C puro e fixa a posição de cada campo.

## Caminho do áudio

1. **Captura.** O WASAPI entrega o som no formato do Windows. A thread de captura junta os canais, converte para 16 kHz e grava na fila. Ela nunca espera pela análise.
2. **Sensibilidade.** Cada quadro de 10 ms recebe o ganho escolhido e tem a saturação conferida. A saturação na entrada é detectada antes de qualquer conta.
3. **Filtros.** O padrão corta só o que está abaixo de 60 Hz, e o RMS e o pico são medidos em seguida, para que o desvio constante de alguns microfones não conte como volume. A redução de ruído é opcional, perde no máximo 12 dB por faixa e acrescenta 10 ms.
4. **Atividade vocal.** WebRTC VAD, com 30 ms para abrir e 80 ms para fechar.

A taxa de 16 kHz guarda sons de até 7,5 kHz, o que cobre os formantes e a maior parte da energia de fricativas como /s/ e /ʃ/. A conversão tem fase linear.

As filas são circulares, para uma thread que escreve e uma que lê, sem travas. Quando uma fila enche, a perda é contada e o próximo quadro sai marcado como descontinuidade.

Se o microfone some, a captura tenta reabrir em intervalos de 0,25 s a 2 s. Quando a pessoa usa o microfone padrão, a captura acompanha a troca feita no Windows. Pausar solta o microfone.

## Reconhecimento

Um quadro com voz vira 13 MFCC, junta-se aos vizinhos e recebe uma nota para cada estado de cada fonema. Essas notas alimentam duas buscas:

1. **Fonemas** (`reconhecedor.cpp`): qual sequência de sons do português explica melhor o que foi ouvido.
2. **Palavras** (`palavras.cpp`): se alguma palavra cadastrada explica o trecho quase tão bem quanto a sequência livre. As amostras da pessoa entram aqui, por DTW.

`Treinamento.cs` leva os perfis do banco ao motor. Trocar o modelo ou o vocabulário não para a captura: a análise espera a troca, e a thread de captura nunca espera.

## OBS Studio

Há dois caminhos preparados, e nenhum deles está implementado:

1. **Pelo aplicativo.** Cada integração implementa `IDestino`. O `Distribuidor` entrega os quadros e desliga só o destino que falhar, sem parar a análise.
2. **Por um plugin nativo.** O OBS carrega plugins em C, e o cabeçalho do motor já é testado em C puro.
