# P05 — comparação visual em Parts texturizadas reais

Experimento isolado; P05 continua em andamento e nenhuma dependência de produção
é selecionada. Não altera editor, SDK ou host C++ existente. Usa o núcleo D para
renderizar e serializar, reaproveitando o binário C++ conferido da campanha P05.

## Origem e licença

Aka e Midori: `Inochi2D/example-models`, commit
`cd95dd00ddff63b1f7d2b84a19914c3c70d05945`, **CC-BY-4.0**;
**design e rigging: seagetch**. Fonte:
<https://github.com/Inochi2D/example-models/tree/cd95dd00ddff63b1f7d2b84a19914c3c70d05945>.
Licença: <https://creativecommons.org/licenses/by/4.0/>. Cada INX é conferido pelo
tamanho/SHA-256 de `BASE.lock` antes e depois e usado somente para leitura.
Capturas são adaptações de teste: partes isoladas, poses/pesos artificiais,
material neutro e recorte pelo viewport; não reproduzem o rig completo do artista.
Esta atribuição acompanha as capturas no artefato. Código novo: BSD-2-Clause,
mantendo os avisos das fontes reaproveitadas.

Revisões de libigl/Eigen e suas licenças permanecem em `candidatos.json`. O SDK
continua no commit/patches de `BASE.lock`; as dez dependências são conferidas por
`pinned_deps.checkout_matches`. Não acrescenta pacote D, npm, engine ou binding.
Linux reaproveita `tests/unidade/source/contexto_gl.d` (EGL); Windows adapta a
janela oculta WGL de `tools/hardware_profile.py` e usa o binding OpenGL original.
No CI Windows, reaproveita o Mesa 26.3.1 de `a06_open_models.py`, mesmo URL/SHA-256;
DLLs ficam só ao lado do host de teste. EGL/Mesa do Linux vêm do sistema, e a
versão observada fica no relatório. Isso não aprova distribuição no instalador.

O contexto é único e pertence ao processo de teste até sua saída, como no helper
EGL existente. A DLL OpenGL permanece carregada durante os finalizadores GC do
SDK (`Texture`/`Shader` ainda chamam GL nessa fase). O sistema libera contexto,
janela e DLL ao encerrar o processo; não há criação por frame ou adoção desse
gerenciamento no aplicativo. Descarregar a DLL antes dos finalizadores é inválido.

## Método e critérios

`tests/p05/visual_cases.json` fixa quatro Parts pelos UUIDs, duas de cada modelo,
com 19–84 vértices e 22–142 triângulos. Nenhuma é mascarada. Malha, UVs, textura e
origem são reais; hierarquia, parâmetros do artista e física não são executados.
Cada Part é anexada a um Puppet de teste neutro.

1. Centralizar coordenadas e normalizar o maior lado para oito unidades, de forma
   reversível. Selecionar cinco handles pontuais por distância máxima. São dados
   do laboratório, sem inferir ossos ou pesos do artista.
2. Aplicar identidade, mesma transformação afim em todos os handles e movimentos
   locais distintos a 50%/100%. Manter cinco variantes nativas: manual, IDW4,
   harmonic, IDW4 por componente e harmonic reduzido para quatro. Pesos manuais
   usam cinco influências por distância, com âncoras exatas.
3. Conferir pesos, fronteira/resíduo harmônico, políticas e LBS pelas referências
   escalares existentes. Conservar dados brutos; pesos harmônicos materialmente
   negativos são achado e não recebem captura/aprovação. Caso não renderizado
   fica explícito e não conta como sucesso.
4. Renderizar três caminhos pelo **mesmo SDK/contexto**, a 256×256 RGBA e tempo
   fixo: malha com coordenadas de referência; malha original com binding nativo
   de deformação; INP serializado em memória/recarregado com o mesmo parâmetro.
   A mistura de 50% é aplicada uma única vez pelo SDK.
5. Exigir M13 da A06 (`compare_rgba`): ao menos 99% dos pixels com diferença de
   até 4/255 por canal, SSIM médio em blocos 8×8 ≥0,98 e imagem não vazia. É a
   aproximação SSIM já documentada. Exigir erro ≤2e-5 unidade normalizada,
   UUID/malha/UVs/índices/origem iguais, estado normalizado do INP igual e pixels
   das texturas preservados.
6. Medir separadamente diferenças frente aos pesos manuais e frente à política
   bruta. `visual_difference_only.*.aprovado` significa apenas estar no limiar M13;
   não seleciona pesos nem bloqueia comparação correta de políticas diferentes.
   Inversões/colapsos e limite de quatro influências continuam como achados,
   mesmo com render fiel.

São até 80 combinações e 160 comparações de fidelidade por sistema. Oito controles
reais do protocolo e quatro alterações de pixels por Part precisam ser detectados:
vazio, deslocamento de 32 pixels, troca vermelho/azul, remoção do alfa. Captura
vazia nunca passa nem comparada consigo mesma.

`comparison-sheet.png` contém pixels reais, sem reamostragem. Linhas: VR01–VR04.
Colunas: identidade/manual, local/manual, local/harmonic, local/harmonic reduzido
para quatro. Dados indisponíveis ficam transparentes; consultar o JSON.

## Reprodução e limites

```sh
python tools/p05_visual.py check
python -m unittest discover -s tests/p05 -v
python tools/p05_deformations.py run --prepare-deps --repeat 7
python tools/p05_visual.py run --prepare-deps
```

Windows CI: `--mesa`, após `windows_environment.ps1`. Linux: `libegl1`, `libgl1`,
`libgl1-mesa-dri`. Modelos presentes são conferidos sem download; faltas só baixam
com `--prepare-deps`. `--core-report`/`--native-host` permitem reusar a campanha,
exigindo hashes de binário/fontes iguais. Toda execução exige pasta nova.

Host D: JSON `P05_VISUAL_V1` / `P05_VISUAL_RESULT_V1`, até 4 MiB, 100 casos/modelo,
1024 vértices/Part, 4096 faces, números finitos até 1e6, identificadores ASCII
limitados sem caminhos, alpha 0..1, UUID inteiro uint32 não nulo. Mensagens
inválidas saem com 2 e diagnóstico até 512 caracteres, sem criar saída. Modelo
é fixture confiável conferida pelo Python; host não é leitor seguro para projetos
arbitrários. Timeout: compilação 900 s, LBS 30 s, controles 20 s, render/modelo
600 s. Timeout encerra filho e deixa campanha incompleta; cancelamento não aprova
etapa; sem retry automático. Logs ficam na pasta de trabalho; relatório público
guarda códigos, durações e hashes desses logs.

Não testa runtime Rigby/OpenBone, rig original, FK/IK, Session, GPU física, UI,
instalação ou Windows limpo. Fidelidade usa o mesmo driver, sem exigir bytes
iguais entre GPUs/sistemas. Gera executável de teste; não produz executável ou
instalador do InochiVTuber. P06 ainda depende da conclusão integral da P05 e da
decisão documentada.
