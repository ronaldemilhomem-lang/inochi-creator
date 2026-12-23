# Conexão local

O VozCore entrega os resultados a outros programas do mesmo computador pelo Named Pipe `\\.\pipe\VozCore`. Ela começa desligada; a pessoa liga em **Integração OBS**.

- **Só leitura.** O VozCore nunca lê o que o outro programa escreve, então ninguém o comanda por aqui.
- **Só a mesma conta do Windows** se conecta. Acesso pela rede é negado, e o VozCore se recusa a abrir a conexão se outro programa já usa o nome.
- **Nunca atrasa a análise.** Cada programa tem uma fila de 64 mensagens; quem demora perde as mais antigas. Cabem 8 programas ao mesmo tempo.
- O som do microfone nunca passa por aqui.

## Formato

Um objeto JSON por linha, em UTF-8, terminada por `\n`. Um campo desligado pela pessoa **não aparece** na mensagem. Ignore tipos e campos que não conhece: eles podem crescer sem mudar o número do `formato`.

| `tipo` | Quando | Campos |
|---|---|---|
| `ola` | Ao conectar | `formato` (hoje 1), `programa` (versão do VozCore) |
| `voz` | A cada 30 ms | `quadro`, `falando`, `volume` (dBFS), `frequencia` (Hz, 0 sem tom), `entonacao` (`subindo`, `descendo`, `estavel` ou vazio), `fonema` (o som mais provável agora, ou vazio) |
| `fonema` | Quando um som é confirmado | `fonema`, `duracao` (ms), `confianca` (0 a 1) |
| `palavra` | Quando uma palavra cadastrada é ouvida | `palavra`, `duracao` (ms), `confianca` (0 a 1) |
| `vivo` | Depois de 1 s sem outra mensagem | nenhum |

```json
{"tipo":"ola","formato":1,"programa":"0.9.0"}
{"tipo":"voz","quadro":1532,"falando":true,"volume":-21.4,"frequencia":118.2,"entonacao":"descendo","fonema":"a"}
{"tipo":"palavra","palavra":"começar","duracao":540,"confianca":0.86}
```
