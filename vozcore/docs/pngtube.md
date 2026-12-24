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
| Fonemas | `vz_quadro.fonema` e `vz_fonema` | `som`, `rejeitado` |
| Palavras e frases | `vz_palavra` | `palavra` |
| Confiança | `vz_fonema.confianca` e `vz_palavra.confianca` | `confianca` |

**Limites do motor que valem aqui:**

- O som de cada quadro chega com 160 ms de atraso e sem confiança. A confiança só vem quando o fonema termina.
- Uma frase é cadastrada no Vocabulário como uma palavra. O motor a procura como uma sequência única de sons, sem pausa no meio.
- O reconhecimento em fala contínua acha cerca de 2 em cada 10 palavras de quem não treinou o programa ([relatório](relatorio.md)).

## Etapas

| Etapa | Estado |
|---|---|
| 1. Infraestrutura e eventos | Implementada |
| 2 a 20 | A fazer |

### Etapa 1: infraestrutura

- `pngtube/`: módulo em C++20, com ABI C própria e testes.
- `interface/VozCore.PngTube/`: ponte em C#.
- Os testes passam sons gerados por fórmula pelo motor e pelo módulo de verdade, e conferem que nada se perde, que todos os 35 sons atravessam sem mudar e que desligar no meio de uma leitura não derruba a análise.
- No Windows, a compilação automática analisa uma frase real do corpus LapsBM com a expansão ligada, compara a contagem de quadros e palavras dos dois lados, e repete com os arquivos da expansão apagados.
