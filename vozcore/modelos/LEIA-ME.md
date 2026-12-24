# Modelo fonético pt-br.vzf

HMM de três estados por fonema, com 16 gaussianas por estado sobre 36 características (MFCC de nove quadros, reduzidos por LDA). Não é uma rede neural.

## De onde vem

Treinado com três coleções do grupo FalaBrasil, da UFPA, publicadas com licença MIT em <https://huggingface.co/falabrasil>:

- LapsBM: 620 frases de 31 pessoas, mais três cópias de cada uma com ruído, velocidade, volume ou timbre alterados. As outras 4 pessoas só calibram a confiança.
- Constituição e Código de Defesa do Consumidor: 500 trechos, de uma pessoa cada.

O corpus CETUC serve **só para avaliar**. Nenhuma voz dele entrou no treino ou na calibração.

## Para repetir

A partir da pasta `vozcore`, com cada coleção em uma pasta por pessoa:

```sh
pip install numpy numba
for v in 1 2 3; do python treinamento/variar.py v$v lapsbm16k/*/*.wav --semente $v; done
python treinamento/variar.py outros constituicao/*.wav --semente 4 --sortear 300
python treinamento/variar.py outros consumidor/*.wav --semente 5 --sortear 200
for c in v1 v2 v3 outros; do motor/build/dados_treino $c.bin $c.txt $c/*/*.wav; done
motor/build/dados_treino l.bin l.txt lapsbm16k/*/*.wav
python treinamento/treinar_fonemas.py l.bin l.txt base.vzf --mais v1.bin v1.txt --com-teste --rotulos rotulos.jsonl
python treinamento/refinar_fonemas.py base.vzf modelos/pt-br.vzf l.bin l.txt v1.bin v1.txt v2.bin v2.txt v3.bin v3.txt outros.bin outros.txt --epocas 6 --com-teste
python validacao/fonemas.py motor/build/fonemas_wav modelos/pt-br.vzf rotulos.jsonl --calibrar
python validacao/palavras.py motor/build/palavras_wav modelos/pt-br.vzf rotulos.jsonl --calibrar
python validacao/isoladas.py motor/build/palavras_wav modelos/pt-br.vzf rotulos.jsonl --calibrar
```

Com `--com-teste`, as 8 pessoas do grupo de teste entram no treino. Por isso o resultado final precisa ser medido em outro corpus.
