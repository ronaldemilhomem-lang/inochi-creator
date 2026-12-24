# VozCore PNGTube

Expansão opcional do VozCore: um personagem feito de imagens PNG, que se mexe com a voz. Começa desligada. Liga em **Configurações, Expansão, PNGTube**.

## Desenho

```
microfone → motor vocal (C++) → SessaoDeVoz → Distribuidor ─┬→ conexão local e OBS
                                                            └→ ModuloVisual (C#) → fila → módulo visual (C++)
```

- **Uma captura só.** O módulo recebe a mesma leitura que já vai para o OBS. Ele não se liga ao motor e não usa nenhuma função de áudio.
- **Sem espera.** `vp_publicar` copia os eventos para uma fila sem travas e volta. Outra thread os usa no ritmo do desenho. Se a fila de 1024 eventos enche, a perda é contada.
- **Separado de verdade.** Desligado, nem a biblioteca C# nem a DLL são carregadas. O VozCore abre sem esses arquivos. Um erro na expansão desliga só a expansão.
- **Microfone parado.** Depois de 500 ms sem quadros o módulo considera a voz encerrada, para a boca não ficar aberta.

## Eventos do motor

| Evento | De onde vem no motor | Campo em `vp_evento` |
|---|---|---|
| Volume | `vz_quadro.rms_dbfs` | `volume_dbfs` |
| Atividade vocal | `vz_quadro.voz` | `voz` |
| Silêncio | `vz_quadro.em_pausa` | `silencio` |
| Frequência vocal | `vz_quadro.f0_hz` | `frequencia_hz` |
| Entonação | `vz_quadro.entonacao` e `inclinacao_st_s` | `entonacao`, `inclinacao_st_s` |
| Fonemas | `vz_quadro.palpite` e `vz_fonema` | `som`, `rejeitado` |
| Palavras e frases | `vz_palavra` | `palavra` |
| Confiança | `vz_quadro.confianca_do_palpite`, `vz_fonema.confianca` e `vz_palavra.confianca` | `confianca` |

**Limites do motor que valem aqui:**

- O fonema definitivo chega com 160 ms de atraso, e a confiança dele só vem quando ele termina. Para a boca, o motor também dá um palpite com 70 ms de atraso (etapa 5).
- Uma frase é cadastrada no Vocabulário como uma palavra. O motor a procura como uma sequência única de sons, sem pausa no meio.
- O reconhecimento em fala contínua acha cerca de 2 em cada 10 palavras de quem não treinou o programa ([relatório](relatorio.md)).

## Etapas

| Etapa | Estado |
|---|---|
| 1. Infraestrutura e eventos | Implementada |
| 2. Importar e gerenciar PNG | Motor e formato prontos; a tela vem na etapa 8 |
| 3. Animação por imagens completas | Motor pronto |
| 4. Motor gráfico | Pronto; falta medir em uma placa integrada de verdade |
| 5. Sincronização labial | Pronta e medida com vozes reais |
| 6. Expressões por palavras | Motor pronto |
| 7. Camadas | Motor pronto |
| 8 a 20 | A fazer |

### Etapa 1: infraestrutura

- `pngtube/`: módulo em C++20, com ABI C própria e testes.
- `interface/VozCore.PngTube/`: ponte em C#.
- Os testes passam sons gerados por fórmula pelo motor e pelo módulo de verdade, e conferem que nada se perde, que todos os 35 sons atravessam sem mudar e que desligar no meio de uma leitura não derruba a análise.
- No Windows, a compilação automática analisa uma frase real do corpus LapsBM com a expansão ligada, compara a contagem de quadros e palavras dos dois lados, e repete com os arquivos da expansão apagados.

### Etapa 2: o personagem no disco

```
personagens/<id>/personagem.json            o projeto, com o número do formato
personagens/<id>/personagem.json.anterior   a versão do salvamento de antes
personagens/<id>/imagens/<sha256>.png       cada imagem uma vez só
```

- **Limites:** 8192 pontos por lado, 40 milhões de pontos e 64 MB por imagem; 1.000 imagens por personagem. O PNG é conferido por inteiro (assinatura, soma de cada bloco e fim) antes de ser aberto.
- **Trocar uma imagem** muda só o arquivo; posição, escala, animações e comandos continuam.
- **Arquivo estragado:** o programa usa o salvamento anterior. Ligações quebradas e valores absurdos são corrigidos ao abrir.
- **Levar para outro computador:** um arquivo `.vozpng`, que é um ZIP com o projeto e as imagens. Ao trazer, os nomes são conferidos, cada imagem precisa bater com o próprio resumo e nada do arquivo escolhe onde gravar.

### Etapa 4: o desenho

- **Placa de vídeo:** Direct3D 11 e Direct2D, na placa que gasta menos. Cada imagem vai para a placa uma vez; a cópia da memória é solta.
- **Processador:** o mesmo desenho, com instruções SSE2. Entra quando não há placa ou depois de três falhas seguidas dela.
- **Sem trabalho à toa:** se nada mudou, ou se ninguém está vendo, o quadro não é desenhado.
- **Conferido:** cinco cenas em três tamanhos, desenhadas dos dois jeitos no Windows. A maior diferença em um ponto foi 3 de 255. O Direct3D usado nesses testes é o que o Windows imita, porque as máquinas do GitHub não têm placa.

### Etapa 5: a boca

O motor já calculava, a cada 10 ms, a chance de cada som. A função nova só lê essa conta mais cedo: 70 ms depois do som, em vez de 170. O reconhecimento não mudou, e os testes dele são os mesmos.

| Situação (CETUC, pessoas que o motor nunca ouviu) | Forma certa | p, b e m com os lábios fechados | Trocas por segundo |
|---|---|---|---|
| Voz normal, 213 frases, 849 s | 66,9% | 76,3% | 12,9 |
| Lenta (0,7 vez) | 61,3% | 69,8% | 10,8 |
| Rápida (1,4 vez) | 64,0% | 63,6% | 14,8 |
| Suave (20 dB a menos) | 64,6% | 73,5% | 13,2 |
| Intensa (15 dB a mais, com estouro) | 64,5% | 66,7% | 12,7 |
| Com ruído | 61,2% | 71,7% | 13,1 |

- Atraso da boca em relação à voz: **70 ms** no motor e no módulo. Somam-se a captura, cerca de 10 ms, e até um quadro do desenho.
- Esperar 100 ms a mais só melhoraria a forma certa de 70,6% para 72,7%, antes da estabilização. Por isso o palpite.
- A velocidade, o volume e o ruído foram mudados por programa nas mesmas gravações; não são pessoas falando assim. As linhas lenta, suave, intensa e com ruído são de antes do último ajuste dos lábios, e usam metade das frases.
- A referência é o alinhamento automático da frase com o áudio, que nenhum foneticista conferiu.
- **Em dúvida**, a boca mostra a forma comum em vez de chutar. **Sem os sons**, ela segue o volume, que fecha nas quedas entre as sílabas.
- Repetir: `VozCore.ProvaDaBoca` e `validacao/boca.py`.
