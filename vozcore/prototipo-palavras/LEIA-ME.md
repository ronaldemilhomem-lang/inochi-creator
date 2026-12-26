# Protótipo de palavras-chave

Uma segunda conferência, sem rede neural, para aceitar mais palavras ditas entre pausas. **Não faz parte do VozCore:** usa o motor como biblioteca e não muda nada nele.

## Como funciona

1. O trecho inteiro entre duas pausas é comparado com cada palavra cadastrada. O motor de hoje procura a palavra em qualquer ponto da fala.
2. **Régua:** as distâncias são comparadas com o que é normal entre as amostras da própria pessoa.
3. **Rivais:** a palavra precisa ganhar das outras cadastradas e dela mesma com um som trocado.
4. **Juiz:** uma regressão logística junta 21 medidas em uma nota. O resultado do motor também entra.
5. **Segunda chance:** dois "quase" seguidos da mesma palavra, em até 4 s, valem como um sim.

## Resultado, em 26/12/2026

**Prova:** 25 pessoas do CETUC (DVD 2), 10 palavras cada, 5 amostras, 1.606 repetições, 3.000 outras palavras e 12,8 h de frases. O juiz e os limites foram congelados antes (commit 4fed8db). "Hoje" é o motor da 0.13.0 adaptado com as amostras, como no aplicativo, e com "só quando dita sozinha".

| | Certas | Trocadas | Outras palavras aceitas | Disparos nas frases |
|---|---|---|---|---|
| Hoje, certeza 50% | 63,6% | 0,2% | 1,0% | 5 |
| Hoje, certeza 10% | 71,1% | 0,5% | 2,7% | 13 |
| Protótipo, limite rigoroso (1,0%) | 70,8% | 0,1% | 0,7% | 1 |
| Protótipo, limite aberto (2,0%) | 80,2% | 0,2% | 1,5% | 4 |

- **Com a mesma taxa de outras palavras aceitas que hoje (1,0%):** 75,7%, ou 12 pontos a mais (intervalo de 95%, sorteando pessoas: 6 a 18). Esse limite foi achado na própria prova, só para comparar.
- **Segunda chance, no limite rigoroso:** em 746 pares de tentativas, 71% passam na primeira e 91% em duas. Sem a regra, duas tentativas já dariam 87%.
- **Por pessoa:** no limite rigoroso, 18 das 25 melhoraram, 4 ficaram iguais e 3 pioraram.

**A prova rodou duas vezes.** Na primeira, a montagem jogou fora quase todas as palavras de quem começa a frase sem silêncio: sobraram 194 repetições. A montagem foi corrigida, e o programa deixou de parar quando nenhuma amostra de uma palavra serve. O juiz não mudou. As 12 pessoas dessa primeira vez formam o grupo A e as outras 13, ouvidas uma vez só, o grupo B:

| | Hoje, 50% | Protótipo, 1,0% | Protótipo, 2,0% | Com os mesmos enganos de hoje |
|---|---|---|---|---|
| Grupo A | 59,3% | 70,0% | 78,4% | 74,7% |
| Grupo B | 67,7% | 71,6% | 82,0% | 77,1% (+9 pontos; intervalo de -1 a 15) |

### Onde o motor de hoje perde as palavras

| | Livros (2) | Microfones comuns (16) | Prova A | Prova B |
|---|---|---|---|---|
| Aceita | 66,5% | 40,6% | 59,3% | 67,7% |
| Achada, nota baixa | 0,6% | 12,5% | 8,1% | 8,0% |
| Achada, pausa não percebida | 29,6% | 24,5% | 19,3% | 15,7% |
| Outra palavra ganhou | 0% | 4,2% | 1,8% | 1,3% |
| Não foi achada | 3,3% | 18,1% | 11,5% | 7,2% |

O plano supunha que a perda estava na nota. Está mais na pausa e na busca, e por isso o protótipo passou a comparar o trecho inteiro.

### Nas vozes de ajuste

Cada pessoa foi medida por um juiz treinado só com as outras, com 1,0% de outras palavras aceitas.

| | Livros | Microfones comuns |
|---|---|---|
| Hoje, 50% (0,9% e 1,0% de engano) | 66,5% | 40,6% |
| Só sons e DTW no trecho inteiro | 81,9% | 42,7% |
| Mais a régua | 83,8% | 49,8% |
| Mais a régua e as rivais | 80,1% | 52,1% |
| Tudo, com o motor junto | 92,5% | 60,8% |

O modelo fonético foi treinado com as vozes dos dois livros, então a coluna deles é otimista. Trocar a regressão por árvores ou por termos quadráticos não ajudou.

**Silêncio na adaptação:** adaptar o modelo à pessoa mexe também no modelo de silêncio. Deixá-lo como estava ajudou nos livros (66,5% para 88,8%), mas não na prova (63,6% para 61,6%). Sozinho, não vale mudar o motor.

## O que falta

- **Voz de verdade, de propósito, em um microfone comum.** Tudo aqui são recortes de frases lidas, postos entre pausas montadas com ruído de fundo.
- A meta é 80% com até 1% de outras palavras aceitas. O limite aberto chega a 80,2%, mas com 1,5%.
- O CETUC já serviu a outras medições do VozCore, sem lista de nomes. Nenhuma voz dele treinou o modelo nem o juiz.
- O gasto de processador não foi medido. O protótipo roda o reconhecedor de fonemas duas vezes.
- A segunda chance foi simulada juntando duas repetições; ninguém repetiu por não ter sido ouvido.

## Vozes de ajuste

- Constituição e Código de Defesa do Consumidor (FalaBrasil, MIT).
- [Multilingual Spoken Words Corpus](https://mlcommons.org/datasets/multilingual-spoken-words/) em português (MLCommons, CC BY 4.0): palavras recortadas do Common Voice, com microfones comuns. O fundo das pausas vem do LapsBM.

## Para repetir

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build --target trechos
pip install numpy numba "scikit-learn>=1.10"    # e ffmpeg, para o mswc
python montagens.py livro rotulos.jsonl casos/livro --sorteios 6   # rótulos: ../validacao/alinhar.py
python montagens.py mswc mswc casos/mswc --sorteios 3 --salas lapsbm16k
./rodar.sh build/trechos casos/*/*
python diagnostico.py hoje.tsv casos/*/*
python juiz.py casos/*/* --guardar juiz.json    # ajuste
python juiz.py prova/*/* --usar juiz.json       # prova (montagens com --frases 400)
```

Rode da pasta em que valem os caminhos dos rótulos. O programa `trechos` também aceita `--adaptar` e `--adaptar-sons` separados.
