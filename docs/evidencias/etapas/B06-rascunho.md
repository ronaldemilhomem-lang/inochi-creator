# B06 — salvar e recuperar (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A B06 continua `pendente`** no plano
  (depende da B05 e da P20). Rascunho: o levantamento, antes do código.
- Critério: escrita atômica, snapshots, recuperação depois de o editor fechar sozinho. C09 propõe
  o formato `.ivtproj` (ZIP versionado) para depois.

## O que já existe

Salvar grava num `.swp` e renomeia; autossalvamento por tempo com limite de cópias; um arquivo de
trava avisa, ao abrir, que há autossalvamento mais novo; falha ao salvar não troca o caminho do
projeto.

## Lacunas (`docs/b06/lacunas.json`, presas ao código pelo `tools/b05_desfazer.py` no CI)

| Lacuna | Prioridade |
|---|---|
| Renomeia sem `fsync`: numa queda de energia o arquivo pode ficar vazio com o nome certo | alta |
| O arquivo novo substitui o antigo sem ser relido | alta |
| `.swp` com nome fixo fica para trás quando a gravação falha | média |
| O autossalvamento apaga a cópia mais antiga **antes** de gravar a nova | média |
| A trava é criada mesmo quando o autossalvamento falhou | média |
| Salvar congela a interface em modelo grande | média |
| O autossalvamento diz "projeto salvo" com o caminho do projeto principal | baixa |

## Proposta (depois da P20)

1. `ivtSalvarAtomico`: temporário com nome único na mesma pasta, `fsync`, reler e carregar o
   modelo, guardar o anterior como `.bak`, renomear com `MOVEFILE_WRITE_THROUGH` (Windows) ou
   `fsync` da pasta (Linux); no erro, apagar o temporário e não tocar no original.
2. Autossalvamento: grava, confere, e só então apaga a cópia mais antiga e cria a trava.
3. Teste de verdade na automação: matar o processo em pontos fixos da gravação (antes do rename,
   depois do rename, durante o autossalvamento) e conferir que o original abre e que a
   recuperação oferece a cópia certa. Disco cheio simulado com uma pasta de cota pequena (Q06/Q10).

## Aplicada no editor (22/12/2026)

Junta o que o PR 33 já tinha corrigido (cópias por projeto, cópia antiga só sai depois da nova,
aviso só com cópia feita, `.swp` apagado na falha) com o que faltava. Vale sobre a proposta acima.

- Antes de trocar o arquivo, o editor confere a estrutura do modelo (`io/modeldata.d`), manda gravar
  no disco e relê o temporário. Se algo não bate, o projeto antigo fica como estava.
- A versão anterior do projeto fica ao lado, como `<projeto>.inx.bak`. Para usá-la, basta renomear.
  Cópias automáticas e exportações não criam `.bak`. Sem espaço ou permissão para o `.bak`, o projeto
  é salvo mesmo assim.
- A cópia automática tem mensagem própria, e um erro dela não abre janela.
- O nome do temporário continua fixo, para que o salvar seguinte reaproveite um que sobrou de queda.
- **Falta** a lacuna `congela`: salvar ainda para a janela. No container, com o editor desenhando por
  software e outro teste rodando junto, montar a Aka levou 2,7 s e escrever o arquivo, 0,02 s. O que
  demora é montar o modelo na memória, então gravar em segundo plano pede uma cópia do modelo.
- O formato `.ivtproj` não entrou.

### Conferido no container (Linux)

- `run_save_tests.py`: `.bak` com a versão anterior, falha do `.bak`, modelo incompleto e cópia automática.
- `q10_recuperacao.py matar`: editor morto em 10 pontos da gravação da Aka; o projeto ficou inteiro
  (o antigo ou o novo) em todos.
- `q10_recuperacao.py copias`, com Aka e Midori: aprovado.

Não testado: queda de energia de verdade. No Windows, depende do CI.
