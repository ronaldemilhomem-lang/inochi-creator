# H06 — Assistente offline (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A H06 continua `pendente`** no plano
  (depende da H02, da H05, da P20 e do G0). Fecha a fase H em rascunho.
- Critério: fluxo guiado, relatório e cancelamento.

## Lacuna (`docs/h06/lacunas.json`)

A única operação em lote do editor (malha automática nas peças selecionadas) roda direto no laço
da interface: sem progresso, sem cancelar e sem relatório. Com muitas peças a janela congela, e se
uma falha não se sabe qual.

## O assistente (`tools/h06_assistente.py`)

Cinco etapas, nesta ordem:

1. **Conferir a estrutura** (H03): aplica sozinho só as correções de estrutura de confiança alta
   (H05). Se sobrar erro que precisa de escolha (ex.: uuid repetido), para aqui e diz o quê.
2. **Criar parâmetros** (H02): prévia a partir das camadas; a pessoa escolhe as linhas (padrão:
   todas as "criar"; camada pouco reconhecida nunca entra sozinha). Os novos ganham uuid inteiro
   livre (formato do Inochi2D) e a seção EXT da H01 passa a usar esse uuid.
3. **Procurar distorções** (H04).
4. **Corrigir** (H05): as de confiança alta entram; média e baixa só se a pessoa marcar, cada uma
   medida de novo antes de entrar.
5. **Relatório**: o que achou, o que mudou, o que ficou para a pessoa e o tempo de cada etapa, em
   texto simples e em JSON.

Garantias:
- **Uma ação só** no histórico: desfazer volta o modelo e a seção EXT como eram.
- **Cancelar** em qualquer ponto (20 pontos de checagem no exemplo, entre etapas e entre itens):
  conferido um por um, o modelo volta idêntico e o relatório diz onde parou e que nada mudou.
- **Falha** no meio (exceção) volta tudo do mesmo jeito, com a mensagem.
- **Offline**: os 20 módulos que o assistente carrega não importam rede no topo (conferido no
  código-fonte com `ast`; imports dentro de funções que não rodam aqui, como o download da Mesa na
  A06, ficam de fora); rodando o fluxo num Python novo, nenhum módulo de rede fica carregado; e o
  fluxo inteiro roda com a rede bloqueada (teste).
- Rodar de novo no resultado não cria nada (idempotente, herdado da H02).

## Relatório do exemplo

Modelo da Q01 com nomes de rosto e uma ligação órfã, escolhas padrão:

```
# Relatório do assistente

Pronto. Tudo o que mudou volta com um desfazer só.

## Conferir a estrutura (0.5 s)
- Achei 1 problema(s), 1 erro(s).
- Mudei: Apagar a ligação órfã de Teste_X

## Criar parâmetros (0.5 s)
- Mudei: criado o parâmetro 'Cabeça giro aceno'
- Mudei: criado o parâmetro 'Cabeça inclinação'
- Mudei: criado o parâmetro 'Corpo giro'
- Mudei: criado o parâmetro 'Olho dir abrir'
- Mudei: criado o parâmetro 'Olho sorriso'
- Mudei: criado o parâmetro 'Sobrancelha altura'
- Mudei: criado o parâmetro 'Sobrancelha forma'
- Mudei: criado o parâmetro 'Boca abrir'
- Mudei: criado o parâmetro 'Boca forma'
- Mudei: criado o parâmetro 'Respiração'
- Para você: camada 'Cabelo/olho esq' não foi reconhecida com segurança: confirme o papel dela
- Para você: camada 'Detalhes/007_islands' não foi reconhecida com segurança: confirme o papel dela
- Para você: revisar as chaves iniciais dos 10 parâmetro(s) novo(s): Cabeça giro aceno, Cabeça inclinação, Corpo giro, Olho dir abrir, Olho sorriso, Sobrancelha altura, Sobrancelha forma, Boca abrir, Boca forma, Respiração

## Procurar distorções (0.5 s)
- Achei 0 problema(s), 0 erro(s).

## Corrigir (0.5 s)

## Relatório (0.5 s)
- No fim: 0 erro(s), 0 aviso(s).
```

(tempos do relógio de teste, não medidos)

## Falta (para a etapa real)

- Janela no editor com as cinco etapas, barra de progresso e botão Cancelar; o trabalho numa
  thread, checando o cancelamento nos mesmos pontos.
- Etapas de malha (C) e física (F) no mesmo fluxo, quando saírem do rascunho.
- Gravar o relatório ao lado do projeto.

Testes: `tests/foundation/test_h06_assistente.py` (7). CI: passo "H06 (rascunho)" na fundação.
