#!/usr/bin/env python3
"""P15: teste de 1 hora do avatar no OBS com fundo transparente (Spout2). Só biblioteca padrão.

Dê dois cliques em testar.py. Antes, instale:
  - o OBS Studio (obsproject.com);
  - o plug-in Spout2 do OBS, da Off World Live (github.com/Off-World-Live/obs-spout2-plugin,
    grátis), e reabra o OBS.

O que ele faz:
1. Uns 2 minutos sozinho: confere se a placa de vídeo faz o envio direto pela GPU e manda uma
   imagem de teste com transparência para um receptor próprio, pela GPU e pela CPU.
2. Abre o editor com um boneco e manda o avatar para o OBS por 55 minutos, com nome
   "InochiVTuber". Você coloca no OBS e deixa gravando (não precisa transmitir ao vivo).
   No meio ele pede para trocar de janela, minimiza o editor sozinho por 5 minutos e no fim pede
   para trocar o modo de composição do OBS duas vezes.
3. Faz 5 perguntas curtas sobre o que você viu.

No fim grava resultado-obs.json nesta pasta (e copia para a área de transferência). Cole no chat.

O que ele guarda: nome da placa de vídeo, versão do Windows, tempos e buracos entre quadros e as
suas respostas. Não guarda imagem, nome do PC nem do usuário, e não manda nada pela internet.

Opções para teste automático (não precisa usar): --escala (encurta os tempos), --sem-pausas
(não espera Enter e responde "nao_sei"), --mesa (OpenGL por software, só no CI), --modelo, --saida.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
VERSAO = 1
NOME = "InochiVTuber"

# roteiro da sessão no editor, em segundos (antes da --escala)
FASES = [("obs", 1500, None),
         ("minimizada", 300, "minimizar"),
         ("restaurada", 1500, "restaurar")]
AVISOS = [  # (segundo da sessão, texto)
    (600, "Agora, por uns 2 minutos: clique em outras janelas, abra o navegador, volte ao OBS. "
          "Se tiver dois monitores, arraste o OBS para o outro e volte. Continue olhando o avatar no OBS."),
    (1500, "Em instantes o editor vai se MINIMIZAR sozinho por 5 minutos. Não mexa nele. "
           "Fique de olho: o avatar no OBS tem que continuar se mexendo."),
    (1800, "O editor voltou. Pode continuar normalmente."),
    (3000, "Últimos minutos. No OBS: clique com o botão direito na fonte Spout2 > Propriedades > "
           "'Composite mode'. Troque para 'Default' e olhe as bordas e o cabelo por uns 20 s. "
           "Depois troque para 'Opaque' por 20 s. Depois volte para 'Premultiplied Alpha'."),
]
PERGUNTAS = [
    ("transparencia_certa", "No modo 'Premultiplied Alpha', o avatar apareceu SEM caixa preta e sem borda escura, "
                            "por cima do que estava atrás? (s/n)"),
    ("default_escureceu", "No modo 'Default', as bordas ou partes finas ficaram mais ESCURAS que no "
                          "'Premultiplied Alpha'? (s/n/nao_vi)"),
    ("opaque_fundo_preto", "No modo 'Opaque', apareceu um fundo PRETO em volta do avatar? (s/n/nao_vi)"),
    ("congelou", "Em algum momento o avatar TRAVOU ou sumiu no OBS (inclusive com o editor minimizado)? (s/n)"),
    ("obs_quadros_perdidos", "No OBS, menu Exibir (Docks) > Estatísticas: quanto aparece em 'Quadros perdidos devido a "
                             "atraso na renderização'? (número, ou Enter para pular)"),
]


def esperar_enter(msg: str, sem_pausas: bool) -> None:
    print(msg, flush=True)
    if not sem_pausas:
        input("Aperte Enter quando estiver pronto... ")


def info_gpu(p15: Path, env: dict) -> dict:
    r = subprocess.run([str(p15 / "p15_enviar.exe"), "--info"], cwd=p15, capture_output=True, text=True, env=env, timeout=60)
    try:
        j = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError:
        return {"rc": r.returncode, "erro": (r.stdout + r.stderr)[-500:]}
    return {k: j.get(k) for k in ("gl_renderer", "gl_versao", "adaptador_dx11", "interop_gldx_disponivel", "versao_sdk")}


def rapidos(p15: Path, escala: float) -> dict:
    import p15_obs
    todos = p15_obs.cenarios(600)
    out = {}
    with tempfile.TemporaryDirectory() as td:
        for nome in ("basico", "cpu_forcado", "hd_1080p"):
            c = p15_obs.rodar_cenario(p15, nome, todos[nome], Path(td))
            c["avaliacao"] = p15_obs.avaliar(nome, c)
            out[nome] = p15_obs.resumir({"cenarios": {nome: c}})["cenarios"][nome]
            print(f"  {nome}: {'ok' if c['avaliacao']['aprovado'] else 'com diferenças (anotado)'}", flush=True)
    return out


def roteiro(modelo: Path, dll: Path, escala: float) -> list[dict]:
    p = [{"acao": "abrir", "arquivo": str(modelo)}, {"acao": "esperar", "quadros": 60},
         {"acao": "spout", "dll": str(dll), "nome": NOME, "largura": 1280, "altura": 720},
         {"acao": "spout_estado"}]
    for nome, seg, janela in FASES:
        if janela:
            p.append({"acao": "janela", "estado": janela})
        p += [{"acao": "spout_fase", "nome": nome}, {"acao": "esperar_s", "segundos": max(2.0, seg * escala)}]
    p.append({"acao": "spout_fim"})
    return p


def sessao(app: Path, p15: Path, modelo: Path, escala: float, env: dict) -> dict:
    total = sum(s for _, s, _ in FASES) * escala
    with tempfile.TemporaryDirectory(prefix="ivt-p15-") as td:
        work = Path(td)
        config, rel_ed, rot = work / "config", work / "automacao.json", work / "roteiro.json"
        config.mkdir()
        (config / "settings.json").write_text(json.dumps({"hasDoneQuickSetup": True, "KeepLayerFolder": "Ask"}), encoding="utf-8")
        rot.write_text(json.dumps({"saida": str(rel_ed), "passos": roteiro(modelo, p15 / "ivt_spout.dll", escala)}), encoding="utf-8")
        rx_json = work / "receptor.json"
        rx = subprocess.Popen([str(p15 / "p15_receber.exe"), "--nome", NOME, "--livre", "--segundos", str(total + 60),
                               "--saida", str(rx_json)], cwd=p15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        envx = dict(env, INOCHI_CONFIG_PATH=str(config), IVT_AUTOMACAO=str(rot))
        t0 = time.monotonic()
        ed = subprocess.Popen([str(app / "inochi-creator-automacao.exe")], cwd=app, env=envx,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        avisos = sorted((t * escala, txt) for t, txt in AVISOS)
        while ed.poll() is None and time.monotonic() - t0 < total + 600:
            while avisos and time.monotonic() - t0 >= avisos[0][0]:
                print("\n>>> " + avisos.pop(0)[1], flush=True)
            time.sleep(0.5)
        if ed.poll() is None:
            ed.kill()
        try:
            rx.wait(timeout=total + 90 - (time.monotonic() - t0) if total + 90 > time.monotonic() - t0 else 5)
        except subprocess.TimeoutExpired:
            rx.kill()
        passos = json.loads(rel_ed.read_text(encoding="utf-8")).get("passos", []) if rel_ed.is_file() else []
        rx_r = json.loads(rx_json.read_text(encoding="utf-8")) if rx_json.is_file() else {}
    fim = [p for p in passos if p.get("acao") == "spout_fim"]
    est = [p for p in passos if p.get("acao") == "spout_estado"]
    return {"editor_rc": ed.returncode, "minutos": round((time.monotonic() - t0) / 60, 1),
            "passos_com_falha": [p.get("acao") for p in passos if not p.get("ok")],
            "spout": fim[0].get("spout") if fim else None, "quadros": fim[0].get("quadros") if fim else None,
            "falhas_envio": fim[0].get("falhas") if fim else None, "fases": fim[0].get("fases") if fim else None,
            "ms_desenho": fim[0].get("ms_desenho") if fim else None, "ms_envio": fim[0].get("ms_envio") if fim else None,
            "estado_opengl_intacto": est[0].get("ok") if est else None,
            "receptor": {k: rx_r.get(k) for k in ("quadros_novos", "fps_recebido", "maior_intervalo_ms", "desconexoes",
                                                  "atualizacoes_de_remetente", "buracos_acima_de_100ms", "tamanhos")}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P15: avatar no OBS por 1 hora")
    ap.add_argument("--escala", type=float, default=1.0)
    ap.add_argument("--sem-pausas", action="store_true")
    ap.add_argument("--mesa", action="store_true")
    ap.add_argument("--modelo", default=str(HERE / "modelos" / "anime-150.inx"))
    ap.add_argument("--saida", default=str(HERE / "resultado-obs.json"))
    a = ap.parse_args(argv)
    if platform.system() != "Windows":
        print("Este teste só funciona no Windows (o Spout2 só existe lá).")
        return 2
    env = dict(os.environ)
    if a.mesa:
        env["GALLIUM_DRIVER"] = "llvmpipe"
    p15, app = HERE / "p15", HERE / "programa"
    print("InochiVTuber - teste do avatar no OBS (P15)\n")
    rel: dict = {"versao": VERSAO, "etapa": "P15", "sistema": platform.system(), "versao_sistema": platform.version(),
                 "inicio": time.strftime("%Y-%m-%d %H:%M"), "escala": a.escala}
    print("Parte 1 de 3: conferência automática (uns 2 minutos). Não precisa fazer nada.", flush=True)
    rel["gpu"] = info_gpu(p15, env)
    print("  placa de vídeo:", rel["gpu"].get("adaptador_dx11"), flush=True)
    rel["rapidos"] = rapidos(p15, a.escala)
    esperar_enter("\nParte 2 de 3: sessão de 55 minutos com o OBS.\n"
                  " 1. Abra o OBS. Coloque qualquer coisa de fundo numa cena (um jogo, uma imagem, o navegador).\n"
                  " 2. Quando o editor abrir, no OBS: Fontes > + > 'Spout2 Capture'. Em 'Spout Senders' escolha\n"
                  "    'InochiVTuber' e em 'Composite mode' escolha 'Premultiplied Alpha'. OK.\n"
                  " 3. No OBS, clique em 'Iniciar gravação' e deixe gravando até o fim.\n"
                  " 4. Não feche o editor: ele fecha sozinho no fim. Siga os avisos que aparecerem aqui.",
                  a.sem_pausas)
    rel["sessao"] = sessao(app, p15, Path(a.modelo), a.escala, env)
    print("\nParte 3 de 3: pode parar a gravação do OBS. Responda:", flush=True)
    rel["respostas"] = {}
    for chave, texto in PERGUNTAS:
        resp = "nao_sei" if a.sem_pausas else input(texto + " ").strip().lower()
        rel["respostas"][chave] = resp[:40]
    if not a.sem_pausas:
        rel["respostas"]["versao_obs_e_plugin"] = input("Versão do OBS e do plug-in Spout2, se souber (Enter para pular): ").strip()[:80]
    rel["fim"] = time.strftime("%Y-%m-%d %H:%M")
    texto = json.dumps(rel, ensure_ascii=False, indent=1)
    Path(a.saida).write_text(texto, encoding="utf-8")
    copiado = False
    try:
        subprocess.run(["clip"], input=texto.encode("utf-16-le"), check=True, timeout=10)
        copiado = True
    except (OSError, subprocess.SubprocessError):
        pass
    print("\nPronto. Resultado em:", a.saida)
    print("Já está copiado: cole no chat (Ctrl+V)." if copiado else "Abra o arquivo e cole o conteúdo no chat.")
    if not a.sem_pausas:
        input("\nAperte Enter para fechar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
