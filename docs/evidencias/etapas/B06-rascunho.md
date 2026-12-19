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
