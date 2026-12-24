# Relatório para a versão 1.0

**A 1.0 ainda não pode ser publicada.** Falta um critério obrigatório: ninguém usou o VozCore em um computador comum com Windows 10 ou 11, nem com um microfone de verdade. O resto está pronto.

## Critérios

| Módulo | Estado |
|---|---|
| Análise acústica | Aprovado, com limites em ruído forte |
| Fonemas, sílabas e palavras | Funciona; o acerto em fala contínua é baixo |
| Treinamento e perfis | Aprovado com gravações; falta alguém treinando com o próprio microfone |
| Captura do microfone | Aprovado com microfone virtual; **falta um físico** |
| OBS | Aprovado nas versões 30.0.2, 31.1.2 e 33.0.1 |
| Interface | Aprovada; falta uma pessoa usando o Narrador |
| Segurança | Aprovada, com as limitações de [seguranca.md](seguranca.md) |
| Instalador e versão portátil | Aprovados no Windows Server 2022 e 2025; o instalador também no Windows 11 para ARM |
| Windows 10 e 11 x64 em notebook de 8 GB | **Não testado** |

## O que o programa faz

- Mede volume, tom, entonação, timbre e formantes em tempo real.
- Reconhece fonemas, sílabas e palavras cadastradas, em português do Brasil.
- Aprende com a voz da pessoa, com versões do treino para comparar e voltar atrás.
- Mostra a voz no OBS e comanda o OBS por palavras.
- Funciona sem internet e guarda os perfis cifrados. A gravação só é guardada com autorização.

## Desempenho comprovado

Em máquinas virtuais de 4 núcleos, sem placa de vídeo:

- Do som no Windows ao fim da análise: até 13,2 ms em 99% das vezes.
- Processador: 1,5% de um núcleo minimizado; cerca de 20% com a tela inicial aberta.
- Memória: até 174 MB.
- 48 h de fala acelerada e 30 min com o OBS gravando e transmitindo, sem perder som.

## Precisão com 71 pessoas que o programa não conhecia

| | 0.9.1 | 0.9.2 |
|---|---|---|
| Fonemas errados | 55,5% | 47,6% |
| Palavras achadas em fala contínua | 14,3% | 19,9% |
| Alarmes falsos por hora | 67,2 | 11,0 |

As duas últimas linhas usam confiança mínima de 0,7.

## Limitações conhecidas

- Perde a maioria das palavras ditas no meio de uma frase. Não use para nada em que uma falha cause prejuízo.
- Ruído forte, fala muito rápida ou muito lenta pioram o resultado.
- Os arquivos não têm assinatura digital, e o Windows avisa ao abrir.
- A transmissão de horas para um serviço real não foi testada.

## Para publicar

1. Instalar em um PC com Windows 10 ou 11 x64 e usar por 15 minutos com um microfone de verdade.
2. Tirar e recolocar o microfone durante o uso.
3. Corrigir o que aparecer, mudar a versão para 1.0.0 e criar a tag `vozcore-v1.0.0`. A compilação testa tudo de novo e só então publica.
