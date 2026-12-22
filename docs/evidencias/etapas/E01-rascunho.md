# E01 — Renderização isolada (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A E01 continua `pendente`** no plano
  (depende da B04, da P10 e da P20).
- Critério: comparar original, Raylib e fastgltf; viewport fora da tela sem regressão.

## Já decidido na P10 (não muda)

- A comparação foi feita na P10. A referência 3D é desenhada no **mesmo** contexto OpenGL do
  editor, com FBO próprio, e guarda e devolve todo estado que mexe. No windows-fork, com o Aka
  aberto, a cena do Inochi2D ficou igual antes e depois (pixels e 58 estados).
- A Raylib fica de fora (janela e contexto próprios). O fastgltf também (caiu em 3 arquivos hostis).
- Leitor glTF: cgltf v1.15 compilado pelo próprio LDC.

## O que o rascunho acrescenta

**Guarda no fonte (`tools/e01_estado.py`, passo no CI).** O isolamento só continua verdade se
cada mudança nova no código do render também guardar e devolver o estado. O CI da P10 confere
isso rodando o editor; a guarda nova confere direto no fonte D, em menos de 1 s e sem placa de
vídeo:
- toda chamada que muda estado global precisa ler o valor antes e escrever de novo depois;
- uma chamada `gl*` nova que a guarda não conhece reprova, para ninguém escapar dela sem querer;
- o que mora em objeto próprio (uniform, VAO, parâmetro de textura) fica isento.

No render da P10 a guarda passa: 5 funções mexem em estado, e o `render` mexe em 21 estados,
todos guardados e devolvidos, inclusive os índices do blend. Os testes tiram uma devolução, tiram
uma leitura, põem a leitura depois da mudança, põem um `glBlendFunc` sem guarda e uma chamada
desconhecida, e a guarda pega todos.

**Contrato do módulo (`docs/e01/integracao.json`).**
- O código sai de `tools/p10` para `source/creator/ref3d/`.
- No máximo um render por quadro, e só com o painel visível.
- Nunca desenhar o viewport duas vezes no mesmo quadro: cada desenho avança a física (P10).
- Os erros do OpenGL ficam separados por origem.

## Lacunas no editor

1. **Alta:** o viewport não tem lugar para a referência 3D. O `inEndScene` deixa teste de
   profundidade e descarte de faces ligados para quem vem depois.
2. **Alta:** o build do editor não tem o cgltf. Ele precisa entrar em `third_party`, com licença,
   origem e hash.
3. **Média:** a automação esvazia a fila de erros do OpenGL sem saber quem gerou. Com o erro de
   todo quadro do `inEndScene`, um erro novo da referência se perderia.
4. **Baixa:** os testes visuais (Q05) ainda não cobrem a referência 3D.

**Observação:** rodando a guarda no código do próprio editor (só para ver), quatro arquivos mudam
estado sem devolver. É o estilo "define o que usa", que combina com a referência, porque ela
devolve tudo. A regra para a E01 é não supor que algum estado sobrou do quadro anterior.

## Falta para fechar a E01 (depois da P20)

- Mover o render para o editor, com o painel (layouts da B03/B04).
- cgltf no build.
- Cenas visuais da referência na Q05.
- 60 FPS medidos no PC do dono.

## Verificação

- `python tools/e01_estado.py` (passo no CI da fundação) e `tests/foundation/test_e01_estado.py`
  (10 testes).
