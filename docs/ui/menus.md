# Menus e atalhos do InochiVTuber (B02)

Gerado de `docs/ui/menus.json` por `tools/b02_menus.py gerar`; não edite à mão.
Origem: **editor** = item que está no menu do editor; **etapa** = item que ainda não aparece, entregue
pela etapa indicada.

## Arquivo

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Novo | Ctrl+N | sempre | Pergunta se salva o projeto atual e abre um projeto vazio. | editor: New |
| Abrir... | Ctrl+O | sempre | Abre um projeto .inx. | editor: Open |
| Recentes | — | há projeto recente | Submenu com os últimos projetos abertos. | editor: Recent |
| Recuperar autossalvamento | — | há autossalvamento | Submenu com as cópias automáticas do projeto (ligado à B06). | editor: Autosaves |
| Salvar | Ctrl+S | projeto aberto | Salva o projeto; sem caminho, age como Salvar como. | editor: Save |
| Salvar como... | Ctrl+Shift+S | projeto aberto | Salva o projeto num novo arquivo. | editor: Save As... |
| Importar > PSD (Photoshop)... | — | sempre | Cria um projeto a partir das camadas de um PSD (leitor com o patch da P17). | editor: Photoshop Document |
| Importar > KRA (Krita)... | — | sempre | Cria um projeto a partir das camadas de um arquivo do Krita. | editor: Krita Document |
| Importar > Modelo Inochi2D (.inp)... | — | sempre | Abre um modelo pronto, com edição limitada. | editor: Inochi2D Puppet |
| Importar > Pasta de imagens... | — | sempre | Cria um projeto com as imagens PNG, TGA e JPEG de uma pasta. | editor: Image Folder |
| Mesclar > PSD... | — | projeto aberto | Acrescenta camadas de um PSD ao projeto aberto. | editor: Photoshop Document |
| Mesclar > KRA... | — | projeto aberto | Acrescenta camadas de um arquivo do Krita. | editor: Krita Document |
| Mesclar > Imagens... | — | projeto aberto | Acrescenta arquivos de imagem como novas partes. | editor: Image Files |
| Fechar projeto | Ctrl+W | projeto aberto | Pergunta se salva e fecha o projeto. | editor: Close Project |
| Configurações... | Ctrl+, | sempre | Abre as configurações (vem de Editar no editor original). | editor: Settings |
| Abrir pasta de configuração | — | sempre | Abre a pasta de configuração no gerenciador de arquivos. | editor: Open Configuration Folder |
| Sair | Alt+F4 | sempre | Pergunta se salva e fecha o programa. | editor: Quit |

## Editar

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Desfazer | Ctrl+Z | há ação para desfazer | Desfaz a última ação (B05). | editor: Undo |
| Refazer | Ctrl+Shift+Z | há ação para refazer | Refaz a ação desfeita; Ctrl+Y também (B05). | editor: Redo |
| Recortar | Ctrl+X | nó selecionado | Copia o nó selecionado para a área de transferência e o remove. | editor: Cut |
| Copiar | Ctrl+C | nó selecionado | Copia o nó selecionado. | editor: Copy |
| Colar | Ctrl+V | área de transferência com nó | Cola o nó copiado no pai selecionado. | editor: Paste |
| Duplicar | Ctrl+D | nó selecionado | Duplica o nó selecionado. | editor: Duplicate |
| Excluir | Delete | nó selecionado, fora da linha do tempo | Remove o nó selecionado. | editor: Delete |
| Selecionar tudo | Ctrl+A | projeto aberto | Seleciona todos os nós. | editor: Select All |
| Limpar seleção | Escape | há seleção | Tira a seleção. | editor: Clear Selection |

## Ver

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Área de trabalho > Modelagem | Ctrl+1 | fora da edição de malha | Troca para o espaço de trabalho Modelagem (B04). | editor: Modeling |
| Área de trabalho > Rig | Ctrl+2 | fora da edição de malha | Troca para o espaço Rig (B04). | editor: Rigging |
| Área de trabalho > Animação | Ctrl+3 | fora da edição de malha | Troca para o espaço Animação (B04). | editor: Animation |
| Área de trabalho > Ao vivo | Ctrl+4 | fora da edição de malha | Troca para o espaço Ao vivo (B04). | editor: Live |
| Painéis | — | sempre | Submenu que liga e desliga cada painel (lista gerada dos painéis registrados). | editor: Panels |
| Restaurar layout | — | sempre | Volta os painéis ao layout padrão do espaço atual (B03). | editor: Reset Layout |
| Enquadrar modelo | F | fora da edição de malha | Centraliza e ajusta o zoom no modelo. | editor: Frame Model |
| Salvar captura de tela... | — | sempre | Salva a imagem do editor em PNG. | editor: Save Screenshot |
| Estatísticas de desempenho | — | sempre | Mostra FPS e tempo de quadro. | editor: Show Stats for Nerds |
| Depuração da interface | — | build de desenvolvimento | Submenu com Editor de estilo, Depurador, Métricas e Pilha do ImGui (só em build de desenvolvimento). | editor: ImGui Debugging |

## Modelo

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Importar dados do Inochi Session... | — | projeto aberto | Copia os vínculos de rastreamento de um modelo exportado pelo Inochi Session. | editor: Import Inochi Session Data |
| Texturas > Pré-multiplicar alfa | — | projeto aberto | Pré-multiplica as texturas pelo alfa (modelos antigos). | editor: Premultiply textures |
| Texturas > Sangrar cores... | — | projeto aberto | Espalha a cor para os pixels transparentes (contorno em alfa reto). | editor: Bleed textures... |
| Texturas > Gerar mipmaps | — | projeto aberto | Regera os mipmaps. | editor: Generate Mipmaps... |
| Texturas > Trocar textura... | — | parte selecionada | Troca a imagem da parte mantendo a malha (C01). | etapa C01 |
| Gerar nomes de camada | — | projeto aberto | Cria informação de camada a partir dos nomes dos nós. | editor: Generate fake layer name info... |
| Gerar malha automática | Ctrl+M | parte selecionada | Gera a malha da parte pelo contorno (C03/C04, CDT da P04). | etapa C04 |
| Validar modelo | — | projeto aberto | Procura problemas de estrutura e malha (H03). | etapa H03 |
| Recuperação > Tentar reparo completo | — | projeto aberto | Roda todos os reparos abaixo. | editor: Attempt full repair... |
| Recuperação > Regenerar IDs dos nós | — | projeto aberto | Gera IDs novos para todos os nós. | editor: Regenerate Node IDs |

## Rig

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Novo parâmetro... | Ctrl+Shift+P | modo de edição do modelo | Submenu com os tipos de parâmetro; o atalho cria um 1D de 0 a 1. | editor: New Parameter |
| Zerar parâmetros | — | há parâmetro | Volta todos os parâmetros ao valor padrão. | editor: Reset parameters |
| Configurar pares de espelho... | — | sempre | Abre a janela que liga as partes da esquerda e da direita. | editor: Configure Flip Pairings |
| Adicionar do catálogo de parâmetros... | — | projeto aberto | Cria parâmetros padrão (piscar, boca, cabeça) do catálogo (H01). | etapa H01 |
| Gerar parâmetros automaticamente... | — | projeto aberto | Sugere parâmetros e vínculos pelas camadas (H02). | etapa H02 |
| Espelhar deformação | — | parâmetro com chave selecionada | Copia a deformação para o lado oposto (D02). | etapa D02 |
| Adicionar osso | B | parte selecionada | Cria um osso no esqueleto (D04). | etapa D04 |
| Pintar pesos | W | osso selecionado | Entra no modo de pintura de pesos (D06). | etapa D06 |
| Detectar distorções | — | projeto aberto | Marca malhas que dobram ou invertem (H04). | etapa H04 |

## Física

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Simular física | Ctrl+Shift+F | projeto aberto | Liga e desliga a simulação no editor. | editor: Enable physics |
| Predefinições... | — | física selecionada | Aplica uma predefinição (cabelo, roupa, acessório) (F02). | etapa F02 |
| Vento e gravidade... | — | projeto aberto | Ajusta vento e gravidade da cena (F03). | etapa F03 |
| Mostrar forças | — | simulação ligada | Desenha as forças na visão (F04). | etapa F04 |
| Reiniciar simulação | Ctrl+Shift+R | sempre | Volta a física ao repouso. | editor: Reset physics |

## Animação

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Tocar / pausar | Espaço | espaço Animação | Toca ou pausa a animação; Ctrl+Espaço volta ao início (atalho já existe). | editor: Play / Pause |
| Quadro anterior | Seta esquerda | espaço Animação | Volta um quadro (atalho já existe). | editor: Previous Frame |
| Próximo quadro | Seta direita | espaço Animação | Avança um quadro (atalho já existe). | editor: Next Frame |
| Inserir quadro-chave | K | espaço Animação | Grava o valor atual como chave. No original é N ou Insert, que ficam como alternativos. | editor: Add Keyframe |
| Remover quadro-chave | Shift+K | espaço Animação | Apaga a chave do quadro. No original é R ou Delete. | editor: Remove Keyframe |
| Nova animação... | — | fora da edição de malha | Cria uma animação (G01). | editor: New Animation... |
| Editor de curvas | — | espaço Animação | Abre as curvas das chaves (G03). | etapa G03 |
| Biblioteca de movimentos... | — | projeto aberto | Aplica movimentos prontos (G04). | etapa G04 |
| Importar áudio... | — | espaço Animação | Põe um áudio na linha do tempo (G05). | etapa G05 |
| Gerar sincronização labial | — | há áudio na linha do tempo | Cria a trilha de boca a partir do áudio (G06, método da P16). | etapa G06 |

## Rastreamento

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Webcam | Ctrl+Shift+T | projeto aberto | Liga e desliga o rastreio pela câmera (I02). | etapa I02 |
| Celular (VTube Studio / iFacialMocap)... | — | projeto aberto | Recebe o rastreio do celular na rede local (I03, receptor da P14). | etapa I03 |
| Corpo e mãos | — | webcam ligada | Liga o rastreio de corpo e mãos (I04/I05). | etapa I04 |
| Calibrar | Ctrl+Shift+C | rastreio ligado | Grava a pose neutra (2 s parado). | etapa I02 |
| Enviar ao OBS (Spout2) | — | Windows | Liga a saída Spout2 para o OBS (I06, P15). | etapa I06 |

## Exportar

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Modelo Inochi2D (.inp)... | Ctrl+E | projeto aberto | Exporta o modelo para o runtime. | editor: Inochi2D Puppet |
| Imagem > PNG... | — | projeto aberto | Exporta a imagem atual em PNG. | editor: PNG (*.png) |
| Imagem > JPEG... | — | projeto aberto | Exporta em JPEG. | editor: JPEG (*.jpeg) |
| Imagem > TGA... | — | projeto aberto | Exporta em TGA. | editor: TARGA (*.tga) |
| Vídeo (MP4)... | — | FFmpeg disponível e animação existente | Exporta a animação em vídeo (J01, FFmpeg da P18). | editor: Video |
| GIF animado... | — | animação existente | Exporta em GIF (J02). | etapa J02 |
| PSD com camadas... | — | projeto aberto | Exporta as partes como camadas de PSD (J03). | etapa J03 |

## Ajuda

| Item | Atalho | Ativo quando | Ação | Origem |
|---|---|---|---|---|
| Documentação | F1 | sempre | Abre a documentação do Inochi Creator no navegador (a do InochiVTuber entra depois). | editor: Online Documentation |
| Documentação do Inochi2D | — | sempre | Abre a documentação do formato Inochi2D no navegador. | editor: Inochi2D Documentation |
| Atalhos de teclado | Ctrl+/ | sempre | Mostra esta lista de atalhos. | editor: Keyboard Shortcuts |
| Relatar um problema... | — | página de relatos ligada (config.d) | Abre a página de relatos do projeto (sem enviar dados). Escondido enquanto o endereço estiver vazio. | editor: Report a Bug |
| Sugerir uma função... | — | página de sugestões ligada (config.d) | Abre a página de sugestões do projeto. Escondido enquanto o endereço estiver vazio. | editor: Request a Feature |
| Sobre o InochiVTuber | — | sempre | Versão, licenças e créditos (avisos de terceiros da P01). | editor: About |

## Itens do editor original que saem

| Rótulo | Motivo |
|---|---|
| Donate | Link de doação do Inochi2D (Patreon); não é do InochiVTuber. |
| Edit | Nome do menu (vira Editar). |
| File | Nome do menu (vira Arquivo). |
| View | Nome do menu (vira Ver). |
| Tools | Menu dividido entre Modelo e Ver. |
| Help | Nome do menu (vira Ajuda). |
| Import | Submenu; os itens estão em Arquivo > Importar. |
| Merge | Submenu; os itens estão em Arquivo > Mesclar. |
| Export | Vira o menu Exportar. |
| Image | Submenu; os itens estão em Exportar > Imagem. |
| ImGui Debugger | Dentro de Ver > Depuração da interface. |
| ImGui Metrics | Dentro de Ver > Depuração da interface. |
| ImGui Stack Tool | Dentro de Ver > Depuração da interface. |
| Inochi Creator Project | Mesclar outro projeto não fazia nada no original. |
| Verify INP File... | Só repetia o reparo completo do modelo aberto, sem conferir arquivo. |
| Textures | Submenu; os itens estão em Modelo > Texturas. |
| Puppet Recovery | Submenu; os itens estão em Modelo > Recuperação. |
| Model | Nome do menu (vira Modelo). |
| Rig | Nome do menu. |
| Physics | Nome do menu (vira Física). |
| Animation | Nome do menu (vira Animação). |
| Style Editor | Dentro de Ver > Depuração da interface. |
| Workspace | Submenu; os itens estão em Ver > Área de trabalho. |
