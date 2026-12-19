# I03 — Celular local (rascunho)

- Data: 18/12/2026. Branch `claude/project-thread-477o7t`. **A I03 continua `pendente`** no plano
  (depende da I02, da P20 e do G0).
- Critério: pareamento, autenticação, consentimento e sem nuvem.
- Base: a decisão da P14. Não há app próprio. O receptor novo (`tools/p14/ivt_celular.d`) recebe
  do MeowFace, do VTube Studio e do iFacialMocap, que não têm senha nem chave.

## Lacunas (`docs/i03/lacunas.json`)

1. **Escuta em toda a rede** (alta): o OpenSeeFace e o VMC escutam em `0.0.0.0` por padrão. A
   porta fica aberta em toda placa do PC, até numa rede pública.
2. **O IP do celular não confere nada** (alta):
   - o editor não confere se o IP é da rede local nem se é da mesma sub-rede;
   - o adaptador aceita pacote de qualquer IP (P14);
   - não há consentimento, nem aviso de que o protocolo não tem senha, nem dica quando nada
     chega.

## O fluxo (`tools/i03_celular.py`)

1. **Consentimento primeiro.** Nenhuma porta abre antes. O texto diz:
   - o que chega: números, nunca imagem;
   - por onde: só a rede da casa, nunca a internet;
   - o que fica guardado: o IP e o nome do app, que podem ser apagados;
   - o risco que sobra: um aparelho na mesma rede que finja ser o celular.

   O consentimento tem versão: se o texto mudar, ele é pedido de novo.
2. **Sem nuvem.**
   - O IP tem de ser de rede local e estar na mesma sub-rede de uma placa do PC.
   - O receptor escuta só nessa placa (nunca `0.0.0.0`) e só manda pacotes para o IP do celular.
   - Cada recusa diz o motivo: IP da internet, IP do próprio PC, outra rede ("redes de
     convidados costumam separar os aparelhos") ou texto que não é IP.
3. **Pareamento** em etapas: esperando dados → desafio → pareado. Depois de 10 s, as dicas
   dizem o que conferir:
   - nada chegou: mesmo Wi-Fi? o firewall do Windows deixa receber na rede privada?
   - chegaram pacotes do celular em outro formato: confira o protocolo no app;
   - chegaram dados de **outro** aparelho: mostra qual, mas **não troca sozinho**. Quem está na
     rede não consegue se parear por conta própria.
4. **Autenticação pelo gesto.** Como os protocolos não têm chave, o PC pede "pisque os dois olhos
   duas vezes" (ou "abra bem a boca e feche", num app sem olhos). O pareamento só acontece se o
   gesto aparecer **nos dados daquele IP** em até 8 s. Isso prova que quem manda é o celular na
   mão da pessoa, e não um IP digitado errado, outro celular da casa ou um IP que o roteador
   reaproveitou.

   Não protege de quem forja o IP na mesma rede e imita o gesto. Esse risco a P14 já declarou, e o
   texto do consentimento avisa.
5. **Lembrar o celular** (app e IP). Na próxima vez o gesto é pedido de novo, porque o roteador
   pode ter dado aquele IP a outro aparelho. Revogar fecha a porta, apaga tudo e avisa para fechar
   o app, porque o MeowFace continua mandando (achado da P14).

## Conferência (eventos simulados)

- **IPs:**
  - `192.168.0.23` escuta em `192.168.0.10` e `fe80::23` em `fe80::1`;
  - são recusados, cada um com o motivo: `8.8.8.8`, `192.168.1.23` (outra rede), `10.0.0.5`,
    `127.0.0.1`, o IP do próprio PC, `0.0.0.0` e texto que não é IP.
- **Antes do consentimento:** a porta fica fechada e escolher o IP é recusado.
- **Caminho feliz:**
  1. consentir;
  2. escolher o IP;
  3. o primeiro pacote pede "pisque…";
  4. duas piscadas pareiam.

  Depois disso, o pacote do celular passa e o de outro IP é recusado e contado.
- **Recusas:**
  - **vizinho pisca no lugar:** o gesto dele não conta, e em 8 s o pareamento é recusado.
  - **uma piscada só** não pareia.
  - **IP errado:** a dica mostra o IP que mandou, e o IP digitado não é trocado.
- **Outros casos:**
  - **Sem dados:** dica de Wi-Fi e firewall.
  - **App sem olhos:** pede a boca, e abrir e fechar pareia.
  - **Revogar:** fecha a porta e apaga. Pacote que chega depois não passa.
  - **Celular lembrado:** passa pelo gesto de novo.
- Em nenhum estado de nenhum caso o receptor escuta em `0.0.0.0` ou manda para fora da rede
  local.

## Falta (para a etapa real)

- A tela no editor (consentimento, IP, gesto com contagem), ligando o `ivt_celular` da P14 por
  baixo e a calibração da I02 logo depois do pareamento.
- Lista das placas de rede do PC em D (Windows: `GetAdaptersAddresses`).
- Teste real com o MeowFace do dono: pareamento pelo gesto, troca de IP do roteador e revogar.
- Mapear os 8 extras do MeowFace (`HeadLeft`, `BrowInnerUpLeft`…), que a I01 hoje guarda como
  extras.

Testes: `tests/foundation/test_i03_celular.py` (9). CI: passo "I03 (rascunho)" na fundação.
