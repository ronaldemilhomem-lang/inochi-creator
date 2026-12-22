# Q11 — Compatibilidade de GPU (rascunho)

- Data: 22/12/2026. Branch `claude/project-thread-477o7t`. **A Q11 continua `pendente`** no plano
  (depende da E01, em rascunho, e da P20/G0). Pedida pelo dono em 22/12 ("prossimo"); não está com
  o Codex (a Q15 está no PR #23 dele; Q12 e Q16 esperam P19 e P20).
- Critério: "Intel/AMD/NVIDIA representativos, drivers e fallback".
- Sem as placas: este rascunho mede o que dá sem hardware. A etapa real precisa das placas de
  `docs/q11/matriz.json`.
- Ferramenta: `tools/q11_gpu.py` (testes em `tests/foundation/test_q11_gpu.py`).

## 1. O que o editor exige do OpenGL (inventário)

O editor pede um contexto **core 3.2** e, se não conseguir, **3.1**
(`source/creator/core/package.d`). As ligações do OpenGL (bindbc/i2d-opengl) carregam só as
funções que o contexto tem: as outras ficam com o ponteiro **nulo**, e chamá-las derruba o
programa no endereço 0, sem mensagem — o mesmo sintoma da queda da Q13 no notebook.

`tools/q11_gpu.py mapa` leu as 1.166 funções das ligações fixadas e gravou em
`docs/q11/mapa-gl.json` o que cada uma exige (versão do núcleo, extensão com a sua `has*()` ou
"obsoleta"). `conferir` cruza com cada chamada `gl*` do editor, dos protótipos do build de
automação (P07, P08, P10, P15, Q13) e do SDK inochi2d:

| Parte | Funções | Maior versão do núcleo | Chamadas sem conferir |
|---|---|---|---|
| Editor + protótipos | 90 | 3.3 (`glBindSampler`) e 3.2 (`glDrawElementsBaseVertex`), as duas atrás de `g_GlVersion >= 330/320` | **0** |
| SDK inochi2d | 69 | 3.0; extensão `glBlendBarrierKHR` atrás de `inAdvancedBlending` | **0** |

Nenhuma função obsoleta (que nunca existe no perfil core) nem desconhecida. Conclusão: pelo código,
**o editor não chama ponteiro nulo do OpenGL** em nenhuma placa que dê 3.1 ou mais. A queda da Q13
não vem de função de OpenGL que faltou (fica para o registro de queda da Q13 dizer).
O CI reprova chamada nova sem conferência (`docs/q11/conhecidos.json` vazio).

## 2. Reserva (fallback) medida com o OpenGL por software

No windows-fork, `tools/q11_gpu.py editor` abre a Aka com o Mesa llvmpipe forçado
(`MESA_GL_VERSION_OVERRIDE`/`MESA_EXTENSION_OVERRIDE`) em 8 perfis: padrão, 3.3, 3.2, 3.1, 3.0,
2.1, sem modos de mistura avançados e sem filtro anisotrópico. Cada um sai como abriu, recusou,
recusou com caixa (a exceção do editor abre uma `MessageBoxW` e grava o crashdump na Área de
Trabalho), caiu ou travou. Padrão, 3.3 e 3.2 têm de abrir; abaixo disso, cair ou travar é achado.

Resultado: _pendente do CI_.

## 3. Placas para a etapa real

`docs/q11/matriz.json`: Intel UHD Gen9, Intel UHD Gen12 (o notebook do dono), Iris Xe/Arc, Radeon
Vega integrada, RX 6000/7000, GTX 1050/1650, RTX 3060/4060 (com Optimus) e o Mesa do CI, com o
que medir em cada uma. Lacunas: o editor não registra a GPU/driver, a mensagem sem OpenGL é técnica
e em inglês, a caixa de exceção trava teste automático, e não há escolha de GPU em notebook com
duas placas.
