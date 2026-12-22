#!/usr/bin/env python3
"""Q17 (rascunho): instalador num Windows limpo — caminhos com acento, permissões e runtime.

Critério do plano: "Windows limpo, caminhos com acentos, permissões e runtime". A J06 já instala,
abre, atualiza e desinstala no runner. A Q17 tira as três ajudas que o runner dá e um PC comum não
tem:

1. **Runtime** (`dlls --staging`): toda DLL que os programas do pacote pedem, inclusive as de carga
   atrasada, tem de estar no próprio pacote ou ser do Windows limpo (lista `j06.SISTEMA` e
   `api-ms-win-*`). VCRUNTIME, MSVCP, libgcc e afins reprovam: num PC sem o Visual C++ instalado o
   programa nem abre.
2. **Pessoa comum** (`testar`, CI Windows): cria uma conta **sem administrador** com acento e espaço
   no nome (a pasta dela vira `C:\\Users\\Júlia Teste`), instala o Inno **como ela** na pasta padrão
   (`%LOCALAPPDATA%\\Programs`), abre a Aka como ela, e desinstala como ela.
3. **PATH limpo e módulos**: o editor roda só com as pastas do Windows no PATH (o runner tem Git,
   MSYS2, Strawberry...). Depois de abrir, lê os módulos que o processo carregou: todo módulo tem de
   vir da pasta instalada ou do Windows. O que vier de outro lugar é DLL que só existe no runner.
   As DLLs do Mesa (OpenGL por software, só porque o runner não tem placa de vídeo) são copiadas
   para a pasta durante o teste e apagadas antes de desinstalar.

    python tools/q17_windows_limpo.py                     # regras (todo CI)
    python tools/q17_windows_limpo.py dlls --staging ST --output r.json
    python tools/q17_windows_limpo.py testar --instalador inno.exe --staging ST --modelo Aka.inx --output r.json
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import j06_instalador as j6  # noqa: E402

USUARIO = "Júlia Teste"          # acento e espaço: a pasta do perfil herda os dois
SENHA = "Q17-senha-provisoria-9!"  # conta só do runner, apagada no fim
PASTA_MODELO = Path(r"C:\Users\Public\Documents\Q17 Modelos Ação")


# ------------------------------------------------------------------ 1. runtime

def importacoes(dados: bytes) -> list[str]:
    """importações normais (J06) + as de carga atrasada (diretório 13 do PE)."""
    nomes = list(j6.importacoes_pe(dados))
    pe = struct.unpack_from("<I", dados, 0x3C)[0]
    nsec = struct.unpack_from("<H", dados, pe + 6)[0]
    tam_opt = struct.unpack_from("<H", dados, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", dados, opt)[0]
    dd = opt + (112 if magic == 0x20B else 96)
    ndirs = struct.unpack_from("<I", dados, dd - 4)[0]
    if ndirs <= 13:
        return nomes
    rva = struct.unpack_from("<I", dados, dd + 13 * 8)[0]
    if not rva:
        return nomes
    secs = []
    for i in range(nsec):
        o = opt + tam_opt + 40 * i
        vsize, va, rsize, rptr = struct.unpack_from("<IIII", dados, o + 8)
        secs.append((va, max(vsize, rsize), rptr))

    def off(r):
        for va, tam, ptr in secs:
            if va <= r < va + tam:
                return r - va + ptr
        raise ValueError(f"RVA {r:#x} fora das seções")
    o = off(rva)
    while True:
        attrs, nome_rva = struct.unpack_from("<II", dados, o)
        if not nome_rva:
            break
        n = off(nome_rva)
        nomes.append(dados[n:dados.index(b"\0", n)].decode("ascii", "replace"))
        o += 32
    return nomes


def classificar(pacote: set[str], pedidas: dict[str, list[str]]) -> dict:
    """pedidas: {programa: [dll]} -> quem resolve cada dll; 'faltando' reprova."""
    do_pacote, do_windows, faltando = set(), set(), {}
    for prog, dlls in sorted(pedidas.items()):
        for d in dlls:
            low = d.lower()
            if low in pacote:
                do_pacote.add(low)
            elif low in j6.SISTEMA or low.startswith(("api-ms-win-", "ext-ms-win-")):
                do_windows.add(low)
            else:
                faltando.setdefault(low, []).append(prog)
    return {"do_pacote": sorted(do_pacote), "do_windows": sorted(do_windows), "faltando": faltando}


def dlls(staging: Path) -> dict:
    progs = [p for p in staging.rglob("*") if p.suffix.lower() in (".exe", ".dll")]
    pacote = {p.name.lower() for p in progs}
    pedidas = {p.relative_to(staging).as_posix(): importacoes(p.read_bytes()) for p in progs}
    # cada pasta do pacote é um lugar à parte: o FFmpeg não acha as DLLs do editor e vice-versa
    rel = {"programas": len(progs)}
    erros = []
    for pasta in sorted({p.parent for p in progs}):
        nomes = {p.name.lower() for p in progs if p.parent == pasta}
        aqui = {k: v for k, v in pedidas.items() if (staging / k).parent == pasta}
        c = classificar(nomes, aqui)
        rel[pasta.relative_to(staging).as_posix() or "."] = c
        erros += [f"{d} (pedida por {', '.join(q)}) não vem no pacote nem no Windows limpo"
                  for d, q in c["faltando"].items()]
    rel["erros"] = erros
    return rel


# ------------------------------------------------------------------ 2 e 3. pessoa comum, PATH limpo

def _ps(script: str, timeout=600) -> subprocess.CompletedProcess:
    """PowerShell com o script em UTF-16 (o acento do nome não passa pela página de código)."""
    cod = base64.b64encode(("$ErrorActionPreference='Stop'\n" + script).encode("utf-16-le")).decode()
    # Windows PowerShell 5.1 (contas locais); sem o PSModulePath herdado do pwsh do CI, que o impede de
    # carregar os próprios módulos (ConvertTo-SecureString, New-LocalUser)
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    # saída em arquivo, não em pipe: o processo aberto como a conta de teste herda a saída do
    # PowerShell, e com pipe o run() esperaria o editor fechar para ver o fim da saída
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", cod], stdin=subprocess.DEVNULL,
                           stdout=out, stderr=err, env=env, timeout=timeout)
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(r.args, r.returncode, out.read().decode("utf-8", "replace"),
                                           err.read().decode("utf-8", "replace"))


def _cred() -> str:
    return (f"$pw = ConvertTo-SecureString '{SENHA}' -AsPlainText -Force\n"
            f"$cred = New-Object System.Management.Automation.PSCredential('{USUARIO}', $pw)\n")


def _como_ela(exe: str, args: str, esperar=True, limite=240) -> subprocess.CompletedProcess:
    """roda como a conta de teste; esperando, no máximo `limite` s (depois mata e diz 'preso')."""
    espera = (f"if (-not $p.WaitForExit({limite * 1000})) {{ Stop-Process -Id $p.Id -Force; 'preso' }}"
              "elseif ($p.ExitCode -ne $null) { $p.ExitCode } else { 'sem-codigo' }") if esperar else "$p.Id"
    _log(f"como {USUARIO}: {Path(exe).name} {args[:80]}")
    r = _ps(_cred() + f"$p = Start-Process -FilePath '{exe}' -ArgumentList '{args}' -Credential $cred "
                      f"-LoadUserProfile -WorkingDirectory 'C:\\Windows\\System32' -PassThru\n"
                      "$null = $p.Handle\n" + espera,   # sem pegar o Handle já, o ExitCode volta vazio
            timeout=limite + 60)
    _log(f"  -> {r.returncode} {r.stdout.strip()[-80:]} {r.stderr.strip()[-200:]}")
    return r


def _log(msg: str) -> None:
    print(f"[q17 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def _pid_editor() -> int | None:
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq inochi-creator.exe", "/FO", "CSV", "/NH"],
                       capture_output=True, text=True, errors="replace")
    for linha in r.stdout.splitlines():
        p = [x.strip('"') for x in linha.split('","')]
        if len(p) > 1 and p[0].lower() == "inochi-creator.exe":
            return int(p[1])
    return None


def _modulos(pid: int) -> list[str]:
    r = _ps(f"(Get-Process -Id {pid}).Modules | ForEach-Object {{ $_.FileName }}")
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


def _perfil() -> Path | None:
    r = _ps("(Get-CimInstance Win32_UserProfile | Where-Object { $_.LocalPath -like '*\\Júlia Teste*' })."
            "LocalPath")
    return Path(r.stdout.strip()) if r.stdout.strip() else None


def criar_conta() -> dict:
    """A conta comum de teste (só Usuários). Devolve conta_criada, administradora e erro."""
    r = _ps(f"$pw = ConvertTo-SecureString '{SENHA}' -AsPlainText -Force\n"
            f"New-LocalUser -Name '{USUARIO}' -Password $pw -PasswordNeverExpires | Out-Null\n"
            f"Add-LocalGroupMember -Group 'Users' -Member '{USUARIO}'\n"
            f"(Get-LocalGroupMember -Group 'Administrators' | Where-Object {{ $_.Name -like '*{USUARIO}' }}).Count")
    _log(f"conta criada: {r.returncode == 0} {r.stderr.strip()[-200:]}")
    out = {"conta_criada": r.returncode == 0, "administradora": r.stdout.strip() not in ("", "0")}
    if r.returncode:
        out["erro"] = f"criar conta: {r.stderr[-400:]}"
    return out


def apagar_conta() -> None:
    _ps(f"Get-CimInstance Win32_UserProfile | Where-Object {{ $_.LocalPath -like '*\\Júlia Teste*' }} | "
        f"Remove-CimInstance -ErrorAction SilentlyContinue\n"
        f"Remove-LocalUser -Name '{USUARIO}' -ErrorAction SilentlyContinue")


def instalar_como_ela(instalador: Path) -> tuple[float, str, list[str]]:
    """Instala no modo da pessoa comum; o instalador vai para a pasta pública (ela não lê o temp do runner)."""
    PASTA_MODELO.mkdir(parents=True, exist_ok=True)
    inst = PASTA_MODELO / instalador.name
    shutil.copy2(instalador, inst)
    t = time.perf_counter()
    r = _como_ela(str(inst), "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER")
    codigo = r.stdout.strip()[-20:]
    erros = [] if not r.returncode and r.stdout.strip().splitlines()[-1:] == ["0"] else \
        [f"instalar {instalador.name} como pessoa comum: {r.stdout.strip()[-200:]} {r.stderr[-300:]}"]
    return round(time.perf_counter() - t, 1), codigo, erros


def desinstalar_como_ela(destino: Path) -> float | None:
    unins = sorted(destino.glob("unins*.exe"))
    if not unins:
        return None
    t = time.perf_counter()
    _como_ela(str(unins[0]), "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART")
    # o desinstalador do Inno se copia para fora e apaga o unins000.exe por último
    fim = time.time() + 120
    while time.time() < fim and destino.exists() and any(p.name.lower().startswith("unins") for p in destino.iterdir()):
        time.sleep(0.5)
    time.sleep(1)
    return round(time.perf_counter() - t, 1)


def abrir_como_ela(destino: Path, staging: Path, copia: Path, cfg: Path | None, saida: Path, timeout=120.0,
                   settle=8.0, fechar_com_calma=False) -> dict:
    """Abre o editor instalado como a conta, com o PATH só do Windows e o Mesa só no teste. cfg=None:
    a configuração padrão dela (%APPDATA%). fechar_com_calma: fecha pela janela (WM_CLOSE), como a
    pessoa, para o editor gravar a configuração; só força se não fechar em 30 s."""
    import a06_open_models as opener
    mesa = Path(tempfile.mkdtemp(prefix="ivt-q17-mesa-"))
    opener.prepare_app(staging, mesa, True)
    postas = []
    for d in opener.MESA_DLLS:
        shutil.copy2(mesa / "app" / d, destino / d)
        postas.append(destino / d)
    exe = destino / "inochi-creator.exe"
    sr = os.environ.get("SystemRoot", r"C:\Windows")
    limpo = f"{sr}\\System32;{sr};{sr}\\System32\\Wbem"
    config = f'set "INOCHI_CONFIG_PATH={cfg}"&& ' if cfg else ""
    cmd = (f'/c set "PATH={limpo}"&& set "GALLIUM_DRIVER=llvmpipe"&& {config}'
           f'whoami > "{saida}" 2>&1 && "{exe}" "{copia}" >> "{saida}" 2>&1')
    antes = _pid_editor()
    _log(f"abrindo {copia.name} como ela, PATH limpo")
    t = time.perf_counter()
    _como_ela(f"{sr}\\System32\\cmd.exe", cmd.replace("'", "''"), esperar=False)
    rel: dict = {}
    pid, abriu, mods, titulos = None, None, [], []
    want = opener.expected_titles(copia)
    try:
        while time.perf_counter() - t < timeout:
            novo = _pid_editor()
            if pid and novo != pid:
                rel["editor_saiu_apos_s"] = round(time.perf_counter() - t, 2)
                break
            pid = novo if novo != antes else pid
            vistos = opener._window_titles(pid) if pid else []
            titulos += [x for x in vistos if x not in titulos]
            if pid and any(w in x for w in want for x in vistos):
                abriu = round(time.perf_counter() - t, 2)
                time.sleep(settle)
                mods = _modulos(pid)
                break
            time.sleep(0.25)
    finally:
        if pid:
            fechou = False
            if fechar_com_calma:
                subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True)
                fim = time.time() + 30
                while time.time() < fim and _pid_editor() == pid:
                    time.sleep(0.5)
                fechou = _pid_editor() != pid
                rel["fechou_pela_janela"] = fechou
            if not fechou:
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        time.sleep(2)
        for p in postas:
            p.unlink(missing_ok=True)
    rel.update(abriu_s=abriu, editor_pid_visto=bool(pid), titulos=titulos, modulos=mods)
    try:
        rel["editor_saida"] = saida.read_text(encoding="utf-8", errors="replace")[-600:]
    except OSError:
        rel["editor_saida"] = None
    _log(f"abriu: {abriu}; módulos: {len(mods)}")
    return rel


def testar(instalador: Path, staging: Path, modelo: Path, timeout=120.0, settle=8.0) -> dict:
    import a06_open_models as opener
    manifesto = json.loads((staging / "MANIFESTO.json").read_text(encoding="utf-8"))
    rel: dict = {"usuario": USUARIO}
    erros: list[str] = []
    c = criar_conta()
    rel.update(conta_criada=c["conta_criada"], administradora=c["administradora"])
    if "erro" in c:
        return {**rel, "erros": [c["erro"]], "resultado": "reprovado"}
    destino = None
    try:
        PASTA_MODELO.mkdir(parents=True, exist_ok=True)
        copia = PASTA_MODELO / modelo.name
        shutil.copy2(modelo, copia)
        rel["instalar_s"], rel["instalar_codigo"], e = instalar_como_ela(instalador)
        erros += e
        perfil = _perfil()
        rel["perfil"] = str(perfil) if perfil else None
        _log(f"perfil: {perfil}")
        destino = perfil / "AppData/Local/Programs" / j6.NOME if perfil else None
        if not destino or not destino.is_dir():
            raise RuntimeError(f"o instalador não criou a pasta padrão ({destino})")
        rel["pasta"] = str(destino)
        erros += [f"instalado: {e}" for e in j6.conferir_instalado(destino, manifesto)]
        # config como nos testes da A06 (sem a tela de primeira configuração, que segura o arquivo)
        cfg = PASTA_MODELO / "config"
        cfg.mkdir(exist_ok=True)
        (cfg / "settings.json").write_text(json.dumps(opener.SETTINGS), encoding="utf-8")
        a = abrir_como_ela(destino, staging, copia, cfg, PASTA_MODELO / "editor-saida.txt", timeout, settle)
        mods = a.pop("modulos")
        rel["abriu_aka_s"] = a.pop("abriu_s")
        rel.update(a)
        if rel["abriu_aka_s"] is None:
            erros.append(f"a Aka não abriu como pessoa comum com PATH limpo em {timeout:.0f} s")
        sr = os.environ.get("SystemRoot", r"C:\Windows")
        win = sr.lower()
        dentro = str(destino).lower()
        fora = sorted({m for m in mods if not m.lower().startswith((dentro, win))})
        rel["modulos"] = len(mods)
        rel["modulos_de_fora"] = fora
        if fora:
            erros.append(f"módulos carregados de fora do programa e do Windows: {fora}")
        rel["mesa_teste"] = sorted(m.rsplit("\\", 1)[-1] for m in mods
                                   if m.lower().startswith(dentro) and m.rsplit("\\", 1)[-1].lower() in
                                   {d.lower() for d in opener.MESA_DLLS})
        rel["desinstalar_s"] = desinstalar_como_ela(destino)
        fim = time.time() + 30
        while time.time() < fim and destino.exists() and any(destino.iterdir()):
            time.sleep(0.5)
        sobrou = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*")) if destino.exists() else []
        rel["sobrou"] = sobrou
        if sobrou:
            erros.append(f"depois de desinstalar sobrou {sobrou[:5]}")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        erros.append(str(e))
    finally:
        apagar_conta()
        shutil.rmtree(PASTA_MODELO, ignore_errors=True)
    if rel.get("administradora"):
        erros.append("a conta de teste ficou com administrador: o teste não vale")
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


# ------------------------------------------------------------------ regras (todo CI)

def conferir() -> list[str]:
    erros = []
    c = classificar({"sdl2.dll"}, {"inochi-creator.exe": ["SDL2.dll", "KERNEL32.dll", "api-ms-win-crt-heap-l1-1-0.dll",
                                                          "VCRUNTIME140.dll"]})
    if list(c["faltando"]) != ["vcruntime140.dll"]:
        erros.append(f"classificar: VCRUNTIME140 tinha de faltar, deu {c}")
    if any(x in j6.SISTEMA for x in ("vcruntime140.dll", "msvcp140.dll", "libgcc_s_seh-1.dll", "libstdc++-6.dll")):
        erros.append("j06.SISTEMA trata runtime de compilador como se viesse no Windows limpo")
    if not any(ord(ch) > 127 for ch in USUARIO) or " " not in USUARIO:
        erros.append("o nome da conta de teste tem de ter acento e espaço")
    if not any(ord(ch) > 127 for ch in str(PASTA_MODELO)):
        erros.append("a pasta do modelo tem de ter acento")
    return erros


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    d = sub.add_parser("dlls")
    d.add_argument("--staging", type=Path, required=True)
    d.add_argument("--output", type=Path, required=True)
    t = sub.add_parser("testar")
    t.add_argument("--instalador", type=Path, required=True)
    t.add_argument("--staging", type=Path, required=True)
    t.add_argument("--modelo", type=Path, required=True)
    t.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd in ("dlls", "testar"):
        rel = dlls(a.staging) if a.cmd == "dlls" else testar(a.instalador, a.staging, a.modelo.resolve())
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rel, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"erros": rel["erros"]}, ensure_ascii=True, indent=1))
        return 1 if rel["erros"] else 0
    erros = conferir()
    print(json.dumps({"q17": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=True, indent=1))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
