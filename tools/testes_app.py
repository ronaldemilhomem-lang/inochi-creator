#!/usr/bin/env python3
"""Programa de testes do dono: uma janela que conduz a conferência automática, o teste do editor, o
desempenho (P19) e as 24 horas (Q13) e junta tudo num arquivo só. Vai no pacote como
arquivos/testes.pyw (tools/testes_dono.py monta a pasta).

Os testes são os mesmos do CI, rodados por dentro: a janela mostra o que eles escrevem e responde
quando eles perguntam. O que já foi feito fica em resultados/, então dá para fechar e continuar.

    testes.pyw --ensaio [--modelo-oficial X.inx ...]   só no CI: roda tudo encurtado, com o Mesa,
                                                       e sai com 0 se cada parte terminou
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import base64
import codecs
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import zlib

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
RESULTADOS = RAIZ / "resultados"
FINAL = "RESULTADO-PARA-MANDAR.json"
EDITOR = AQUI / "1-editor"
RESPOSTAS = {"passou": "Passou", "falhou": "Falhou", "pulei": "Pulei"}
DUMP_MAX = 6 * 1024 * 1024
SITUACAO = {"nao": "Ainda não feito", "rodando": "Rodando agora", "terminou": "Terminou", "falhas": "Terminou, com falhas",
            "parou": "Parou antes do fim"}

FALTA_LIMPO = "Para liberar, marque a caixa no canto de baixo."


# ------------------------------------------------------------------ dados (sem janela)

def ler_json(p: Path) -> dict:
    try:
        r = json.loads(p.read_text(encoding="utf-8-sig"))
        return r if isinstance(r, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_json(p: Path, dados: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def sem_usuario(dados):
    """Tira o nome do usuário do Windows de qualquer caminho que tenha vindo nos resultados."""
    if isinstance(dados, dict):
        return {k: sem_usuario(v) for k, v in dados.items()}
    if isinstance(dados, list):
        return [sem_usuario(v) for v in dados]
    if isinstance(dados, str):
        return re.sub(r"(?i)([\\/]+users[\\/]+)[^\\/\"'<>|]+", r"\1*", dados)
    return dados


def guardar_anterior(pasta: Path, nomes: list[str]) -> None:
    """Repetir um teste não apaga o resultado anterior: ele ganha um número."""
    presentes = [pasta / n for n in nomes if (pasta / n).exists()]
    if not presentes:
        return
    n = 1
    while any(p.with_name(f"{p.stem}-{n}{p.suffix}").exists() for p in presentes):
        n += 1
    for p in presentes:
        p.rename(p.with_name(f"{p.stem}-{n}{p.suffix}"))


def situacao(teste: dict, estado: dict, pasta: Path, rodando: str | None) -> str:
    if rodando == teste["id"]:
        return "rodando"
    r = ler_json(pasta / teste["resultado"])
    if r:
        if r.get("parcial"):
            return "parou"
        return "falhas" if estado.get("testes", {}).get(teste["id"], {}).get("codigo") else "terminou"
    return "parou" if teste["id"] in estado.get("testes", {}) else "nao"


def juntar(pasta: Path, estado: dict, grupos: list, testes: list[dict], commit: str | None) -> dict:
    """O arquivo único que a pessoa manda de volta."""
    itens = [{"id": i["id"], "titulo": i["titulo"], **estado.get("itens", {}).get(i["id"], {"resposta": "sem_resposta"})}
             for g in grupos for i in g["itens"]]
    out = {"schema_version": 1, "commit": commit, "gravado": time.strftime("%Y-%m-%d %H:%M"),
           "editor": {"itens": itens, "observacao": estado.get("observacao", "")},
           "testes": {t["id"]: {"situacao": situacao(t, estado, pasta, None), **estado.get("testes", {}).get(t["id"], {}),
                                "resultado": ler_json(pasta / t["resultado"]) or None} for t in testes}}
    falha = pasta / "falha-q13.txt"
    if falha.is_file():
        out["falha_q13_txt"] = falha.read_text(encoding="utf-8", errors="replace")
    dump = pasta / "falha-q13.dmp"
    if dump.is_file():
        z = zlib.compress(dump.read_bytes(), 9)
        if len(z) <= DUMP_MAX:
            out["falha_q13_dmp_zlib_base64"] = base64.b64encode(z).decode("ascii")
        else:
            out["falha_q13_dmp"] = f"grande demais ({dump.stat().st_size} bytes): mandar o arquivo falha-q13.dmp separado"
    return sem_usuario(out)


def python_exe() -> str:
    """O testes.pyw roda no pythonw.exe, que não tem saída; os testes precisam do python.exe."""
    p = Path(sys.executable)
    irmao = p.with_name(p.name.lower().replace("pythonw", "python"))
    return str(irmao if os.path.lexists(irmao) else p)   # no Python da loja, os .exe são atalhos


class Execucao:
    """Um teste rodando por dentro da janela, com a saída lida em pedaços e as perguntas detectadas."""

    def __init__(self, comando: list[str], cwd: Path) -> None:
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        opcoes = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        self.proc = subprocess.Popen(comando, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, **opcoes)
        self.fila: queue.Queue[str] = queue.Queue()
        self.linha = ""              # o que veio depois da última quebra de linha
        self.ultimo = time.monotonic()
        self.leitor = threading.Thread(target=self._ler, daemon=True)
        self.leitor.start()

    def _ler(self) -> None:
        dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while True:
            pedaco = os.read(self.proc.stdout.fileno(), 4096)
            texto = dec.decode(pedaco, final=not pedaco)
            if texto:
                self.fila.put(texto.replace("\r\n", "\n").replace("\r", "\n"))
            if not pedaco:
                return

    def novidades(self) -> str:
        partes = []
        while True:
            try:
                partes.append(self.fila.get_nowait())
            except queue.Empty:
                break
        texto = "".join(partes)
        if texto:
            self.ultimo = time.monotonic()
            self.linha = (self.linha + texto).rsplit("\n", 1)[-1]
        return texto

    def pergunta(self) -> str:
        """Linha sem fim e parada há um tempo: o teste está esperando uma resposta."""
        parado = time.monotonic() - self.ultimo > 0.6
        return self.linha.strip() if parado and self.linha.strip() and self.proc.poll() is None else ""

    def responder(self, texto: str) -> None:
        self.linha = ""
        try:
            self.proc.stdin.write((texto + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError:
            pass   # o teste acabou de fechar

    def fim(self) -> int | None:
        rc = self.proc.poll()
        return rc if rc is not None and not self.leitor.is_alive() and self.fila.empty() else None

    def parar(self) -> None:
        if self.proc.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        else:
            import signal
            os.killpg(self.proc.pid, signal.SIGKILL)
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=20)


def lista_testes(ensaio: bool, oficiais: list[Path]) -> list[dict]:
    py = python_exe()
    locais = [p for p in (AQUI / "modelos" / n for n in ("Aka.inx", "Midori.inx")) if p.is_file()]
    extra = [x for m in (oficiais or locais) for x in ("--modelo-oficial", str(m))]
    mesa = ["--mesa"] if ensaio else []
    p19, q13 = AQUI / "2-desempenho", AQUI / "3-24-horas"
    return [
        {"id": "conferencia", "menu": "1. Conferência automática", "titulo": "Conferência automática", "tempo": "uns 5 minutos",
         "resultado": "resultado-conferencia.json", "outros": [], "cwd": AQUI,
         "texto": ["O programa testa sozinho o desfazer, o salvar e a cópia automática.",
                   "O editor abre e fecha várias vezes. Não mexa no computador até terminar.",
                   "Na primeira vez ele baixa dois modelos de teste, então precisa de internet."],
         "comando": [py, str(AQUI / "conferencia" / "testes_conferencia.py"), "--programa", str(p19 / "programa"),
                     "--modelos", str(AQUI / "modelos"), "--projetos", str(RAIZ / "projetos-de-teste"),
                     "--saida", str(RESULTADOS / "resultado-conferencia.json"), *mesa,
                     *[x for m in oficiais for x in ("--modelo-oficial", str(m))]]},
        {"id": "p19", "menu": "3. Desempenho", "titulo": "Desempenho", "tempo": "uns 50 minutos",
         "resultado": "resultado-p19.json", "outros": [], "cwd": p19,
         "texto": ["Ligue o notebook na tomada. Feche os outros programas, inclusive o aplicativo Câmera.",
                   "Primeiro vem uma conferência curta, de 1 a 2 minutos. Fique na frente da câmera. Se algo estiver errado, o teste para e avisa.",
                   "Depois o editor abre e fecha sozinho várias vezes. Não use o computador nessa hora.",
                   "Por último vêm 3 partes de 11 minutos. Fique na frente da câmera e mexa a cabeça e as mãos de vez em quando.",
                   "Precisa de internet no começo. A câmera não é gravada."],
         "comando": [py, str(p19 / "medir.py"), "--saida", str(RESULTADOS / "resultado-p19.json"), *mesa, *extra,
                     *(["--somente-preflight", "--fonte", "sintetica"] if ensaio else [])]},
        {"id": "q13", "menu": "4. Ligado 24 horas", "titulo": "Ficar ligado 24 horas", "tempo": "24 horas",
         "resultado": "resultado-q13.json", "outros": ["amostras-q13.json", "falha-q13.txt", "falha-q13.dmp"], "cwd": q13,
         "texto": ["Deixe o notebook na tomada e com a tampa aberta. Ele não vai dormir enquanto o teste roda.",
                   "O editor mexe o modelo sozinho. A cada hora a janela dele diminui e volta. Isso é normal.",
                   "Não feche o editor nem este programa. Pode usar o computador para coisas leves."],
         "comando": [py, str(q13 / "estressar.py"), "--saida", str(RESULTADOS / "resultado-q13.json"), *mesa, *extra,
                     *(["--horas", "0.05", "--bloco-s", "60", "--amostra-s", "2"] if ensaio else [])]},
    ]


def abrir_editor(arquivo: Path | None = None) -> subprocess.Popen:
    """O editor de teste usa uma configuração só dele: já em português, com cópia automática a cada minuto."""
    cfg = RESULTADOS / "configuracao-do-editor"
    if not (cfg / "settings.json").is_file():
        gravar_json(cfg / "settings.json", {"hasDoneQuickSetup": True, "KeepLayerFolder": "Ask", "lang": "pt-BR",
                                            "AutosaveEnabled": True, "AutosaveInterval": 1})
    return subprocess.Popen([str(EDITOR / "inochi-creator.exe")] + ([str(arquivo)] if arquivo else []), cwd=EDITOR,
                            env=dict(os.environ, INOCHI_CONFIG_PATH=str(cfg)))


def mostrar_pasta(p: Path) -> None:
    if os.name != "nt":
        return
    if p.is_file():
        subprocess.Popen(f'explorer /select,"{p}"')
    else:
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(p)  # type: ignore[attr-defined]


# ------------------------------------------------------------------ janela

def janela(ensaio: bool, oficiais: list[Path]) -> int:
    import tkinter as tk
    from tkinter import messagebox, ttk

    FUNDO, LADO, TEXTO, FRACO, COR = "#ffffff", "#20242c", "#1d2129", "#5b6370", "#0b7a75"
    CORES = {"nao": FRACO, "rodando": "#9a5b00", "terminou": "#1b7a35", "falhas": "#b3261e", "parou": "#b3261e"}
    FONTE = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
    grupos = json.loads((AQUI / "itens.json").read_text(encoding="utf-8"))
    total = sum(len(g["itens"]) for g in grupos)
    pacote = ler_json(AQUI / "pacote.json")

    class Programa(tk.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.title("InochiVTuber - Testes")
            esc = self.winfo_fpixels("1i") / 96
            larg, alt = min(int(1060 * esc), self.winfo_screenwidth() - 40), min(int(720 * esc), self.winfo_screenheight() - 90)
            self.geometry(f"{larg}x{alt}+20+20")
            self.minsize(int(760 * esc), int(480 * esc))
            self.configure(bg=FUNDO)
            self.esc = esc
            self.testes = lista_testes(ensaio, oficiais)
            self.estado = ler_json(RESULTADOS / "estado.json")
            for k in ("itens", "testes"):
                self.estado.setdefault(k, {})
            self.exec: Execucao | None = None
            self.rodando: str | None = None
            self.editor: subprocess.Popen | None = None
            self.pedido = ""
            self.erros_ensaio: list[str] = []
            st = ttk.Style(self)
            st.theme_use("clam")
            st.configure(".", background=FUNDO, foreground=TEXTO, font=(FONTE, 10))
            st.configure("TButton", padding=(12, 6))
            st.configure("P.TButton", background=COR, foreground="white", font=(FONTE, 11, "bold"), padding=(18, 9))
            st.map("P.TButton", background=[("disabled", "#c9ced6"), ("active", "#096460")], foreground=[("disabled", "#747b87")])
            self.protocol("WM_DELETE_WINDOW", self.fechar)
            self._lado()
            self.miolo = tk.Frame(self, bg=FUNDO)
            self.miolo.pack(side="left", fill="both", expand=True)
            self.paginas = {t["id"]: self._pagina_teste(t) for t in self.testes}
            self.paginas["editor"] = self._pagina_editor()
            self.paginas["fim"] = self._pagina_fim()
            self.ir("conferencia")
            self.atualizar()
            self.after(150, self.passo)

        # ---------------- partes comuns
        def _lado(self) -> None:
            lado = tk.Frame(self, bg=LADO, width=int(250 * self.esc))
            lado.pack(side="left", fill="y")
            lado.pack_propagate(False)
            tk.Label(lado, text="InochiVTuber", bg=LADO, fg="white", font=(FONTE, 15, "bold"), anchor="w").pack(fill="x", padx=16, pady=(18, 0))
            tk.Label(lado, text="Testes no notebook", bg=LADO, fg="#b8bfca", font=(FONTE, 10), anchor="w").pack(fill="x", padx=16, pady=(0, 14))
            self.botoes: dict[str, tuple] = {}
            ordem = [(t["id"], t["menu"]) for t in self.testes]
            ordem.insert(1, ("editor", "2. Usar o editor"))
            ordem.append(("fim", "Mandar o resultado"))
            for chave, texto in ordem:
                q = tk.Frame(lado, bg=LADO, cursor="hand2")
                q.pack(fill="x", padx=8, pady=2)
                a = tk.Label(q, text=texto, bg=LADO, fg="white", font=(FONTE, 11), anchor="w")
                a.pack(fill="x", padx=10, pady=(7, 0))
                b = tk.Label(q, text="", bg=LADO, fg="#b8bfca", font=(FONTE, 9), anchor="w")
                b.pack(fill="x", padx=10, pady=(0, 7))
                for w in (q, a, b):
                    w.bind("<Button-1>", lambda _e, c=chave: self.ir(c))
                self.botoes[chave] = (q, a, b)
            self.limpo = tk.BooleanVar(value=bool(self.estado.get("limpo")))
            tk.Checkbutton(lado, text="O notebook já está limpo", variable=self.limpo, command=self._marcou_limpo, bg=LADO,
                           fg="white", selectcolor=LADO, activebackground=LADO, activeforeground="white", font=(FONTE, 10),
                           anchor="w", highlightthickness=0).pack(side="bottom", fill="x", padx=10, pady=(0, 16))
            tk.Label(lado, text="Só comece depois da limpeza. Marque aqui para liberar os testes:", bg=LADO, fg="#b8bfca",
                     font=(FONTE, 9), wraplength=int(220 * self.esc), justify="left", anchor="w").pack(side="bottom", fill="x", padx=16, pady=(0, 4))

        def _titulo(self, pai, titulo: str, sub: str) -> None:
            tk.Label(pai, text=titulo, bg=FUNDO, fg=TEXTO, font=(FONTE, 18, "bold"), anchor="w").pack(fill="x", padx=26, pady=(20, 0))
            tk.Label(pai, text=sub, bg=FUNDO, fg=FRACO, font=(FONTE, 10), anchor="w").pack(fill="x", padx=26, pady=(0, 8))

        def _paragrafo(self, pai, texto: str, cor=TEXTO, **k) -> tk.Label:
            w = tk.Label(pai, text=texto, bg=FUNDO, fg=cor, font=(FONTE, 10), justify="left", anchor="w")
            w.pack(fill="x", padx=26, pady=3, **k)
            w.bind("<Configure>", lambda e: w.configure(wraplength=max(200, e.width - 4)))
            return w

        def _pagina_teste(self, t: dict) -> tk.Frame:
            f = tk.Frame(self.miolo, bg=FUNDO)
            self._titulo(f, t["titulo"], f"Leva {t['tempo']}.")
            for linha in t["texto"]:
                self._paragrafo(f, "•  " + linha)
            barra = tk.Frame(f, bg=FUNDO)
            barra.pack(fill="x", padx=26, pady=10)
            f.barra = barra
            f.comecar = ttk.Button(barra, text="Começar", style="P.TButton", command=lambda: self.comecar(t))
            f.comecar.pack(side="left")
            f.parar = ttk.Button(barra, text="Parar", command=self.parar)
            f.sit = tk.Label(barra, text="", bg=FUNDO, font=(FONTE, 10, "bold"))
            f.sit.pack(side="left", padx=14)
            f.resp = tk.Frame(f, bg="#fff4d6", highlightbackground="#e5c265", highlightthickness=1)
            f.resp_texto = tk.Label(f.resp, text="", bg="#fff4d6", fg=TEXTO, font=(FONTE, 11, "bold"), justify="left", anchor="w",
                                    wraplength=int(640 * self.esc))
            f.resp_texto.pack(fill="x", padx=12, pady=(10, 4))
            linha = tk.Frame(f.resp, bg="#fff4d6")
            linha.pack(fill="x", padx=12, pady=(0, 10))
            f.campo = ttk.Entry(linha, font=(FONTE, 11), width=40)
            f.campo.bind("<Return>", lambda _e: self.responder())
            f.campo.pack(side="left", fill="x", expand=True, padx=(0, 10))
            ttk.Button(linha, text="Responder", style="P.TButton", command=self.responder).pack(side="right")
            caixa = tk.Frame(f, bg=FUNDO)
            caixa.pack(side="bottom", fill="both", expand=True, padx=26, pady=(4, 20))
            rol = ttk.Scrollbar(caixa)
            rol.pack(side="right", fill="y")
            f.log = tk.Text(caixa, height=6, wrap="word", state="disabled", bg="#f4f5f7", fg=TEXTO, relief="flat", padx=10, pady=8,
                            font=("Consolas" if os.name == "nt" else "DejaVu Sans Mono", 9), yscrollcommand=rol.set)
            f.log.pack(side="left", fill="both", expand=True)
            rol.configure(command=f.log.yview)
            return f

        def _pagina_editor(self) -> tk.Frame:
            f = tk.Frame(self.miolo, bg=FUNDO)
            self._titulo(f, "Usar o editor", "Leva uns 30 minutos. Abra o editor, faça cada item e marque o que aconteceu.")
            self._paragrafo(f, "Use os projetos da pasta de teste (aparecem depois da conferência automática) ou cópias dos seus. Nunca os originais.")
            barra = tk.Frame(f, bg=FUNDO)
            barra.pack(fill="x", padx=26, pady=8)
            f.abrir = ttk.Button(barra, text="Abrir o editor", style="P.TButton", command=self.abrir_editor)
            f.abrir.pack(side="left")
            ttk.Button(barra, text="Pasta dos projetos de teste",
                       command=lambda: mostrar_pasta(RAIZ / "projetos-de-teste")).pack(side="left", padx=10)
            f.sit = tk.Label(barra, text="", bg=FUNDO, fg=FRACO, font=(FONTE, 10, "bold"))
            f.sit.pack(side="left")
            caixa = tk.Frame(f, bg=FUNDO)
            caixa.pack(fill="both", expand=True, padx=(26, 8), pady=(0, 12))
            tela = tk.Canvas(caixa, bg=FUNDO, highlightthickness=0)
            rol = ttk.Scrollbar(caixa, command=tela.yview)
            rol.pack(side="right", fill="y")
            tela.pack(side="left", fill="both", expand=True)
            tela.configure(yscrollcommand=rol.set)
            dentro = tk.Frame(tela, bg=FUNDO)
            wid = tela.create_window(0, 0, window=dentro, anchor="nw")
            dentro.bind("<Configure>", lambda _e: tela.configure(scrollregion=tela.bbox("all")))
            tela.bind("<Configure>", lambda e: tela.itemconfigure(wid, width=e.width))
            self.bind_all("<MouseWheel>", lambda e: tela.yview_scroll(-1 if e.delta > 0 else 1, "units") if f.winfo_ismapped() else None)
            self.vars_itens: dict[str, tuple] = {}
            for g in grupos:
                tk.Label(dentro, text=g["grupo"], bg=FUNDO, fg=COR, font=(FONTE, 12, "bold"), anchor="w").pack(fill="x", pady=(12, 2))
                for i in g["itens"]:
                    self._item(dentro, i)
            self.obs = self._nota(dentro, "Algo mais? Escreva aqui (o editor fechou sozinho, ficou lento...)", self.estado.get("observacao", ""))
            return f

        def _nota(self, pai, rotulo: str, valor: str) -> tk.StringVar:
            v = tk.StringVar(value=valor)
            q = tk.Frame(pai, bg=FUNDO)
            q.pack(fill="x", pady=(4, 2), padx=(0, 12))
            tk.Label(q, text=rotulo, bg=FUNDO, fg=FRACO, font=(FONTE, 9), anchor="w").pack(fill="x")
            e = ttk.Entry(q, textvariable=v, font=(FONTE, 10))
            e.pack(fill="x")
            e.bind("<FocusOut>", lambda _e: self.guardar_itens())
            return v

        def _item(self, pai, i: dict) -> None:
            salvo = self.estado["itens"].get(i["id"], {})
            q = tk.Frame(pai, bg=FUNDO, highlightbackground="#d9dde3", highlightthickness=1)
            q.pack(fill="x", pady=4, padx=(0, 12))
            tk.Label(q, text=i["titulo"], bg=FUNDO, fg=TEXTO, font=(FONTE, 11, "bold"), anchor="w").pack(fill="x", padx=12, pady=(8, 0))
            d = tk.Label(q, text=i["como"], bg=FUNDO, fg=TEXTO, font=(FONTE, 10), justify="left", anchor="w")
            d.pack(fill="x", padx=12, pady=(2, 4))
            d.bind("<Configure>", lambda e: d.configure(wraplength=max(200, e.width - 4)))
            linha = tk.Frame(q, bg=FUNDO)
            linha.pack(fill="x", padx=8, pady=(0, 6))
            v = tk.StringVar(value=salvo.get("resposta", ""))
            caixa_nota = tk.Frame(q, bg=FUNDO)
            nota = self._nota(caixa_nota, "O que aconteceu?", salvo.get("nota", ""))

            def mudou() -> None:
                if v.get() == "falhou":
                    caixa_nota.pack(fill="x", padx=12, pady=(0, 8))
                else:
                    caixa_nota.pack_forget()
                self.guardar_itens()
            for chave, texto in RESPOSTAS.items():
                tk.Radiobutton(linha, text=texto, value=chave, variable=v, tristatevalue="-", command=mudou, bg=FUNDO, fg=TEXTO, activebackground=FUNDO,
                               font=(FONTE, 10), highlightthickness=0).pack(side="left", padx=(4, 12))
            self.vars_itens[i["id"]] = (v, nota)
            if v.get() == "falhou":
                caixa_nota.pack(fill="x", padx=12, pady=(0, 8))

        def _pagina_fim(self) -> tk.Frame:
            f = tk.Frame(self.miolo, bg=FUNDO)
            self._titulo(f, "Mandar o resultado", "É um arquivo só, com tudo o que você já fez.")
            f.lista = tk.Label(f, text="", bg=FUNDO, fg=TEXTO, font=(FONTE, 11), justify="left", anchor="w")
            f.lista.pack(fill="x", padx=26, pady=8)
            self._paragrafo(f, f"Mande o arquivo {FINAL} no chat. Não precisa esperar os quatro testes: pode mandar agora e mandar de novo depois.")
            ttk.Button(f, text="Mostrar o arquivo", style="P.TButton", command=self.mostrar_final).pack(anchor="w", padx=26, pady=10)
            f.aviso = self._paragrafo(f, "", cor=CORES["parou"])
            self._paragrafo(f, "O arquivo tem só números, as suas respostas e os erros. Não tem imagem da câmera. Se o editor cair, vai junto o registro técnico da queda, que pode ter nomes de pastas suas.", cor=FRACO)
            return f

        # ---------------- ações
        def ir(self, chave: str) -> None:
            for p in self.paginas.values():
                p.pack_forget()
            self.paginas[chave].pack(fill="both", expand=True)
            self.atual = chave
            for k, (q, a, b) in self.botoes.items():
                cor = "#38404d" if k == chave else LADO
                for w in (q, a, b):
                    w.configure(bg=cor)
            if chave == "fim":
                self.gravar_final()

        def _marcou_limpo(self) -> None:
            self.estado["limpo"] = self.limpo.get()
            self.salvar()
            self.atualizar()

        def salvar(self) -> bool:
            try:
                gravar_json(RESULTADOS / "estado.json", self.estado)
                return True
            except OSError as exc:
                messagebox.showerror("Testes", "Não consegui gravar na pasta dos testes. Extraia o zip inteiro para uma pasta "
                                     f"normal, como C:\\testes, e abra de novo.\n\n{exc}")
                return False

        def guardar_itens(self) -> None:
            for k, (v, nota) in self.vars_itens.items():
                if v.get():
                    r = {"resposta": v.get()}
                    if v.get() == "falhou":
                        r["nota"] = nota.get().strip()
                    self.estado["itens"][k] = r
            self.estado["observacao"] = self.obs.get().strip()
            self.salvar()
            self.atualizar()

        def editor_aberto(self) -> bool:
            return self.editor is not None and self.editor.poll() is None

        def abrir_editor(self) -> None:
            if not self.salvar():
                return
            try:
                self.editor = abrir_editor()
            except OSError as exc:
                messagebox.showerror("Testes", f"O editor não abriu.\n\n{exc}")

        def comecar(self, t: dict) -> None:
            if self.exec or not self.limpo.get():
                return
            if self.editor_aberto():
                messagebox.showinfo("Testes", "Feche o editor antes. Ele aberto atrapalha a medição.")
                return
            f = self.paginas[t["id"]]
            if not self.salvar():
                return
            guardar_anterior(RESULTADOS, [t["resultado"], *t["outros"]])
            f.log.configure(state="normal")
            f.log.delete("1.0", "end")
            f.log.configure(state="disabled")
            # os modelos podem ter baixado depois que a janela abriu
            self.testes = lista_testes(ensaio, oficiais)
            t = next(x for x in self.testes if x["id"] == t["id"])
            self.exec = Execucao(t["comando"], t["cwd"])
            self.rodando = t["id"]
            self.estado["testes"][t["id"]] = {"inicio": time.strftime("%Y-%m-%d %H:%M")}
            self.salvar()
            self.atualizar()

        def parar(self) -> None:
            if self.exec and messagebox.askyesno("Testes", "Parar este teste? O que já foi medido fica guardado."):
                self.estado["testes"][self.rodando]["parado_pela_pessoa"] = True
                self.exec.parar()

        def responder(self, texto: str | None = None) -> None:
            if not self.exec or not self.pedido:
                return
            f = self.paginas[self.rodando]
            r = f.campo.get().strip() if texto is None else texto
            self.escrever(f, r + "\n")
            self.exec.responder(r)
            self.pedido = ""
            f.campo.delete(0, "end")
            f.resp.pack_forget()

        def escrever(self, f, texto: str) -> None:
            no_fim = f.log.yview()[1] > 0.99
            f.log.configure(state="normal")
            f.log.insert("end", texto)
            linhas = int(f.log.index("end-1c").split(".")[0])
            if linhas > 4000:
                f.log.delete("1.0", f"{linhas - 3000}.0")
            f.log.configure(state="disabled")
            if no_fim:
                f.log.see("end")

        def passo(self) -> None:
            try:
                self._passo()
            finally:
                self.after(150, self.passo)

        def _passo(self) -> None:
            if not self.exec:
                return
            f = self.paginas[self.rodando]
            texto = self.exec.novidades()
            if texto:
                self.escrever(f, texto)
            p = self.exec.pergunta()
            if p and p != self.pedido:
                self.pedido = p
                if "Aperte Enter" in p:      # começar e fechar já têm botão na janela
                    self.responder("")
                elif ensaio:
                    self.responder("s")
                else:
                    f.resp_texto.configure(text=p)
                    f.campo.focus_set()
                    f.resp.pack(fill="x", padx=26, pady=(0, 6), after=f.barra)
                    self.bell()
            rc = self.exec.fim()
            if rc is not None:
                f.resp.pack_forget()
                self.pedido = ""
                self.estado["testes"][self.rodando].update(fim=time.strftime("%Y-%m-%d %H:%M"), codigo=rc)
                self.exec, self.rodando = None, None
                self.salvar()
                self.gravar_final()
                self.atualizar()
                self.bell()

        def gravar_final(self) -> None:
            try:
                gravar_json(RESULTADOS / FINAL, juntar(RESULTADOS, self.estado, grupos, self.testes, pacote.get("commit")))
            except OSError:
                pass   # salvar() já avisa quando a pasta não aceita gravação

        def mostrar_final(self) -> None:
            self.guardar_itens()
            self.gravar_final()
            mostrar_pasta(RESULTADOS / FINAL)

        def atualizar(self) -> None:
            linhas = []
            livre = self.limpo.get() and self.exec is None
            for t in self.testes:
                s = situacao(t, self.estado, RESULTADOS, self.rodando)
                f = self.paginas[t["id"]]
                f.sit.configure(text=SITUACAO[s] if self.limpo.get() or s != "nao" else FALTA_LIMPO, fg=CORES[s])
                f.comecar.configure(state="normal" if livre else "disabled", text="Começar" if s in ("nao", "rodando") else "Fazer de novo")
                if s == "rodando":
                    f.parar.pack(side="left", padx=(10, 0), after=f.comecar)
                else:
                    f.parar.pack_forget()
                self.botoes[t["id"]][2].configure(text=SITUACAO[s])
                linhas.append(f"{t['menu']}: {SITUACAO[s].lower()}")
            r = [self.estado["itens"].get(i["id"], {}).get("resposta") for g in grupos for i in g["itens"]]
            feitos, falhas = sum(bool(x) for x in r), r.count("falhou")
            resumo = f"{feitos} de {total} itens" + (f", {falhas} {'falhou' if falhas == 1 else 'falharam'}" if falhas else "")
            self.botoes["editor"][2].configure(text=resumo)
            self.paginas["editor"].sit.configure(text=resumo if self.limpo.get() else FALTA_LIMPO)
            self.paginas["editor"].abrir.configure(state="normal" if livre else "disabled")
            linhas.insert(1, f"2. Usar o editor: {resumo}")
            self.paginas["fim"].lista.configure(text="\n".join(linhas))
            dump = RESULTADOS / "falha-q13.dmp"
            grande = dump.is_file() and dump.stat().st_size > DUMP_MAX and "falha_q13_dmp" in ler_json(RESULTADOS / FINAL)
            self.paginas["fim"].aviso.configure(text="Mande também o arquivo falha-q13.dmp, que está na mesma pasta." if grande else "")

        def fechar(self) -> None:
            if self.exec:
                if not messagebox.askyesno("Testes", "Um teste está rodando. Fechar agora para o teste no meio. Fechar mesmo assim?"):
                    return
                self.exec.parar()
            self.guardar_itens()
            self.gravar_final()
            self.destroy()

        # ---------------- ensaio do CI
        def ensaiar(self) -> None:
            self.limpo.set(True)
            self._marcou_limpo()
            for v, _ in self.vars_itens.values():
                v.set("passou")
            self.guardar_itens()
            fila = [t["id"] for t in self.testes]

            def proximo() -> None:
                if self.exec:
                    self.after(500, proximo)
                    return
                if fila:
                    k = fila.pop(0)
                    self.ir(k)
                    self.comecar(next(t for t in self.testes if t["id"] == k))
                    self.after(500, proximo)
                    return
                for k in self.paginas:
                    self.ir(k)
                    self.update()
                for t in self.testes:
                    s = situacao(t, self.estado, RESULTADOS, None)
                    rc = self.estado["testes"].get(t["id"], {}).get("codigo")
                    # o ensaio da P19 para no diagnóstico curto, que por definição fica parcial
                    if rc != 0 or (s != "terminou" and t["id"] != "p19"):
                        self.erros_ensaio.append(f"{t['id']}: {s}, rc {rc}")
                        self.erros_ensaio.append(self.paginas[t["id"]].log.get("1.0", "end")[-3000:])
                self.fechar()

            def fechar_editor() -> None:
                """O botão "Abrir o editor" abriu mesmo, com a janela do editor e a configuração isolada?"""
                if not self.editor_aberto():
                    self.erros_ensaio.append(f"o editor não ficou aberto: {self.editor and self.editor.poll()}")
                else:
                    r = subprocess.run(["tasklist", "/v", "/fo", "csv", "/fi", f"PID eq {self.editor.pid}"], capture_output=True, check=False)
                    if b"InochiVTuber" not in r.stdout:
                        self.erros_ensaio.append(f"a janela do editor não apareceu: {r.stdout[-300:]!r}")
                    self.editor.kill()
                    self.editor.wait(timeout=20)
                proximo()
            if os.name == "nt":
                os.environ["GALLIUM_DRIVER"] = "llvmpipe"   # sem isso o Mesa do runner tenta a placa que não existe
                self.ir("editor")
                self.abrir_editor()
                self.after(25000, fechar_editor)
            else:
                self.after(500, proximo)

    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    app = Programa()
    if ensaio:
        app.ensaiar()
    app.mainloop()
    if ensaio:
        final = ler_json(RESULTADOS / FINAL)
        if any(i["resposta"] != "passou" for i in final.get("editor", {}).get("itens", [{"resposta": "nada"}])):
            app.erros_ensaio.append("itens do editor não chegaram ao resultado")
        gravar_json(RESULTADOS / "ensaio.json", {"erros": app.erros_ensaio})
        return 1 if app.erros_ensaio else 0
    return 0


def aviso(texto: str) -> None:
    """Sem o tkinter não há janela; o pythonw também não tem saída."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, texto, "InochiVTuber - Testes", 0x10)
    else:
        print(texto, file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ensaio", action="store_true", help="só no CI")
    ap.add_argument("--modelo-oficial", type=Path, action="append", default=[], help="só no CI: Aka/Midori locais")
    a = ap.parse_args(argv)
    if not str(AQUI).isascii():
        # o MediaPipe da P19 não abre arquivo em pasta com acento ("Área de Trabalho" do OneDrive, por exemplo)
        texto = "O caminho desta pasta tem acento, e um dos testes não funciona assim. Mova a pasta inteira para C:\\testes e abra de novo."
        if a.ensaio:
            print(texto)
        else:
            aviso(texto)
        return 3
    try:
        import tkinter  # noqa: F401
    except ImportError:
        aviso("O Python deste computador está sem o tkinter, que desenha a janela. Instale o Python 3 de python.org, "
              "com as opções padrão, e abra de novo.")
        return 2
    try:
        return janela(a.ensaio, [p.resolve() for p in a.modelo_oficial])
    except Exception:  # noqa: BLE001 - sem console, o erro só aparece se for mostrado
        import traceback
        texto = traceback.format_exc()
        if a.ensaio:
            gravar_json(RESULTADOS / "ensaio.json", {"erros": [texto]})
        else:
            aviso("O programa de testes parou com um erro. Mande um print desta janela.\n\n" + texto[-1500:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
