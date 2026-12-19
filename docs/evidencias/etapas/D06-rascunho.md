# D06 — Pesos e runtime (rascunho)

- Data: 17/12/2026. Branch `claude/project-thread-477o7t`. **A D06 continua `pendente`** no plano
  (depende da D05, da D03 e da P20). Rascunho sobre o formato `rig.ivt.json` da D04.
- Critério: pesos, normalização, pintura; bake testado ou runtime estendido, sem perdas
  silenciosas. R08: pesos não negativos, soma 1 ±0,001, vértice sem influência tratado, no
  máximo 4 influências.

## Já decidido na P06 (não muda)

Os ossos rodam no runtime estendido (skinning exato, 20 µs por peça). O bake em ligações do
Inochi2D é só exportação para o runtime padrão, com lista de perdas. Pesos BBW com 4 influências.

## O que o rascunho faz (`tools/d06_pesos.py`)

- **Normalizar:** tira peso negativo, zero ou inválido, fica com as 4 maiores e soma 1. Se nada
  sobra, é erro ("sem influência"), nunca peso zero calado.
- **Sem influência:** o vértice vai inteiro para o osso mais próximo e entra no relatório.
- **Pincel de peso:** a mesma queda do pincel circular do editor. Soma ou tira peso de um osso, e
  a diferença sai ou entra nos outros ossos livres, na proporção. Osso travado nunca muda. Se não
  há para onde mandar o peso tirado, o vértice não muda e conta como bloqueado. 60 pinceladas
  aleatórias em 200 vértices: soma 1, máximo 4, nada negativo, travados intactos.
- **Skinning (referência do runtime estendido):** LBS 2D sobre o rig da D04.
- **Plano de exportação:** para cada peça, cada parâmetro cai em um destino, e perda sempre tem
  texto.

## Achado: o ancestral comum sai exato

Os ossos que são ancestrais de **todas** as influências da peça movem a peça inteira como corpo
rígido (os pesos somam 1, então o giro do ancestral sai da soma). Esses parâmetros viram rotação de
um nó pai com pivô na junta (`transform.r.z`, que o SDK já anima) e saem exatos. Conferido no
exemplo com erro < 10⁻⁹ px.

Consequência: um braço de 2 ossos com pesos só neles sai **exato** (nó + 1D), e não em grade 2D
como a P06 supunha. A grade 2D só é necessária quando os pesos também caem acima do ancestral
comum (por exemplo, uma manga presa no corpo).

Também conferido: ossos que não são um ancestral do outro (braço esquerdo e direito na gola)
somam exato em ligações 1D. Ossos encadeados somados erram mais de 20 px no exemplo, o que
confirma a P06.

## Exemplo (`docs/d06/parametros.json`, conferido no CI)

| Peça | Destinos | Resultado |
|---|---|---|
| tronco | corpo → nó | exato |
| cabeça | corpo → nó; cabeça → nó + 1D | exato |
| braço esquerdo | corpo, braço → nó; antebraço → 1D | exato |
| manga esquerda | corpo → nó; braço + antebraço → grade 2D | aviso: até ~12 px (P06) |
| mecha | corpo, cabeça, mecha 1 → nó; mechas 2 + 3 → grade 2D | aviso |
| braço direito (IK) | IK | perda declarada: IK só no runtime estendido |
| gola | corpo → nó; braço → 1D; IK | perda declarada |

## Lacunas no editor (`docs/d06/pesos.json`)

1. **Alta:** o pincel da malha só move vértices; não existe pintar peso, travar osso nem mapa de
   calor.
2. **Alta:** não há ossos no editor nem no SDK, e o `.inx` não guarda pesos. Os pesos ficam no
   `rig.ivt.json` (D04).
3. **Baixa:** a queda do pincel é calculada para todos os vértices a cada quadro.

## Falta para fechar a D06 (depois da P20)

- Pintura de pesos na interface, com mapa de calor.
- O runtime estendido em D (o LBS daqui é a referência para os testes).
- O exportador real com nós e ligações, medido nas peças da P06.

## Verificação

- `python tools/d06_pesos.py` (passo no CI da fundação) e `tests/foundation/test_d06_pesos.py`
  (19 testes).
