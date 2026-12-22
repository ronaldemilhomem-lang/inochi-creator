#!/usr/bin/env python3
"""I03 (rascunho): celular local — pareamento, autenticação, consentimento e sem nuvem.

A P14 decidiu: sem app próprio, o InochiVTuber recebe do MeowFace, do VTube Studio e do
iFacialMocap pelos protocolos deles, que **não têm senha nem chave**, só na rede local, com o
receptor novo (`tools/p14/ivt_celular.d`) pareado pelo IP. A I03 é o fluxo em volta dele:

1. **Consentimento primeiro.** Nenhuma porta abre antes de a pessoa aceitar um texto curto que diz
   o que chega (números das expressões e da cabeça, nunca imagem), por onde (só a rede da casa,
   nunca a internet) e o que fica guardado (só o IP e o nome do app, para lembrar o celular).
   Revogar fecha a porta na hora e apaga o pareamento.
2. **Sem nuvem.** O IP digitado tem de ser de rede local (10/8, 172.16/12, 192.168/16, 169.254/16,
   fc00::/7, fe80::/10) e estar na mesma sub-rede de uma placa do PC. IP público, de loopback ou
   de outra rede é recusado com o motivo. O receptor escuta só na placa dessa rede (nunca
   0.0.0.0) e só manda pacotes (pedido do VTube Studio, aperto de mão do iFacialMocap) para esse IP.
3. **Pareamento** com estados e dicas: esperando dados → desafio → pareado. Pacote de outro IP é
   recusado e contado; se só chegam pacotes de outro IP, a dica diz que o IP digitado pode estar
   errado, **sem trocar sozinho** (quem estiver na rede não pode se parear por conta própria).
4. **Autenticação pelo rosto.** Como os protocolos não têm chave, o PC pede um gesto ("pisque duas
   vezes" ou "abra a boca") e só pareia se o gesto aparecer **nos dados daquele IP** dentro do
   prazo. Isso prova que o aparelho que manda é o que a pessoa está segurando agora (IP digitado
   errado, outro celular da casa, IP reaproveitado pelo roteador). Não protege de quem forja o IP
   na mesma rede e copia o gesto: esse risco a P14 já deixou declarado e a tela avisa.
5. **Lembrar** o celular (app + IP + nome). Na próxima vez o desafio se repete, porque o roteador
   pode ter dado o IP a outro aparelho.

Uso: python tools/i03_celular.py      (confere o fluxo com eventos simulados)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import ipaddress
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import i01_provedor as i1  # noqa: E402

LACUNAS = ROOT / "docs/i03/lacunas.json"
APPS = {"meowface-vts": ("vtubestudio", 21412), "vtubestudio": ("vtubestudio", 21412),
        "meowface-ifm": ("ifacialmocap", 49983), "ifacialmocap": ("ifacialmocap", 49983)}
ESPERA_DADOS_S = 10.0
DESAFIO_S = 8.0
LIMIAR_PISCADA = 0.6
LIMIAR_BOCA = 0.5
TEXTO_CONSENTIMENTO = (
    "O InochiVTuber vai receber do seu celular só números: a abertura dos olhos e da boca, as "
    "expressões e o ângulo da cabeça. Nenhuma imagem sai do celular. Os dados vão só pela rede da "
    "sua casa, direto do celular para este PC, e nunca pela internet. Fica guardado só o IP e o "
    "nome do app, para lembrar o celular; você pode apagar quando quiser. Qualquer aparelho na "
    "mesma rede que finja ser o seu celular pode mexer no avatar: use numa rede de confiança.")
VERSAO_CONSENTIMENTO = 1


# ------------------------------------------------------------------ rede local

REDES_LOCAIS = [ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "fc00::/7", "fe80::/10")]


def conferir_ip(texto: str, interfaces: list[str], permitir_loopback: bool = False) -> tuple[str | None, str | None]:
    """(placa local onde escutar, None) ou (None, motivo). interfaces: 'ip/prefixo' das placas do PC."""
    try:
        ip = ipaddress.ip_address(texto.strip())
    except ValueError:
        return None, "isso não é um IP; copie o número que o app mostra (ex.: 192.168.0.23)"
    if ip.is_loopback:
        if permitir_loopback:
            return str(ip), None
        return None, "esse IP é o próprio PC; digite o IP do celular"
    if ip.is_multicast or ip.is_unspecified or (ip.version == 4 and ip == ipaddress.ip_address("255.255.255.255")):
        return None, "esse IP não é de um aparelho"
    if not any(ip in r for r in REDES_LOCAIS):
        return None, "esse IP é da internet, não da sua casa; o InochiVTuber só recebe pela rede local"
    for placa in interfaces:
        rede = ipaddress.ip_interface(placa)
        if rede.ip.version == ip.version and ip in rede.network:
            if ip == rede.ip:
                return None, "esse IP é deste PC; digite o IP do celular"
            return str(rede.ip), None
    return None, ("esse IP não está na mesma rede que este PC; ligue o celular no mesmo Wi-Fi "
                  "(redes de convidados costumam separar os aparelhos)")


# ------------------------------------------------------------------ o fluxo

class Pareamento:
    """Máquina de estados. Toda ação de rede passa por aqui: `escuta` e `envia_para` dizem o que o
    receptor da P14 pode fazer em cada momento (o receptor obedece; o teste confere)."""

    def __init__(self, interfaces: list[str], lembrado: dict | None = None, permitir_loopback: bool = False):
        self.interfaces = interfaces
        self.permitir_loopback = permitir_loopback
        self.estado = "sem_consentimento"
        self.consentimento: dict | None = None
        self.app = self.ip = self.placa = None
        self.lembrado = lembrado
        self.dica: str | None = None
        self.contagem = {"de_outro_ip": 0, "validos": 0, "ruins": 0}
        self.outros_ips: set[str] = set()
        self.eventos: list[tuple[float, str]] = []
        self.desafio: dict | None = None
        self.t_estado = 0.0

    # o que o receptor pode fazer agora
    @property
    def escuta(self) -> tuple[str, int] | None:
        if self.estado in ("esperando_dados", "desafio", "pareado") and self.placa:
            return self.placa, APPS[self.app][1]
        return None

    @property
    def envia_para(self) -> str | None:
        return self.ip if self.escuta else None

    def _ir(self, estado, agora, dica=None):
        self.estado, self.t_estado, self.dica = estado, agora, dica
        self.eventos.append((agora, estado))

    def consentir(self, agora: float, versao: int = VERSAO_CONSENTIMENTO) -> None:
        if versao != VERSAO_CONSENTIMENTO:
            raise ValueError("consentimento de outra versão do texto: mostrar o texto novo")
        self.consentimento = {"versao": versao, "em": agora}
        self._ir("pedir_ip", agora)
        if self.lembrado:
            self.escolher(self.lembrado["app"], self.lembrado["ip"], agora)

    def revogar(self, agora: float) -> None:
        self.consentimento = None
        self.lembrado = None
        self.app = self.ip = self.placa = None
        self.desafio = None
        self._ir("sem_consentimento", agora, "pareamento apagado; feche o app no celular (ele continua mandando)")

    def escolher(self, app: str, ip_texto: str, agora: float) -> None:
        if self.consentimento is None:
            raise PermissionError("sem consentimento não se abre porta")
        if app not in APPS:
            raise ValueError(f"app desconhecido: {app}")
        placa, motivo = conferir_ip(ip_texto, self.interfaces, self.permitir_loopback)
        if motivo:
            self._ir("pedir_ip", agora, motivo)
            return
        self.app, self.ip, self.placa = app, ip_texto.strip(), placa
        self.outros_ips.clear()
        self._ir("esperando_dados", agora, f"abra o {app.split('-')[0]} no celular e aponte para o IP {placa}")

    def pacote(self, origem: str, amostra: dict | None, agora: float) -> dict | None:
        """um pacote que o receptor leu (amostra = None se malformado). Devolve a amostra só se
        ela pode ir para o rastreamento (pareado e do IP certo)."""
        if self.escuta is None:
            return None  # porta fechada: na prática nem chega
        if origem != self.ip:
            self.contagem["de_outro_ip"] += 1
            self.outros_ips.add(origem)
            return None
        if amostra is None:
            self.contagem["ruins"] += 1
            return None
        self.contagem["validos"] += 1
        if self.estado == "esperando_dados":
            self._comecar_desafio(amostra, agora)
            return None
        if self.estado == "desafio":
            self._acompanhar_desafio(amostra, agora)
            return None
        return amostra

    def _comecar_desafio(self, amostra, agora):
        c = amostra["canais"]
        if "eyeBlinkLeft" in c or "eyeBlinkRight" in c:
            gesto, texto = "piscar", "pisque os dois olhos duas vezes"
        elif "jawOpen" in c:
            gesto, texto = "boca", "abra bem a boca e feche"
        else:
            self._ir("pedir_ip", agora, "este app não manda olhos nem boca; não dá para confirmar o celular")
            return
        self.desafio = {"gesto": gesto, "texto": texto, "picos": 0, "alto": False, "inicio": agora}
        self._ir("desafio", agora, texto)

    def _acompanhar_desafio(self, amostra, agora):
        d, c = self.desafio, amostra["canais"]
        if d["gesto"] == "piscar":
            v = max(c.get("eyeBlinkLeft", 0.0), c.get("eyeBlinkRight", 0.0))
            limiar, precisa = LIMIAR_PISCADA, 2
        else:
            v, limiar, precisa = c.get("jawOpen", 0.0), LIMIAR_BOCA, 1
        if v >= limiar and not d["alto"]:
            d["alto"] = True
        elif v < limiar * 0.5 and d["alto"]:
            d["alto"] = False
            d["picos"] += 1
        if d["picos"] >= precisa:
            self.lembrado = {"app": self.app, "ip": self.ip, "pareado_em": agora,
                             "consentimento": self.consentimento["versao"]}
            self._ir("pareado", agora, None)

    def tick(self, agora: float) -> None:
        """chamado a cada quadro: prazos."""
        if self.estado == "esperando_dados" and agora - self.t_estado > ESPERA_DADOS_S:
            if self.outros_ips:
                dica = (f"chegaram dados de outro aparelho ({', '.join(sorted(self.outros_ips))}), não do IP "
                        "digitado; confira o IP no app (o InochiVTuber não troca sozinho)")
            elif self.contagem["ruins"]:
                dica = "chegaram pacotes do celular, mas em outro formato; confira o protocolo escolhido no app"
            else:
                dica = ("nada chegou do celular; confira se ele está no mesmo Wi-Fi e se o firewall do Windows "
                        "deixa o InochiVTuber receber na rede privada")
            self._ir("pedir_ip", agora, dica)
        elif self.estado == "desafio" and agora - self.desafio["inicio"] > DESAFIO_S:
            self._ir("pedir_ip", agora, "o gesto não apareceu nos dados deste IP; é mesmo o celular na sua mão?")


# ------------------------------------------------------------------ conferência (eventos simulados)

CASA = ["192.168.0.10/24", "fe80::1/64"]
CEL = "192.168.0.23"
VIZINHO = "192.168.0.50"


def _rosto(t, piscada=0.05, boca=0.0, so_boca=False):
    formas = {"jawOpen": boca} if so_boca else {"EyeBlinkLeft": piscada, "EyeBlinkRight": piscada, "JawOpen": boca}
    return i1.normalizar(t, formas, {"giro": 0.0, "aceno": 0.0, "inclinacao": 0.0})


def _piscadas(t0, n=2, fps=30):
    """sequência de amostras com n piscadas de 150 ms."""
    out = []
    for k in range(int(2.5 * fps)):
        t = t0 + k / fps
        fase = (t - t0) % 1.0
        fechado = (fase > 0.3 and fase < 0.45) and (t - t0) < n * 1.0
        out.append((t, _rosto(t, 0.9 if fechado else 0.05)))
    return out


def roteiro(p: Pareamento, eventos):
    for e in eventos:
        if e[0] == "pacote":
            _, t, origem, a = e
            p.pacote(origem, a, t)
        elif e[0] == "tick":
            p.tick(e[1])


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    # IPs
    casos_ip = {"192.168.0.23": "192.168.0.10", "8.8.8.8": None, "192.168.1.23": None, "127.0.0.1": None,
                "192.168.0.10": None, "abc": None, "0.0.0.0": None, "fe80::23": "fe80::1", "10.0.0.5": None}
    for ip, placa in casos_ip.items():
        got, motivo = conferir_ip(ip, CASA)
        if got != placa or (placa is None and not motivo):
            erros.append(f"IP {ip}: placa {got}, motivo {motivo}")
    # 1. nada abre sem consentimento
    p = Pareamento(CASA)
    if p.escuta is not None:
        erros.append("porta aberta antes do consentimento")
    try:
        p.escolher("meowface-vts", CEL, 0.0)
        erros.append("escolher sem consentimento deveria falhar")
    except PermissionError:
        pass
    # 2. caminho feliz: consentir, IP, dados, duas piscadas -> pareado
    p.consentir(1.0)
    p.escolher("meowface-vts", CEL, 2.0)
    if p.escuta != ("192.168.0.10", 21412) or p.envia_para != CEL:
        erros.append(f"escuta {p.escuta} / envia {p.envia_para}")
    roteiro(p, [("pacote", 3.0, CEL, _rosto(3.0))])
    if p.estado != "desafio" or "pisque" not in (p.dica or ""):
        erros.append(f"depois do primeiro pacote: {p.estado} {p.dica}")
    roteiro(p, [("pacote", t, CEL, a) for t, a in _piscadas(3.1)])
    if p.estado != "pareado" or not p.lembrado:
        erros.append(f"duas piscadas deveriam parear: {p.estado}")
    if p.pacote(CEL, _rosto(6.0), 6.0) is None:
        erros.append("pareado: amostra do celular deveria passar")
    if p.pacote(VIZINHO, _rosto(6.0, boca=1.0), 6.0) is not None or p.contagem["de_outro_ip"] != 1:
        erros.append("pacote de outro IP deveria ser recusado")
    # 3. vizinho tenta o desafio: o gesto dele não conta
    q = Pareamento(CASA)
    q.consentir(0.0)
    q.escolher("meowface-vts", CEL, 0.0)
    roteiro(q, [("pacote", 0.5, CEL, _rosto(0.5))] + [("pacote", t, VIZINHO, a) for t, a in _piscadas(0.6)] +
            [("pacote", 0.6 + k / 30, CEL, _rosto(0.6 + k / 30)) for k in range(60)] + [("tick", 9.0)])
    if q.estado != "pedir_ip" or "gesto" not in (q.dica or ""):
        erros.append(f"gesto do vizinho não deveria parear: {q.estado} {q.dica}")
    # 4. IP errado: só chegam dados de outro aparelho -> dica, sem trocar sozinho
    r = Pareamento(CASA)
    r.consentir(0.0)
    r.escolher("meowface-vts", "192.168.0.24", 0.0)
    roteiro(r, [("pacote", k / 30, CEL, _rosto(k / 30)) for k in range(60)] + [("tick", 11.0)])
    if r.estado != "pedir_ip" or CEL not in (r.dica or "") or r.ip != "192.168.0.24":
        erros.append(f"IP errado: {r.estado} {r.dica} {r.ip}")
    # 5. nada chega -> dica de Wi-Fi/firewall
    s = Pareamento(CASA)
    s.consentir(0.0)
    s.escolher("ifacialmocap", CEL, 0.0)
    s.tick(10.5)
    if s.estado != "pedir_ip" or "firewall" not in (s.dica or ""):
        erros.append(f"sem dados: {s.dica}")
    # 6. app só com boca -> desafio de boca
    u = Pareamento(CASA)
    u.consentir(0.0)
    u.escolher("vtubestudio", CEL, 0.0)
    roteiro(u, [("pacote", 0.1, CEL, _rosto(0.1, so_boca=True))])
    if u.desafio is None or u.desafio["gesto"] != "boca":
        erros.append("app sem olhos deveria pedir a boca")
    roteiro(u, [("pacote", 0.2 + k / 30, CEL, _rosto(0.2 + k / 30, boca=0.8 if 5 < k < 15 else 0.0, so_boca=True))
                for k in range(30)])
    if u.estado != "pareado":
        erros.append(f"boca aberta e fechada deveria parear: {u.estado}")
    # 7. revogar fecha a porta e apaga
    p.revogar(10.0)
    if p.escuta is not None or p.lembrado is not None or p.pacote(CEL, _rosto(10.1), 10.1) is not None:
        erros.append("revogar deveria fechar a porta e apagar o pareamento")
    # 8. lembrado: na volta, desafio de novo (o IP pode ser de outro aparelho agora)
    lemb = {"app": "meowface-vts", "ip": CEL}
    v = Pareamento(CASA, lembrado=lemb)
    if v.escuta is not None:
        erros.append("lembrado não abre porta antes do consentimento da sessão")
    v.consentir(0.0)
    roteiro(v, [("pacote", 0.1, CEL, _rosto(0.1))])
    if v.estado != "desafio":
        erros.append(f"celular lembrado deveria passar pelo desafio de novo: {v.estado}")
    # 9. nunca escuta em 0.0.0.0 nem manda para fora da rede local, em nenhum estado visto
    for pp in (p, q, r, s, u, v):
        if pp.escuta and (pp.escuta[0] in ("0.0.0.0", "::") or not any(
                ipaddress.ip_address(pp.escuta[0]) in rr for rr in REDES_LOCAIS)):
            erros.append(f"escuta fora da rede local: {pp.escuta}")
        if pp.envia_para and not any(ipaddress.ip_address(pp.envia_para) in rr for rr in REDES_LOCAIS):
            erros.append(f"envio para fora da rede local: {pp.envia_para}")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"i03": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=True))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
