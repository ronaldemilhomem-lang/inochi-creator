# Modelo fonético pt-br.vzf

HMM de três estados por fonema, com 16 gaussianas por estado sobre 36 características (MFCC de nove quadros, reduzidos por LDA). Não é uma rede neural.

Treinado com 460 frases de 23 pessoas do corpus LapsBM, do grupo FalaBrasil da UFPA, publicado com licença MIT em <https://huggingface.co/datasets/falabrasil/lapsbm>. As outras 12 pessoas ficaram fora do treino: 4 para calibrar a confiança e 8 para o teste.

Para repetir, a partir da pasta `vozcore`:

```sh
pip install numpy numba
motor/build/dados_treino dados.bin dados.txt lapsbm16k/*/*.wav
python treinamento/treinar_fonemas.py dados.bin dados.txt modelos/pt-br.vzf --rotulos rotulos.jsonl
python validacao/fonemas.py motor/build/fonemas_wav modelos/pt-br.vzf rotulos.jsonl --calibrar
python validacao/palavras.py motor/build/palavras_wav modelos/pt-br.vzf rotulos.jsonl --calibrar
python validacao/isoladas.py motor/build/palavras_wav modelos/pt-br.vzf rotulos.jsonl --calibrar
```

Sem `--calibrar`, os mesmos programas medem o resultado nas pessoas do teste.
