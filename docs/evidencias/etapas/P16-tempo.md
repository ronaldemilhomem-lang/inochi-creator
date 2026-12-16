# Etapa P16 — tempo das trilhas de boca (parte do Claude)

- Data: 16/12/2026.
- Branch: `claude/project-thread-477o7t`. A P16 é do Codex (PR #20, branch
  `codex/p16-sincronizacao-labial`). Esta parte não mexe nela: usa uma cópia só de leitura do
  piloto no commit `b9288f73973db02067b0969e982f37f2f026b591`.
- O Ruty pediu (16/12, 03:00) para o Claude pegar uma etapa que não dependesse dos testes dele.
  Aqui estão as partes que o PR #20 deixou em aberto e que não precisam de pessoa: o piloto no
  **Windows** e o **atraso** medido contra a fala.
- CI: run 49716230844, job `lipsync-p16` (ubuntu-24.04 e windows-2022). Dados em
  `dados/p16-tempo/`.
- **Estado da P16: continua pendente, com o Codex.** Faltam os votos dos três avaliadores com
  duas vozes reais (meta de 80%), que é a decisão da etapa.

## O que foi medido

O piloto do Codex só sabia onde a fala começa pelo nível de som (−40 dBFS). Aqui o
"verdadeiro" vem do próprio sintetizador. A `libespeak-ng`, chamada direto, avisa o instante de
cada fonema que gera (`espeakEVENT_PHONEME`). `tools/p16_tempo.py`:

1. Gera as 20 frases do piloto com as duas vozes dele (`pt-br+m3` e `pt-br+f3`) no eSpeak NG
   1.52.0, a mesma versão do piloto, e põe 150 ms de silêncio nas pontas, como ele.
2. Passa o áudio pelas duas trilhas do piloto, sem mudar nada: Rhubarb 1.14.0 fonético e
   energia/formantes.
3. Compara cada trilha com os fonemas:
   - **atraso**: o deslocamento (de −250 a +250 ms) que melhor alinha "boca aberta" da trilha
     com as vogais. Positivo quer dizer que a boca vem depois do som;
   - **fechamentos bilabiais**: em cada p, b e m, se a trilha fecha a boca (A ou X);
   - **pausas**: em cada pausa de 100 ms ou mais no meio da frase, se a trilha volta ao repouso;
   - **primeira abertura** e **último fechamento** contra o início da primeira vogal e o fim da
     fala.
4. Testa uma **correção manual** de fronteira. Move a trilha do Rhubarb 30 ms (o adiantamento
   mediano que ele tem), como a pessoa faria no JSON, e passa a trilha pela validação do piloto.

A trilha é amostrada a cada 10 ms (o passo do piloto). O "fechado" de p e b é o silêncio da
oclusão antes do estouro, e não o instante do evento. O eSpeak marca p e b na soltura: a
conferência mostrou de 30 a 60 ms mudos antes do evento. Num b sonoro, sem silêncio medível, a
oclusão vale 50 ms.

## Resultados (40 clipes; Linux e Windows deram os mesmos números, ±1 clipe no Rhubarb)

| Medida | Energia e formantes | Rhubarb fonético | Rhubarb + 30 ms (corrigido à mão) |
|---|---:|---:|---:|
| Atraso mediano | **0 ms** | **−30 a −35 ms** (adiantado) | 0 a −10 ms |
| Atraso p05 / p95 | −20 / +10 ms | −140 / +50 ms | −110 / +50 ms |
| Correlação com a fala (mediana) | 0,56 | 0,36 | 0,37 |
| Bilabiais fechadas | 49/84 (58%) | 38–39/84 (46%) | igual |
| — p | 32/32 | 13–14/32 | |
| — b | 11/18 | 7/18 | |
| — m | **6/34** | 18/34 | |
| Pausas internas detectadas | 10/10 | **3/10** | 3/10 |
| Primeira abertura p50 | −10 ms | +20 ms | +50 ms |
| Último fechamento p50 | +13 ms | +31 ms | +61 ms |
| Processamento p50 (Linux / Windows) | 23 / 29 ms | 633 / 687 ms | — |

- **Atraso:** as duas trilhas ficam dentro de um quadro (meta provisória de ±45 ms na mediana).
  Energia/formantes acompanha a fala no tempo certo. O Rhubarb abre a boca uns 30 ms antes, que
  é o que ele faz de propósito para a animação parecer natural, e espalha mais (p95 de 140 ms).
- **Fechamentos bilabiais: nenhuma das duas passa** (meta provisória: 80%).
  - Energia/formantes fecha em todo p porque o p é silêncio, mas quase nunca em m (6/34): o m
    tem som e ele não tem forma de boca fechada (A).
  - O Rhubarb tem a forma A, mas no modo fonético, com voz em português, perde mais da metade
    dos p.
  - Em "Mamãe me mandou meia maçã.", as duas trilhas fecham a boca em só 1 dos 6 m. É o erro
    mais visível em PT-BR.
- **Pausas:** o Rhubarb junta as palavras e só volta ao repouso em 3 de 10 pausas.
- **Correção manual:** mover a trilha 30 ms zera o atraso mediano e ela continua válida no
  piloto (`make_track`). Não melhora o resto (correlação e bilabiais): fronteira se corrige à
  mão, mas forma errada não.
- **Windows:** os 5 testes do piloto passam, as duas trilhas rodam, e os números batem com o
  Linux. O Rhubarb no Windows custa uns 690 ms por frase de 2 s, fora do tempo real para uma
  live, mas serve para trilha pré-gravada.

## Achados

1. **O m fica com a boca aberta no método de energia/formantes.** Ele não tem a forma A. Para
   PT-BR ("mamãe", "mãe", "meu"), a integração (G06) precisa de uma forma fechada para nasais
   bilabiais, ou de uma combinação: energia para o tempo, mais um detector de m.
2. **O Rhubarb fonético perde p, b e pausas em PT-BR** (46% das bilabiais, 3/10 pausas). O
   modelo dele é de inglês; o modo fonético não basta.
3. **O Rhubarb é adiantado de propósito** (~30 ms). Quem juntar trilhas dos dois métodos tem de
   compensar isso.
4. **O eSpeak NG 1.52 marca a tônica no nome do fonema** (`'i`, `,aI`) e o 1.51 do Ubuntu não.
   Ferramentas que leem fonemas do eSpeak têm de tirar a marca.
5. **Uma vez o Rhubarb no Windows devolveu JSON inválido** (run 49715709913, clipe f3-06:
   `Expecting ',' delimiter`). Na rodada seguinte, o mesmo áudio deu JSON válido. A ferramenta
   agora guarda a saída crua e tenta de novo. O piloto do Codex derruba o clipe nesse caso. Na
   integração, a saída do Rhubarb tem de ser validada.
6. O Rhubarb não dá exatamente a mesma trilha a cada chamada no mesmo áudio (±1–3 bilabiais
   entre chamadas e máquinas).

## Limites

- O "verdadeiro" é o tempo do sintetizador, não de uma boca filmada. A medição isola o
  algoritmo, sem ruído de anotação. O atraso contra articulação real e a meta de 80% continuam
  com o protocolo do Codex (gravação de duas pessoas e três avaliadores).
- **Relógio de áudio** (a boca seguindo a posição do áudio tocado, sem escorregar) não foi
  medido. O CI não tem placa de som e o editor ainda não toca áudio. Fica para a G06, junto com a
  primeira reprodução de áudio do editor.

## Como rodar

```sh
python tools/p16_tempo.py --piloto <checkout do piloto em b9288f73> --rhubarb <rhubarb[.exe]> \
    [--espeak-lib <libespeak-ng>] [--espeak-data <pasta que contém espeak-ng-data>] \
    --work <pasta> --output p16-tempo.json
python -m unittest discover -s tests/foundation -p test_p16_tempo.py
```

No CI, o Rhubarb (zip oficial) e o eSpeak NG (msi oficial no Windows; `espeakng-loader` 0.2.4
no Linux, ambos com o 1.52.0) são conferidos por SHA-256 ou versão fixada. São só ferramentas de
teste e não entram no produto.
