#!/usr/bin/env python3
"""H06 (rascunho): assistente offline — fluxo guiado, relatório e cancelamento.

Junta as peças da fase H num caminho só, que roda sem internet:

1. **estrutura** (H03): mede; aplica sozinho só as correções de confiança alta da H05 que são de
   estrutura. Se ainda sobrar erro de estrutura, o fluxo para aqui (a H04 não mede modelo quebrado)
   e o relatório diz o que a pessoa precisa resolver.
2. **parâmetros** (H02): monta a prévia a partir das camadas; a pessoa escolhe as linhas
   (padrão: todas as linhas "criar"; camadas de confiança baixa nunca entram sozinhas).
3. **distorção** (H04): mede o modelo inteiro.
4. **correções** (H05): aplica as de confiança alta; as de confiança média e baixa só entram se a
   pessoa marcar (padrão: nenhuma), cada uma de novo medida antes de entrar.
5. **relatório**: o que achou, o que mudou, o que ficou para a pessoa, e quanto tempo cada etapa
   levou. Texto simples em português e JSON.

Regras:
- **Uma ação só**: o assistente inteiro entra no histórico como uma ação; desfazer volta o modelo
  e a seção EXT exatamente como eram.
- **Cancelar** a qualquer momento (entre etapas e entre itens dentro de cada etapa): nada fica
  pela metade; o modelo volta ao original e o relatório diz em que etapa parou.
- **Falha** dentro de uma etapa (exceção) é tratada como cancelamento, com a mensagem.
- **Offline**: nenhum módulo usado importa rede (conferido no código-fonte) e o fluxo roda com a
  rede bloqueada (conferido no teste).

Uso: python tools/h06_assistente.py [modelo.inx ...]   (roda com as escolhas padrão, só relatório)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import h01_catalogo as h1  # noqa: E402
import h02_gerador as h2  # noqa: E402
import h03_estrutura as h3  # noqa: E402
import h04_distorcao as h4  # noqa: E402
import h05_sugestoes as h5  # noqa: E402
import q01_fixtures as q1  # noqa: E402

LACUNAS = ROOT / "docs/h06/lacunas.json"
ETAPAS = ["estrutura", "parametros", "distorcao", "correcoes", "relatorio"]
NOMES = {"estrutura": "Conferir a estrutura", "parametros": "Criar parâmetros",
         "distorcao": "Procurar distorções", "correcoes": "Corrigir", "relatorio": "Relatório"}
CODIGOS_ESTRUTURA = {"R01", "R02", "R03", "R04", "R05", "R06", "C01", "V01", "V02", "V03", "V04",
                     "V05", "V06", "V07", "V08", "T01", "T02", "T03", "T04", "T05", "A01"}
REDE = {"socket", "ssl", "http", "urllib", "requests", "ftplib", "smtplib", "xmlrpc", "asyncio",
        "websocket", "httpx", "aiohttp"}


class Cancelado(Exception):
    pass


# ------------------------------------------------------------------ ponte puppet <-> H02

def _posicoes(puppet: dict) -> list[tuple[dict, str, float]]:
    """(nó, caminho por nomes, x absoluto) das partes desenháveis."""
    out = []
    pilha = [(puppet["nodes"], [], 0.0)]
    while pilha:
        n, nomes, x = pilha.pop()
        x += ((n.get("transform") or {}).get("trans") or [0])[0]
        if n.get("type") in ("Part", "AnimatedPart"):
            out.append((n, "/".join(nomes + [n.get("name", "")]), x))
        for f in reversed(n.get("children") or []):
            pilha.append((f, nomes + ([n.get("name", "")] if nomes or n is not puppet["nodes"] else []), x))
    return out


def camadas(puppet: dict) -> list[dict]:
    """Camadas no formato da D01/H02: x em coordenadas de documento (0 = borda esquerda).
    O Inochi2D desenha +x para a direita da tela; a D01 espera o centro do documento como meio."""
    pos = _posicoes(puppet)
    if not pos:
        return []
    xs = [x for _, _, x in pos]
    lo, hi = min(xs), max(xs)
    largura = max(hi - lo, 1.0) * 1.2
    meio = (lo + hi) / 2
    return [{"caminho": c, "centro_x": (x - meio) + largura / 2, "largura": largura} for _, c, x in pos]


def parametros(puppet: dict) -> list[dict]:
    out = []
    for p in puppet.get("param") or []:
        eixos = 2 if p.get("is_vec2") else 1
        out.append({"uuid": p["uuid"], "nome": str(p.get("name", "")),
                    "faixas": [[p["min"][e], p["max"][e]] for e in range(eixos)],
                    "padrao": list(p.get("defaults", [0, 0]))[:eixos]})
    return out


def _uuid_livre(puppet: dict) -> int:
    usados = {p["uuid"] for p in puppet.get("param") or []} | {n.get("uuid") for n, _ in h3._nos(puppet["nodes"])}
    return max([x for x in usados if isinstance(x, int)] + [0]) + 1


def para_puppet(novo: dict, uuid: int) -> dict:
    """parâmetro novo da H01/H02 no formato do arquivo do Inochi2D (uuid inteiro de 32 bits)."""
    eixos = len(novo["faixas"])
    fx = novo["faixas"] + [[0, 0]] * (2 - eixos)
    pad = list(novo["padrao"]) + [0] * (2 - eixos)
    return {"uuid": uuid, "name": novo["nome"], "is_vec2": eixos == 2,
            "min": [fx[0][0], fx[1][0]], "max": [fx[0][1], fx[1][1]], "defaults": pad,
            "axis_points": [[0, 1], [0, 1] if eixos == 2 else [0]], "merge_mode": "Additive", "bindings": []}


# ------------------------------------------------------------------ o fluxo

class Assistente:
    def __init__(self, puppet: dict, texturas: list[dict] | None = None, ext: bytes | None = None,
                 respostas: dict | None = None, cancelar=None, relogio=time.perf_counter):
        self.original = (copy.deepcopy(puppet), ext)
        self.puppet, self.ext = copy.deepcopy(puppet), ext
        self.texturas = texturas or []
        self.respostas = respostas or {}
        self._cancelar = cancelar or (lambda: False)
        self.relogio = relogio
        self.etapas: list[dict] = []
        self.estado = "novo"
        self.eventos: list[dict] = []

    # ponto de cancelamento: chamado entre etapas e entre itens
    def checar(self, onde: str):
        self.eventos.append({"checagem": onde})
        if self._cancelar():
            raise Cancelado(onde)

    def rodar(self) -> dict:
        self.estado = "rodando"
        etapa_atual = None
        try:
            for nome in ETAPAS:
                etapa_atual = nome
                self.checar(f"antes de {nome}")
                t0 = self.relogio()
                reg = {"etapa": nome, "titulo": NOMES[nome]}
                parar = getattr(self, "_" + nome)(reg)
                reg["segundos"] = round(self.relogio() - t0, 3)
                self.etapas.append(reg)
                if parar:
                    self.estado = "incompleto"
                    break
            else:
                self.estado = "concluido"
        except Cancelado as c:
            self._voltar("cancelado", etapa_atual, f"cancelado pela pessoa ({c})")
        except Exception as e:  # noqa: BLE001 - qualquer falha volta tudo
            self._voltar("falhou", etapa_atual, f"{type(e).__name__}: {e}")
        return self.relatorio()

    def _voltar(self, estado, etapa, motivo):
        self.puppet, self.ext = copy.deepcopy(self.original[0]), self.original[1]
        self.estado = estado
        self.parou = {"etapa": etapa, "motivo": motivo}

    # etapa 1
    def _estrutura(self, reg) -> bool:
        antes = h3.validar(self.puppet, self.texturas)
        reg["achados"] = [_curto(p) for p in antes]
        aplicadas = []
        for _ in range(50):
            self.checar("estrutura: correções")
            r = h5.sugerir(self.puppet, self.texturas)
            alta = [s for s in r["sugestoes"] if s["confianca"] == h5.ALTA
                    and s["problema"]["codigo"] in CODIGOS_ESTRUTURA]
            if not alta:
                break
            self.puppet, _ = h5.aplicar(self.puppet, alta[0])
            aplicadas.append(alta[0]["titulo"])
        reg["mudou"] = aplicadas
        resto = [p for p in h3.validar(self.puppet, self.texturas) if p["gravidade"] == h3.ERRO]
        reg["para_a_pessoa"] = [_curto(p) for p in resto]
        if resto:
            reg["aviso"] = "a estrutura ainda tem erros que precisam de uma escolha sua; o resto do assistente espera"
        return bool(resto)

    # etapa 2
    def _parametros(self, reg) -> bool:
        cam = camadas(self.puppet)
        params = parametros(self.puppet)
        plano = h2.planejar(cam, params, self.ext)
        criar = [ln for ln in plano["linhas"] if ln["acao"] == "criar"]
        escolhidos = self.respostas.get("parametros")
        escolhidos = {ln["id_linha"] for ln in criar} if escolhidos is None else set(escolhidos)
        reg["previa"] = [{"linha": ln["id_linha"], "ids": ln["ids"], "nome": ln["parametro_novo"]["nome"],
                          "camadas": ln["camadas"]} for ln in criar]
        reg["confirmar"] = plano["confirmar"]
        self.checar("parâmetros: antes de aplicar")
        novos, ext = h2.aplicar(plano, params, self.ext, escolhidos)
        # traduz os novos para o arquivo: uuid inteiro livre; a EXT passa a usar esse uuid
        ligs, _ = h1.ler_ext(ext)
        existentes = {p["uuid"] for p in params}
        criados = []
        for n in novos:
            if n["uuid"] in existentes:
                continue
            self.checar("parâmetros: criando")
            u = _uuid_livre(self.puppet)
            self.puppet.setdefault("param", []).append(para_puppet(n, u))
            ligs[u] = ligs.pop(n["uuid"])
            criados.append(n["nome"])
        self.ext = h1.gravar_ext({str(k): v for k, v in ligs.items()}) if ligs else self.ext
        reg["mudou"] = [f"criado o parâmetro '{n}'" for n in criados]
        reg["para_a_pessoa"] = ([f"camada '{c['camada']}' não foi reconhecida com "
                                 "segurança: confirme o papel dela" for c in plano["confirmar"]] +
                                ([f"revisar as chaves iniciais dos {len(criados)} parâmetro(s) novo(s): "
                                  + ", ".join(criados)] if criados else []))
        return False

    # etapa 3
    def _distorcao(self, reg) -> bool:
        self.checar("distorção")
        self.distorcoes = h4.varrer(self.puppet)
        reg["achados"] = [_curto(p) for p in self.distorcoes]
        return False

    # etapa 4
    def _correcoes(self, reg) -> bool:
        marcadas = set(self.respostas.get("correcoes") or [])
        feitas, oferecidas = [], []
        for _ in range(50):
            self.checar("correções")
            r = h5.sugerir(self.puppet, self.texturas)
            pode = [s for s in r["sugestoes"] if s["confianca"] == h5.ALTA or s["titulo"] in marcadas]
            pode = [s for s in pode if s["titulo"] not in feitas]
            if not pode:
                oferecidas = r["sugestoes"]
                sem = r["sem_sugestao"]
                break
            self.puppet, _ = h5.aplicar(self.puppet, pode[0])
            feitas.append(pode[0]["titulo"])
        else:
            sem = []
        reg["mudou"] = feitas
        reg["para_a_pessoa"] = ([f"{s['titulo']} (confiança {s['confianca']}: {s['motivo_confianca']})"
                                 for s in oferecidas if s["titulo"] not in feitas] +
                                [f"{x['problema']['codigo']} em {x['problema']['onde']}: {x['motivo']}" for x in sem])
        return False

    # etapa 5
    def _relatorio(self, reg) -> bool:
        reg["depois"] = h3.resumo(h5.medir(self.puppet, self.texturas))
        return False

    # ----------------------------------------------------------- saída
    def acao(self) -> dict:
        """a ação única do histórico (desfazer = voltar ao 'antes')."""
        return {"nome": "Assistente", "antes": self.original,
                "depois": (copy.deepcopy(self.puppet), self.ext)}

    def relatorio(self) -> dict:
        mudou = [m for e in self.etapas for m in e.get("mudou", [])]
        rel = {"estado": self.estado, "etapas": self.etapas, "mudou": mudou,
               "para_a_pessoa": [x for e in self.etapas for x in e.get("para_a_pessoa", [])],
               "segundos": round(sum(e.get("segundos", 0) for e in self.etapas), 3)}
        if self.estado in ("cancelado", "falhou"):
            rel["parou"] = self.parou
            rel["mudou"] = []
        rel["texto"] = texto(rel)
        return rel


def _curto(p: dict) -> dict:
    return {"codigo": p["codigo"], "gravidade": p["gravidade"], "onde": p["onde"], "msg": p["msg"]}


def texto(rel: dict) -> str:
    linhas = ["# Relatório do assistente", ""]
    if rel["estado"] == "cancelado":
        linhas += [f"Cancelado em \"{NOMES.get(rel['parou']['etapa'], rel['parou']['etapa'])}\". "
                   "Nada foi mudado no modelo.", ""]
    elif rel["estado"] == "falhou":
        linhas += [f"Deu um erro em \"{NOMES.get(rel['parou']['etapa'], rel['parou']['etapa'])}\" "
                   f"({rel['parou']['motivo']}). Nada foi mudado no modelo.", ""]
    elif rel["estado"] == "incompleto":
        linhas += ["Parei na estrutura: há erros que precisam de uma escolha sua (lista abaixo). "
                   "O que já foi corrigido fica; um desfazer volta tudo.", ""]
    else:
        linhas += ["Pronto. Tudo o que mudou volta com um desfazer só.", ""]
    for e in rel["etapas"]:
        linhas.append(f"## {e['titulo']} ({e.get('segundos', 0):.1f} s)")
        if e.get("achados") is not None:
            erros = sum(1 for a in e["achados"] if a["gravidade"] == h3.ERRO)
            linhas.append(f"- Achei {len(e['achados'])} problema(s), {erros} erro(s).")
        for m in e.get("mudou", []) if rel["estado"] not in ("cancelado", "falhou") else []:
            linhas.append(f"- Mudei: {m}")
        for p in e.get("para_a_pessoa", []):
            linhas.append(f"- Para você: {p}")
        if e.get("depois"):
            linhas.append(f"- No fim: {e['depois']['erros']} erro(s), {e['depois']['avisos']} aviso(s).")
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


def desfazer(acao: dict) -> tuple[dict, bytes | None]:
    return copy.deepcopy(acao["antes"][0]), acao["antes"][1]


# ------------------------------------------------------------------ offline

def _importados(arquivo: Path, so_topo: bool = False) -> set[str]:
    """nomes importados; so_topo=True ignora imports dentro de funções e classes (só rodam se a
    função for chamada)."""
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    if so_topo:
        nos, pilha = [], list(arvore.body)
        while pilha:
            n = pilha.pop()
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            nos.append(n)
            pilha.extend(ast.iter_child_nodes(n))
    else:
        nos = list(ast.walk(arvore))
    nomes = set()
    for no in nos:
        if isinstance(no, ast.Import):
            nomes |= {a.name for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes.add(no.module)
    return nomes


def modulos_usados() -> list[Path]:
    """os arquivos de tools/ que importar o assistente carrega (imports de topo, direta ou
    indiretamente; lido do código, não do que já está carregado no processo)."""
    pasta = ROOT / "tools"
    vistos, fila = set(), [Path(__file__).resolve()]
    while fila:
        f = fila.pop()
        if f in vistos:
            continue
        vistos.add(f)
        for n in _importados(f, so_topo=True):
            alvo = pasta / (n.split(".")[0] + ".py")
            if alvo.exists():
                fila.append(alvo.resolve())
    return sorted(vistos)


def imports_de_rede(arquivo: Path) -> list[str]:
    return sorted(n for n in _importados(arquivo, so_topo=True) if n.split(".")[0] in REDE)


def rede_no_processo() -> list[str]:
    """roda o fluxo num Python novo e lista os módulos de rede que ficaram carregados."""
    import subprocess
    codigo = ("import sys; sys.path.insert(0, sys.argv[1]); import h06_assistente as m; "
              "mod, tex = m.modelo_exemplo(); m.Assistente(mod, tex).rodar(); "
              "print(' '.join(sorted(x for x in sys.modules if x.split('.')[0] in m.REDE)))")
    r = subprocess.run([sys.executable, "-I", "-c", codigo, str(ROOT / "tools")],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        return [f"o processo falhou: {r.stderr.strip()[-300:]}"]
    return r.stdout.split()


# ------------------------------------------------------------------ conferência

def modelo_exemplo():
    """modelo da Q01 com uma ligação órfã (correção de confiança alta) e camadas com nomes de
    rosto, para o assistente ter o que fazer."""
    m, tex = q1.make_model("h06", 9, 0.4)
    nomes = {1000: "rosto", 1001: "tronco", 1002: "olho esq", 1003: "olho dir", 1004: "boca",
             1005: "franja", 1006: "sobrancelha esq"}
    for n, _ in h3._nos(m["nodes"]):
        if n.get("uuid") in nomes:
            n["name"] = nomes[n["uuid"]]
    m["param"][0]["bindings"].append({"node": 424242, "param_name": "transform.t.x", "values": [[0], [0], [0]],
                                      "isSet": [[True]] * 3, "interpolate_mode": "Linear"})
    return m, h3._texturas(len(tex))


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    m, tex = modelo_exemplo()
    original = json.dumps(m, sort_keys=True)
    a = Assistente(m, tex, relogio=_relogio_fixo())
    rel = a.rodar()
    if rel["estado"] != "concluido":
        erros.append(f"exemplo: estado {rel['estado']}")
    if json.dumps(m, sort_keys=True) != original:
        erros.append("o assistente mexeu no modelo de entrada")
    if not any("órfã" in x for x in rel["mudou"]):
        erros.append("exemplo: não apagou a ligação órfã (confiança alta)")
    if not any("criado o parâmetro" in x for x in rel["mudou"]):
        erros.append("exemplo: não criou parâmetros")
    if rel["etapas"][-1]["depois"]["erros"]:
        erros.append(f"exemplo: terminou com erros {rel['etapas'][-1]['depois']}")
    if [p for p in h3.validar(a.puppet, tex) if p["gravidade"] == h3.ERRO]:
        erros.append("exemplo: o modelo final não passa na H03")
    antes, ext = desfazer(a.acao())
    if json.dumps(antes, sort_keys=True) != original or ext is not None:
        erros.append("desfazer o assistente não volta ao original")
    # rodar de novo no resultado não cria nada (idempotente)
    b = Assistente(a.puppet, tex, a.ext)
    rel2 = b.rodar()
    if any("criado" in x for x in rel2["mudou"]):
        erros.append(f"segunda passada criou de novo: {rel2['mudou']}")
    # cancelar em cada ponto de checagem: modelo intacto e relatório diz onde
    n_checagens = len(a.eventos)
    for k in range(n_checagens):
        cont = {"n": 0}

        def cancelar(k=k, cont=cont):
            cont["n"] += 1
            return cont["n"] > k
        c = Assistente(m, tex, respostas=None, cancelar=cancelar)
        r = c.rodar()
        if r["estado"] != "cancelado" or json.dumps(c.puppet, sort_keys=True) != original or c.ext is not None:
            erros.append(f"cancelar na checagem {k} deixou o modelo mudado ou estado {r['estado']}")
            break
        if r["mudou"] or "Nada foi mudado" not in r["texto"]:
            erros.append(f"cancelar na checagem {k}: relatório diz que mudou")
            break
    # falha no meio: volta tudo
    class Quebra(Assistente):
        def _distorcao(self, reg):
            raise RuntimeError("teste")
    r = Quebra(m, tex).rodar()
    if r["estado"] != "falhou" or r["parou"]["etapa"] != "distorcao" or r["mudou"]:
        erros.append(f"falha na distorção: {r['estado']} {r.get('parou')}")
    # estrutura que precisa da pessoa: para na etapa 1
    m2, t2 = h3._modelo()
    h3.mutacoes()[0][2](m2, t2)  # uuid repetido: sem correção automática
    r = Assistente(m2, t2).rodar()
    if r["estado"] != "incompleto" or len(r["etapas"]) != 1:
        erros.append(f"uuid repetido deveria parar na estrutura: {r['estado']}, {len(r['etapas'])} etapas")
    # offline: nenhum módulo usado importa rede
    for f in modulos_usados():
        rede = imports_de_rede(f)
        if rede:
            erros.append(f"{f.name} importa rede: {rede}")
    rede = rede_no_processo()
    if rede:
        erros.append(f"rodar o assistente carregou rede: {rede}")
    return erros


def _relogio_fixo():
    t = {"v": 0.0}

    def r():
        t["v"] += 0.5
        return t["v"]
    return r


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args:
        for a in args:
            dados = Path(a).read_bytes()
            puppet, _ = q1.unpack_model(dados)
            rel = Assistente(puppet, h3.ii.inspect(dados)["texture_slots"]).rodar()
            print(rel["texto"].encode("ascii", "backslashreplace").decode("ascii"))
        return 0
    erros = conferir()
    print(json.dumps({"h06": "ok" if not erros else "falhou", "modulos": len(modulos_usados()), "erros": erros},
                     ensure_ascii=True))  # o console do Windows não é UTF-8
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
