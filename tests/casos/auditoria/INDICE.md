# Índice dos casos de auditoria

Rastreia as 89 pendências da auditoria (`docs/plano/auditoria.json`) até os casos de teste. A pendência Q06 pede um caso por ID, escrito antes de a etapa começar; esta tabela mostra quais IDs já têm caso crítico (`docs/qualidade/casos-criticos.json`) e quais ainda não têm nenhum. Os casos por etapa ficam em `tests/casos/etapas/`.

Cobertos por caso crítico: 39 de 89.

| ID | Política | Etapas | Casos críticos | Critério de aceite |
|---|---|---|---|---|
| C01 | Procedimento | A04, A05 | — | BASE.lock registra SHA, tag, formato e combinação que compila e passa testes de modelos originais. |
| C02 | Procedimento | A04, P20 | — | Build limpo repetível em Windows x64; inventário de dependências e versões completo, sem resolução aberta no build final. |
| C03 | Adiado (fontes) | A01, P02 | — | docs/mapa-codigo.csv rastreia cada função externa integrada; rejeições justificadas por teste ou licença. |
| C04 | Procedimento | P03, A05 | QC21, QC31 | Teste D/C++ de ida e volta, ownership, erros e chamadas concorrentes; nenhum pânico/exceção cruza a ABI; processo auxiliar pode falhar sem derrubar editor. |
| C05 | Procedimento | P06, D04, D05, D06 | QC19 | Round-trip preserva dados; teste de poses combinadas, IK, física e limites. Escolha registrada antes de D04–D06. |
| C06 | Procedimento | D06, J04 | QC06, QC19 | 10 poses e combinações extremas + animação e física; comparação visual/geométrica no Session original quando compatível e no runtime estendido para todos os recursos aprovados. |
| C07 | Procedimento | P01, P20, Q16 | QC20 | Zero dependência distribuída com licença desconhecida ou não aprovada. Avisos, fontes correspondentes, patches e obrigações verificadas por componente. |
| C08 | Adiado (fontes/build) | A05, A06 | QC01, QC04, QC05, QC06 | Build Windows original, abertura/salvamento/exportação e comparação de modelos de referência. |
| C09 | Procedimento | B05, B06, Q06 | QC05, QC08, QC09 | Round-trip sem perdas; testes de ZIP malicioso, disco cheio, versões desconhecidas e migração/reversão. Projeto original preservado. |
| C10 | Procedimento | P03, P11, P17 | QC21 | Cada piloto tem evidência, fallback e aprovação própria. Tracking mede p50/p95 ponta a ponta em hardware fixado. |
| A01 | Decidido | A01, A02, A03, A04, A05, A06, P20 | — | Grafo acíclico com gates por requisito. Nenhum trabalho dependente inicia antes da aprovação; todos os 100 IDs preservados. |
| A02 | Procedimento | A01, Q01 | — | Grafo sem ciclos; toda etapa fora da fase 0 tem pelo menos uma predecessora. |
| A03 | Decidido | A01, B04 | — | Verificação de imports e contratos; nenhum ciclo; runtime validado. |
| A04 | Procedimento | P03, Q03 | QC21, QC31 | Testes de versão, buffers inválidos, cancelamento e ownership; contrato por módulo. |
| A05 | Procedimento | P03, Q08, Q12 | QC30 | Sem regressão de p95 e sem pausas perceptíveis no cenário de referência; perfil e orçamento aprovados em Q12. |
| A06 | Procedimento | P14, I03, Q09 | QC28 | Entradas inválidas e excesso de mensagens não derrubam editor; reconexão, cancelamento e recuperação testados. |
| A07 | Decidido | P20, A03 | — | Um registro de decisão (docs/decisoes/) por substituição, atendendo aos 3 itens. |
| A08 | Procedimento | P01, A04 | — | Cada componente tem SHA, licença e caminho/símbolo mapeados, build reaplicável e SBOM. |
| A09 | Procedimento | P10, P15, E01 | — | Sem artefatos, deadlock ou vazamentos em troca de ambientes, GPUs e captura. |
| A10 | Procedimento | P09, P10, P20 | — | ADR com escolha, benchmark, impactos de build, licença e fallback. |
| U01 | Procedimento | B01 | — | Tema aplicado em todas as janelas e logo aprovado por escrito. |
| U02 | Decidido | B02 | — | 100% dos itens documentados; nenhum item sem ação. |
| U03 | Decidido | B02, B05 | QC23 | Todo botão tem dica em pt-BR; todo botão que altera o modelo pode ser desfeito. |
| U04 | Decidido | B03, B04 | — | "Restaurar layout" volta exatamente ao padrão em cada espaço. |
| U05 | Decidido | B02 | — | 0 conflitos no mesmo contexto (verificação automática sobre o CSV). |
| U06 | Decidido | B04, Q19 | — | Um usuário de teste completa o fluxo com o modelo de exemplo em ≤ 60 min, sem ajuda (Q10). |
| U07 | Decidido | B02, B06 | — | Nenhuma mensagem fora do catálogo (busca automática no código). |
| U08 | Decidido | B03, Q05 | — | Capturas em 1280×720 a 100%, 1920×1080 a 125% e 3840×2160 a 200% sem texto cortado nem sobreposto. |
| R01 | Procedimento | P04, C03, C04 | QC06, QC19, QC22 | Ilhas, buracos, bordas finas, transparência e casos extremos; índices válidos, sem triângulos degenerados; vencedor P04 documentado. |
| R02 | Procedimento | C05, C06 | QC19, QC22 | Qualidade e custo comparados com original; limites configuráveis, sem inversões não justificadas em poses de teste. |
| R03 | Procedimento | P02, D01 | — | ≥90% em fixtures padronizadas como meta inicial; amostra assimétrica e nomes não padronizados; tudo corrigível manualmente. |
| R04 | Procedimento | D01, H02, H06 | — | Modelo de exemplo pisca, fala e gira; medir tempo de ajuste (meta 15 min) e erros em múltiplos modelos; undo completo. |
| R05 | Decidido | H01, H02 | — | 100% dos parâmetros dos modelos de rig saem já ligados. |
| R06 | Procedimento | P05, D03, H05 | QC23 | Medir inversões, área, alongamento e erro visual antes/depois; prévia, rollback e diagnóstico dos casos não corrigíveis. |
| R07 | Decidido | D02 | — | Olho esquerdo espelhado para o direito difere ≤ 2 px após a normalização. |
| R08 | Procedimento | P05, D06 | QC19 | Pesos não negativos, soma 1 ±0,001, vértices sem influência tratados e poses sem descontinuidades injustificadas. |
| R09 | Procedimento | P06, D06 | — | Poses simples e combinadas, alvos inalcançáveis e movimentos ao vivo; exportação legada somente se validada. |
| R10 | Procedimento | D06, F01 | QC22 | Testes com parâmetros simultâneos, FK/IK, física e exportação; ordem real registrada. |
| R11 | Procedimento | D04, D05 | — | Entradas extremas, alvos inalcançáveis e modelos com faixas diferentes respeitam restrições. |
| R12 | Procedimento | C01, C02 | — | Trocas compatíveis preservam chaves; imagens diferentes sinalizam risco, undo restaura integralmente. |
| L01 | Procedimento | P10, E01 | — | Viewport 3D, modelos e projeção funcionando no hardware de referência sem regressão 2D; meta 60 FPS aferida. |
| L02 | Procedimento | E02 | — | Três modelos abrem, giram e possuem licença e hashes registrados. |
| L03 | Procedimento | E02, E03 | — | Cada controle tem faixa e teste; valores persistidos; sem distorções não intencionais. |
| L04 | Procedimento | E04, E05 | — | Erro medido em fixtures com resolução fixa (meta inicial 3 px); prévia sobreposta e ajuste manual. |
| L05 | Decidido | E06 | — | Girar o manequim a 30° de yaw leva o parâmetro X exatamente a 1,0. |
| L06 | Procedimento | E01, Q11 | — | 30 min alternando 2D/3D e captura; zero erros gráficos ou artefatos de regressão. |
| F01 | Procedimento | P09, F01 | — | Estabilidade por FPS, comparação com original e runtime estendido se necessário; decisão P09. |
| F02 | Procedimento | — | — | Calibradas uma vez nos modelos Q02 e aprovadas visualmente; valores finais gravados em fisica/predefinicoes.json. |
| F03 | Fora da 1.0 | — | — | Entra no backlog da 1.x. |
| F04 | Procedimento | F03, F05 | QC24 | Valores extremos limitados, sem instabilidade; efeito reproduzido em preview e runtime próprio. |
| F05 | Procedimento | F06, J01 | QC24 | Repetição determinística no mesmo ambiente, tolerância numérica/visual em GPUs distintas; duração e áudio corretos. |
| AN01 | Procedimento | P07, G01 | — | Animações originais abrem sem perda; seek, FPS variados e exportação sincronizados. |
| AN02 | Decidido | G04 | — | Todo arquivo passa na validação do schema. |
| AN03 | Procedimento | G04 | — | Transições suaves dentro de tolerância, respeitando chaves intencionalmente descontínuas. |
| AN04 | Procedimento | P08, G03 | — | Testes numéricos de curvas e edição; preservação da interpolação legada. |
| AN05 | Procedimento | G05 | — | Formatos aprovados abrem offline, seek e relógio estáveis; mensagens de erro e cancelamento. |
| AN06 | Decidido | G05, J01 | QC18 | Teste com claquete (bipe + clarão) medido no início e no fim do vídeo exportado. |
| AN07 | Procedimento | P16, G06 | — | 20 frases, ≥2 vozes e 3 avaliadores; meta inicial ≥80% de coerência, medir atraso e permitir correção manual. |
| AN08 | Decidido | G04, H01 | — | Movimento do modelo A roda no modelo B (ambos feitos com os modelos de rig do R04). |
| T01 | Procedimento | P11, P12, I02, I04, I05 | QC17 | Face/corpo/mãos testados com câmera real, perda e recuperação; backend facial selecionável quando viável. |
| T02 | Procedimento | P14, I03 | — | Ao menos uma solução suportada por plataforma-alvo conecta localmente sem nuvem obrigatória; instruções e limitações registradas. |
| T03 | Procedimento | P14, I03 | QC17 | Teste real em Android e iPhone compatíveis, ≥15 min cada, reconexão e comunicação LAN. |
| T04 | Procedimento | I01, I03 | QC17 | Mesmo protocolo validado em PC/celular; entradas inválidas, portas e desconexões testadas. |
| T05 | Procedimento | I02, I04, I05 | — | Neutro e amplitudes reproduzíveis, lateralidade e confiança verificadas; reset de perfil. |
| T06 | Procedimento | P13, I01, I02 | QC17 | Entradas documentadas; movimentos de cabeça, corpo e dedos mapeados; oclusão e latência testadas. |
| T07 | Decidido | I02, I04, I05 | QC17 | Tapar a câmera ou sair do quadro não gera salto visível. |
| T08 | Decidido | P11, I02 | — | Rastreamento estável por 10 min com a webcam mínima. |
| T09 | Procedimento | P19, I06, Q12 | QC15, QC17 | Medições de 10 min e 24 h; manter 30 FPS de tracking e buscar p95 de latência <100 ms no cenário definido. |
| T10 | Procedimento | P15, I06 | QC25 | 1 h de transmissão com transparência real em caminho suportado, fallback e diferentes GPUs; OBS externo documentado. |
| E01 | Procedimento | P17, J03 | QC26 | PSD validado em Krita/GIMP/Photoshop quando disponível; round-trip de camadas e pixels, Unicode e limites. |
| E02 | Procedimento | P18, J01, J02 | QC18 | MP4/GIF abrem em leitores de referência; áudio, FPS, duração, transparência quando suportada e licença aprovados. |
| E03 | Procedimento | J01, J02, Q12 | QC18 | Exportações longas e 4K em hardware de referência sem exaurir memória; falhas de espaço recuperáveis. |
| E04 | Procedimento | D06, J04 | QC06 | Editor e runtime próprios preservam todos os recursos; original recebe apenas exportações legadas validadas. |
| E05 | Procedimento | A05, J06 | QC02 | Dois builds limpos do mesmo commit passam; logs, versões e artefatos rastreáveis. |
| E06 | Procedimento | J06, Q17 | QC12, QC13, QC14 | Windows 10/11 limpo sem internet: instalar, editar, rastrear, exportar MP4/GIF/PSD, atualizar e desinstalar sem perder projetos. |
| E07 | Procedimento | Q20 | — | Executável e instalador assinados, ou o hash publicado junto de cada versão. |
| E08 | Fora da 1.0 | — | — | Entra no backlog da 1.x. |
| Q01 | Procedimento | — | — | Máquinas reais de referência, requisitos publicados com evidência; metas calibradas antes da integração. |
| Q02 | Procedimento | A06, Q01 | QC03, QC09 | Fixtures licenciadas, hashes e cenários reproduzíveis. |
| Q03 | Procedimento | P19, Q12 | QC15, QC16 | Orçamentos fixados em Q01; memória de pico e tendência de 24 h, sem vazamento confirmado. |
| Q04 | Procedimento | — | QC27 | Comparador e revisão humana de |
| Q05 | Procedimento | Q02 | QC29 | regressões; mudança de tolerância documentada, não para ocultar bugs. Relatórios CI e cobertura; todos os cenários críticos executados independentemente da porcentagem; bloquear regressões sem justificativa. |
| Q06 | Procedimento | Q01, Q02, Q03, Q04, Q05, Q06 | — | Os 89 IDs têm caso escrito. |
| Q07 | Decidido | Q19, Q20 | QC08 | Zero S1/S2 conhecidos na 1.0; triagem, reprodução e reteste documentados. |
| Q08 | Decidido | P20, Q16 | — | Registro trimestral em docs/dependencias-revisao.md. |
| Q09 | Decidido | Q15 | — | Arquivo publicado e o canal testado uma vez. |
| Q10 | Procedimento | Q19 | — | Critérios de usabilidade atingidos e S1/S2 corrigidos antes de 1.0; reteste dos bloqueadores. |
| Q11 | Decidido | Q20 | QC07, QC08, QC14 | Política publicada em MANUTENCAO.md. |
| Q12 | Adiado (app integrado) | Q13, Q20 | QC16 | Relatório com logs e hardware, zero travamento/perda e metas aprovadas antes da 1.0. |
