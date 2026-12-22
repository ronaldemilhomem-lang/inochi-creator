# I01 — Adaptar facetrack-d (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A I01 continua `pendente`** no plano
  (depende da H01, da P11, da P14, da P20 e do G0).
- Critério: provedor substituível e protocolo documentado.

## Lacunas (`docs/i01/lacunas.json`), todas no modo de teste do editor

1. **Provedor fechado** (alta). O adaptador é escolhido num `switch` de três (VMC, VTube Studio,
   OpenSeeFace). O MediaPipe (P11) e o receptor novo do celular (P14) não cabem sem mexer nele.
2. **Rotação em radianos presa em 0..1** (alta). O quaternion da cabeça vira radianos (inmath) e
   vai direto para um `clamp(0, 1)`. Por isso 30° viram 0,52, e girar para o outro lado dá negativo
   e é preso em 0. Só um lado da cabeça mexe o parâmetro, e só até a metade.
3. **Liga pelo nome cru** (média). O VTube Studio manda `EyeBlinkLeft` e o iFacialMocap
   `eyeBlink_L`, então trocar de app quebra as ligações. A lista de nomes só aparece com o app
   conectado, e NaN passa direto (o mesmo achado da Q03).

## O que foi feito

- **Protocolo interno documentado**: `docs/i01/protocolo.md` (texto) e `docs/i01/protocolo.json`
  (máquina).
  - 52 formas do ARKit e a cabeça em graus na convenção da E03.
  - Estados `ok`, `perdido` e `parado`; o limite de 0,5 s vem da P14.
  - Canal ausente fica ausente.
  - Tabela de nomes de cada app e tabela de eixos da cabeça de cada provedor.
- **`tools/i01_provedor.py`**:
  - `canonico` resolve os nomes;
  - `normalizar` limpa (NaN fora, faixa presa, repetido e desconhecido contados);
  - leitores do formato de cada app: VTube Studio/MeowFace, iFacialMocap, MediaPipe e
    facetrack-d (quaternion → graus);
  - interface `Provedor` com registro por nome;
  - `Gerente`, que troca de provedor com a sessão rodando e aguenta provedor que levanta
    exceção;
  - `para_catalogo`, que leva os canais aos ids da H01, com espelho.

## Conferência

- Os 52 nomes do ARKit, escritos como o VTube Studio, o MeowFace e o iFacialMocap mandam
  (gerados pelo simulador da P14), caem no mesmo canal. Os 8 extras do MeowFace são reconhecidos
  como extras.
- O mesmo rosto pelos quatro caminhos dá a mesma amostra (diferença ≤ 1e-6):
  - cabeça a 20° de giro, −10° de aceno e 5° de inclinação;
  - olho esquerdo fechado e boca meio aberta.
- Pacote com NaN, valor 1,4, nome repetido e nome inventado: sobra só o canal bom, e as quatro
  contagens batem.
- O gerente troca de provedor com a sessão rodando:
  - gravado → quebrado (vira "perdido" e repete a última amostra boa, sem cair);
  - quebrado → gravado de outro app (os mesmos canais voltam);
  - meio segundo sem amostra vira "perdido".
- A cabeça a ±25° sai certa dos dois lados, o caso que o editor de hoje perde.
- Todo id rastreado do catálogo da H01 tem conversão.

## Falta (para a etapa real)

- Em D, no editor: a interface `Provedor`, o receptor da P14 e o MediaPipe da P11 atrás dela,
  e as ligações guardando o nome canônico (ou o id da H01).
- **Sinais da cabeça de cada app**: a tabela do JSON segue a documentação de cada protocolo, mas
  ainda não foi medida. A I02 confere com a cena de pose conhecida da P11.
- O protocolo entre processos (se o rastreamento rodar fora do editor) fica para a I02/I03; o
  formato da amostra já é JSON.

Testes: `tests/foundation/test_i01_provedor.py` (10). CI: passo "I01 (rascunho)" na fundação.
