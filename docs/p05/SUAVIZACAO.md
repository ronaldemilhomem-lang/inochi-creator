# P05/R06 — propostas reais, prévia e cancelamento

Branch isolada `codex/p05-suavizacao`, base
`7bb81665226e312ed42b9f6d347119550d45af7a` (PR #11). Verifica a suavização
existente e o estado do SDK, sem implementar UI ou reparo automático. Preserva
a suíte anterior e as mesmas bibliotecas/revisões; nenhum pacote foi acrescentado.

## Fontes e licença

Reusa `driver.cpp` sem alteração: libigl/Eigen de `candidatos.json`, SDK/patches
de `BASE.lock`. Binário C++ e fontes precisam coincidir por hash com a campanha
do núcleo. A campanha visual deve estar aprovada com os mesmos helpers comuns.
Helpers D foram extraídos para `visual_common.d`; compilação, modelos e preparação
Mesa são compartilhados pelos pilotos, sem outro binding ou motor.

**Design e rigging: seagetch.** Aka/Midori de
[Inochi2D/example-models](https://github.com/Inochi2D/example-models/tree/cd95dd00ddff63b1f7d2b84a19914c3c70d05945),
commit `cd95dd00ddff63b1f7d2b84a19914c3c70d05945`,
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/).
Capturas adaptadas: Parts isoladas, pesos/poses controlados, material neutro e
recorte. Não reproduzem o rig do artista. Código próprio: BSD-2-Clause, com
avisos preservados. Mesa Windows usa os mesmos arquivo/hash da A06/P05, só em teste.

## Propostas e critérios

Quatro Parts reais, cinco variantes nativas, poses locais a 50%/100%: 40 saídas
do C++. Suavização anterior: oito iterações Jacobi, peso 0,5 e handles fixos.
Nas duas saídas com inversão, avaliar também 1/8, 1/4 e 1/2 da proposta; são
**46 propostas**. Não alterar algoritmo ou critérios para forçar aceite.

O `proposal_check` existente exige âncoras preservadas em 1e-9, deslocamento
máximo de 0,5 unidade normalizada, redução estrita de faces ruins e nenhuma piora
em inversões, colapsos ou alongamento máximo. Medem-se áreas e deslocamento
antes/depois, também nas coordenadas realmente avaliadas pelo SDK.

M13 da A06 entre pose original e prévia: ≥99% dos pixels dentro de 4/255 por
canal, SSIM médio em blocos 8×8 ≥0,98 e imagem não vazia. É orçamento conservador
de mudança, sem ground truth de qualidade artística. O aceite exige geometria
C++, geometria SDK e orçamento visual; não autoriza aplicação automática.

Controles separados, nunca contados como reparos do solver:

- `SC-positive`: refletir o vértice livre de menor deslocamento da VR01 através
  de uma aresta e propor a malha original conhecida. O defeito é introduzido pelo
  teste e prova que o verificador pode aceitar um reparo pequeno.
- `SC-no-change`, `SC-anchor`, `SC-budget`: recusar falta de melhora, movimento
  de âncora e deslocamento excessivo.
- `SC-interrupt`: exceção específica após a prévia; o guard de saída precisa
  restaurar o estado original. Persistência da prévia fica não exercitada nesse caso.

## Transação no SDK

Cada caso cria cópia da Part com UUID/malha/UVs/índices/origem/texturas reais.
C++ já aplicou alpha; o binding recebe pose pronta e parâmetro 1, sem mistura dupla.
No mesmo Puppet/contexto:

1. Capturar pose anterior e referência independente.
2. Atualizar binding; capturar prévia e referência.
3. Salvar/recarregar INP da prévia e conferir estado, texturas e imagem, exceto
   no controle interrompido.
4. Cancelar por `scope(exit)`, restaurando offsets/parâmetro.
5. Exigir estado serializado e pixels idênticos aos anteriores, inclusive após
   salvar/recarregar a pose restaurada.

Todas as prévias são canceladas, inclusive o controle positivo. O modelo do
artista mantém o hash; não há comando de aplicação automática ou mudança no editor.

O SDK `fmt/package.d` escreve `p.meta.version_ = IN_VERSION` ao salvar. O wrapper
preserva/restaura esse metadado do objeto de origem, inclusive por exceção. A cópia
INP recebe a versão do SDK; ambas são registradas. Não se ocultam diferenças ou
comparam apenas pixels para alegar restauração completa. O SDK não foi alterado.

## Reprodução e limites

```sh
python tools/p05_smoothing.py check
python -m unittest discover -s tests/p05 -v
python tools/p05_deformations.py run --prepare-deps --repeat 7
python tools/p05_visual.py run --prepare-deps
python tools/p05_smoothing.py run
```

Windows: carregar `windows_environment.ps1`, usar `--mesa` nas duas campanhas
visuais. A segunda reusa o arquivo Mesa anterior, conferido novamente por hash.
Linux usa EGL/Mesa existente. Pasta nova obrigatória; sem rede implícita para
modelos ausentes sem `--prepare-deps`. SDK vem da campanha do núcleo. Parâmetros
`--core-report`, `--native-host`, `--visual-report`, `--visual-work` permitem reuso
conferido, sem substituir o experimento por respostas esperadas.

JSON `P05_SMOOTHING_V1` / `P05_SMOOTHING_RESULT_V1`: 4 MiB, até 100 casos/modelo,
1024 vértices/4096 faces por Part, números finitos até 1e6, UUID uint32 não nulo,
IDs ASCII limitados sem caminhos e interrupção bool. Modelo é fixture confiável
conferida pelo Python; não é importador seguro para projetos arbitrários. Dez
entradas inválidas precisam sair com 2, diagnóstico até 512 caracteres e nenhuma
saída. Timeout: build 900 s, C++ 30 s, controles 20 s, render/modelo 600 s; encerra
filho e deixa campanha incompleta. Sem retry ou aprovação ao cancelar.

Relatório guarda métricas, decisões/razões, estado restaurado, versões, fontes/
hashes e modelos antes/depois. `host.json` contém coordenadas SDK brutas. PNGs
mostram antes/prévia/rollback; prancha usa essas três colunas, sem reamostragem,
com linhas identificadas no JSON. Evidências públicas usam dados numéricos,
capturas licenciadas, hashes e resumos revisados, sem logs integrais ou ZIPs.

P05 permanece em andamento. R06 completo inclui UI futura D03/H05; R08 ainda
exige continuidade de poses/restrições e decisão final. P06 não é liberada aqui.
Sem validação de rig original, FK/IK, Session, GPU física, instalador ou Windows limpo.
