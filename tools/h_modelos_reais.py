#!/usr/bin/env python3
"""H03–H06 nos modelos reais (Aka e Midori, exemplos oficiais do Inochi2D na revisão fixada da A06).

Achado de 18/12: a H06 parava na Aka ("textura invalida/truncada") porque H04–H06 liam o arquivo com o
leitor do corpus sintético da Q01 (64 KB por textura); e a H03 dava 1 erro e 60 avisos que eram
falsos alarmes (zSort é alvo válido; UV um pouco fora é normal; dobra no cabelo desenha normal).

Confere, para cada arquivo: a H03 roda sem A01 e sem erro; a H04 e a H05 rodam; o assistente da H06
termina (concluído ou incompleto, nunca falhou). Mostra os códigos e o alcance das UVs.

Uso: python tools/h_modelos_reais.py Aka.inx Midori.inx
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys
import threading
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import h03_estrutura as h3  # noqa: E402
import h04_distorcao as h4  # noqa: E402
import h05_sugestoes as h5  # noqa: E402
import h06_assistente as h6  # noqa: E402


def _t(nome, f, tempos):
    t0 = time.perf_counter()
    print(f"  {nome}...", file=sys.stderr, flush=True)
    r = f()
    tempos[nome] = round(time.perf_counter() - t0, 2)
    print(f"  {nome}: {tempos[nome]} s", file=sys.stderr, flush=True)
    return r


def mostrar_onde_esta(cada: float) -> None:
    """Mostra a pilha do programa de tempos em tempos, para saber onde está quando demora.

    O faulthandler.dump_traceback_later lê as pilhas sem o GIL, com o programa andando, e derrubou
    o Python no CI (falha de segmentação, rodada 51206385689). Uma thread comum lê com o GIL.
    """
    principal = threading.main_thread().ident

    def vigiar() -> None:
        while True:
            time.sleep(cada)
            quadro = sys._current_frames().get(principal)
            if quadro is not None:
                print("  ainda rodando:\n" + "".join(traceback.format_stack(quadro)[-4:]), file=sys.stderr, flush=True)

    threading.Thread(target=vigiar, daemon=True).start()


def conferir(caminho: Path) -> dict:
    tempos: dict = {}
    print(caminho.name, file=sys.stderr, flush=True)
    dados = caminho.read_bytes()
    puppet, texturas = h3.ler_puppet(dados)
    partes = [n for n, _ in h3._nos(puppet["nodes"]) if isinstance(n.get("mesh"), dict)]
    tri = [len((n["mesh"].get("indices") or [])) // 3 for n in partes]
    print(f"  {len(partes)} malhas, {sum(tri)} triângulos (maior {max(tri, default=0)}), "
          f"{len(puppet.get('param') or [])} parâmetros", file=sys.stderr, flush=True)
    est = _t("H03", lambda: h3.validar_arquivo(dados), tempos)
    uvs = [x for n, _ in h3._nos(puppet["nodes"]) for x in ((n.get("mesh") or {}).get("uvs") or [])
           if isinstance(x, (int, float))]
    d = _t("H04", lambda: h4.varrer_arquivo(dados), tempos)
    s = _t("H05", lambda: h5.sugerir(puppet, texturas), tempos)
    a = _t("H06", lambda: h6.Assistente(puppet, texturas).rodar(), tempos)
    r = {"arquivo": caminho.name, "bytes": len(dados), "texturas": len(texturas),
         "maior_textura_bytes": max((t.get("bytes", 0) for t in texturas), default=0),
         "h03": dict(Counter(f"{p['codigo']} {p['gravidade']}" for p in est)),
         "uv": [round(min(uvs), 3), round(max(uvs), 3)] if uvs else None,
         "h04": dict(Counter(p["codigo"] for p in d)),
         "h04_quando": dict(Counter(f"{p['codigo']} " + ("combinacao" if p.get("combinacao") else
                                                         "entre_chaves" if p.get("entre_chaves") else "na_chave")
                                    for p in d if p["codigo"] in ("D01", "D02", "D03"))), "h05_sugestoes": len(s["sugestoes"]),
         "h06": a["estado"], "h06_parou": a.get("parou"), "segundos": tempos}
    r["erros"] = []
    if a["estado"] == "falhou":
        try:
            h6.h2.planejar(h6.camadas(puppet), h6.parametros(puppet), None)
        except Exception:  # noqa: BLE001 — só para mostrar onde
            r["pilha_parametros"] = traceback.format_exc().splitlines()[-12:]
    if any(p["codigo"] == "A01" for p in est):
        r["erros"].append("H03 não abriu o arquivo")
    if any(p["gravidade"] == h3.ERRO for p in est):
        r["erros"].append(f"H03 com erro num modelo que abre normal: {[p for p in est if p['gravidade'] == h3.ERRO][:3]}")
    if a["estado"] not in ("concluido", "incompleto"):
        r["erros"].append(f"H06 terminou em {a['estado']}: {a.get('parou')}")
    return r


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    mostrar_onde_esta(60)
    rels = [conferir(Path(a)) for a in args]
    print(json.dumps(rels, ensure_ascii=True, indent=1))
    return 1 if any(r["erros"] for r in rels) else 0


if __name__ == "__main__":
    raise SystemExit(main())
