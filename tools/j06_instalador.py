#!/usr/bin/env python3
"""J06 (rascunho): instalador offline para Windows — Inno Setup x NSIS.

Decisões que esta etapa segue:
- **E06:** comparar NSIS (preferência anterior) e Inno Setup. O instalador leva o FFmpeg aprovado
  (P20, LGPL, DLL separada com fonte, receita e aviso), os modelos de rastreio (MediaPipe, P11/P12),
  as DLLs e as licenças; OBS e celular ficam de fora. Aceite: Windows limpo, sem internet:
  instalar, abrir, atualizar e desinstalar **sem perder projetos**.
- **Sem administrador:** instala na pasta do usuário (`%LOCALAPPDATA%\\Programs\\InochiVTuber`) e
  registra a desinstalação em HKCU. O editor não grava na pasta do programa (A06).
- **A desinstalação só apaga o que o instalador pôs**, arquivo por arquivo, pela lista do
  MANIFESTO.json; pasta só sai se ficar vazia. Arquivo do usuário na pasta continua lá.

Subcomandos:
  montar   --staging S [--out-dir out] [--modelos M] [--ffmpeg F --ffmpeg-fonte T] --versao V
           junta programa, DLLs, modelos, FFmpeg e licenças em S, com MANIFESTO.json
  scripts  --staging S --saida D    gera D/InochiVTuber.iss e D/InochiVTuber.nsi
  compilar --staging S --saida D    gera e compila os dois (Windows; iscc e makensis)
  testar   --instalador X --tipo inno|nsis --staging S --fumaca editor|ffmpeg [--modelo A.inx]
           instala sem rede (firewall bloqueia o instalador e o programa), confere os hashes,
           roda a fumaça, reinstala por cima (atualizar), desinstala e confere o que sobrou
  (sem subcomando) regras: gera os scripts de um staging de exemplo e confere as invariantes
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402

LACUNAS = ROOT / "docs/j06/lacunas.json"
NOME = "InochiVTuber"
APP_ID = "{6F1C3A52-7E1B-4C1D-9B8E-1F0A2D5B7C31}"   # fixo: atualizar = mesmo AppId
CHAVE_DESINSTALAR = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\" + NOME
LICENCAS = {"LICENSE": "licencas/LICENSE.txt", "THIRD-PARTY-NOTICES.txt": "licencas/THIRD-PARTY-NOTICES.txt",
            "docs/licencas/sbom-windows-x64.spdx.json": "licencas/SBOM-windows-x64.spdx.json"}
# modelos de rastreio escolhidos (P11: rosto; P12: pose lite e full, mãos); o heavy fica de fora (49 ms)
MODELOS = {"docs/p11/candidatos.json": ("mediapipe_modelo", ["face_landmarker.task"]),
           "docs/p12/candidatos.json": ("mediapipe_modelos", ["pose_lite.task", "pose_full.task", "hand.task"])}
INSTALL_PARENT = "Instalação de Teste"
INSTALL_DIR = "Programas Áudio e Vídeo"
PROJETOS = "Projetos do Usuário"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ------------------------------------------------------------------ DLLs (PE)

# o que todo Windows 10/11 x64 limpo tem (sem redistribuível do Visual C++)
SISTEMA = {"kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "shell32.dll", "ole32.dll", "oleaut32.dll",
           "ws2_32.dll", "bcrypt.dll", "crypt32.dll", "secur32.dll", "shlwapi.dll", "comdlg32.dll", "comctl32.dll",
           "winmm.dll", "imm32.dll", "version.dll", "setupapi.dll", "dwmapi.dll", "uxtheme.dll", "opengl32.dll",
           "ntdll.dll", "msvcrt.dll", "ucrtbase.dll", "psapi.dll", "dbghelp.dll", "iphlpapi.dll", "mfplat.dll",
           "mf.dll", "mfreadwrite.dll", "mfuuid.dll", "ole32.dll", "cfgmgr32.dll", "hid.dll", "dinput8.dll",
           "xinput1_4.dll", "dxgi.dll", "d3d11.dll", "d3d9.dll", "winhttp.dll", "wininet.dll", "normaliz.dll",
           "rpcrt4.dll", "userenv.dll", "powrprof.dll", "shcore.dll", "dwrite.dll", "d2d1.dll", "mswsock.dll"}


def importacoes_pe(dados: bytes) -> list[str]:
    """DLLs que um PE (x86-64) importa, lidas da tabela de importação (sem ferramenta externa)."""
    import struct
    if dados[:2] != b"MZ":
        raise ValueError("não é PE")
    pe = struct.unpack_from("<I", dados, 0x3C)[0]
    if dados[pe:pe + 4] != b"PE\0\0":
        raise ValueError("cabeçalho PE ausente")
    nsec = struct.unpack_from("<H", dados, pe + 6)[0]
    tam_opt = struct.unpack_from("<H", dados, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", dados, opt)[0]
    dd = opt + (112 if magic == 0x20B else 96)
    imp_rva = struct.unpack_from("<I", dados, dd + 8)[0]
    secs = []
    for i in range(nsec):
        o = opt + tam_opt + 40 * i
        vsize, va, rsize, rptr = struct.unpack_from("<IIII", dados, o + 8)
        secs.append((va, max(vsize, rsize), rptr))

    def off(rva):
        for va, tam, ptr in secs:
            if va <= rva < va + tam:
                return rva - va + ptr
        raise ValueError(f"RVA {rva:#x} fora das seções")
    nomes = []
    if not imp_rva:
        return nomes
    o = off(imp_rva)
    while True:
        campos = struct.unpack_from("<IIIII", dados, o)
        if not any(campos):
            break
        n = off(campos[3])
        nomes.append(dados[n:dados.index(b"\0", n)].decode("ascii", "replace"))
        o += 20
    return nomes


def juntar_dlls(pasta: Path, fontes: list[Path]) -> dict:
    """copia para `pasta` toda DLL que os .exe/.dll dela pedem (e o que essas pedem) e que exista em
    `fontes`; o resto tem de ser do Windows limpo. -> relatório."""
    copiadas, do_sistema, faltando = [], set(), set()
    fila = sorted(p for p in pasta.iterdir() if p.suffix.lower() in (".exe", ".dll"))
    vistos = {p.name.lower() for p in fila}
    while fila:
        p = fila.pop()
        for dll in importacoes_pe(p.read_bytes()):
            low = dll.lower()
            if low in vistos:
                continue
            vistos.add(low)
            achou = next((f / dll for f in fontes if (f / dll).is_file()), None)
            if achou:
                shutil.copy2(achou, pasta / dll)
                copiadas.append(dll)
                fila.append(pasta / dll)
            elif low in SISTEMA or low.startswith("api-ms-win-"):
                do_sistema.add(dll)
            else:
                faltando.add(dll)
    return {"copiadas": sorted(copiadas), "do_windows": sorted(do_sistema), "faltando": sorted(faltando)}


# ------------------------------------------------------------------ montar

def modelos_esperados() -> dict:
    out = {}
    for arq, (fonte, nomes) in MODELOS.items():
        f = json.loads((ROOT / arq).read_text(encoding="utf-8"))["fontes"][fonte]
        for n in nomes:
            out[n] = {"url": f["baixar"][n]["url"], "sha256": f["baixar"][n]["sha256"], "versao": f.get("versao")}
    return out


def baixar_modelos(destino: Path) -> dict:
    destino.mkdir(parents=True, exist_ok=True)
    out = {}
    for n, e in modelos_esperados().items():
        alvo = destino / n
        if not alvo.is_file() or sha256(alvo) != e["sha256"]:
            subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(alvo), e["url"]], check=True, timeout=600)
        out[n] = sha256(alvo) == e["sha256"]
    return out


LISTA = "ARQUIVOS.txt"


def listar(staging: Path) -> dict:
    """Escreve a lista do que este instalador põe (ARQUIVOS.txt, lida pelo próximo instalador para
    apagar exatamente isso antes de copiar: atualizar e voltar de versão sem sobra da outra) e devolve
    os hashes de todos os arquivos, ela inclusa. O MANIFESTO.json fica na lista, mas fora dos hashes."""
    (staging / LISTA).unlink(missing_ok=True)
    nomes = [a for a in _arquivos(staging) if a != "MANIFESTO.json"] + [LISTA, "MANIFESTO.json"]
    (staging / LISTA).write_bytes(b"\xef\xbb\xbf" + "\r\n".join(win(a) for a in sorted(set(nomes))).encode("utf-8") + b"\r\n")
    return {p.relative_to(staging).as_posix(): sha256(p) for p in sorted(staging.rglob("*"))
            if p.is_file() and p.name != "MANIFESTO.json"}


def montar(staging: Path, versao: str, out_dir: Path | None = None, modelos: Path | None = None,
           ffmpeg: Path | None = None, ffmpeg_fonte: Path | None = None, dlls_de: list[Path] | None = None) -> dict:
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    faltando = []
    if out_dir:
        exe = out_dir / "inochi-creator.exe"
        if not exe.is_file():
            raise SystemExit(f"{exe} não existe")
        for p in sorted(out_dir.iterdir()):
            if p.is_file() and (p.name == "inochi-creator.exe" or p.suffix.lower() == ".dll"):
                shutil.copy2(p, staging / p.name)
        if (out_dir / "i18n").is_dir():          # traduções (o MSI do upstream também leva)
            (staging / "i18n").mkdir()
            for p in sorted((out_dir / "i18n").glob("*.mo")):
                shutil.copy2(p, staging / "i18n" / p.name)
    else:
        faltando.append("editor (montado sem --out-dir)")
    for src, dst in LICENCAS.items():
        (staging / dst).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / src, staging / dst)
    if modelos:
        esperado = modelos_esperados()
        (staging / "modelos").mkdir()
        linhas = ["Modelos de rastreio do MediaPipe (Google), sem alteração.", ""]
        for n, e in esperado.items():
            p = modelos / n
            if not p.is_file() or sha256(p) != e["sha256"]:
                raise SystemExit(f"modelo {n}: ausente ou com SHA-256 diferente do registrado na P11/P12")
            shutil.copy2(p, staging / "modelos" / n)
            linhas.append(f"{n}: {e['url']} sha256 {e['sha256']}")
        linhas += ["", "Licença: Apache-2.0 (cartões dos modelos). Cobertura conferida na P11 (pendente na J05)."]
        (staging / "licencas/MODELOS-LEIA-ME.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    else:
        faltando.append("modelos de rastreio")
    if ffmpeg:
        (staging / "ffmpeg").mkdir()
        for p in sorted(ffmpeg.iterdir()):
            # ffmpeg_g.exe / ffprobe_g.exe são as cópias com símbolos do build: não vão
            if p.is_file() and p.suffix.lower() in (".exe", ".dll") and not p.stem.endswith("_g"):
                shutil.copy2(p, staging / "ffmpeg" / p.name)
        if not (staging / "ffmpeg/ffmpeg.exe").is_file():
            raise SystemExit("ffmpeg.exe ausente em --ffmpeg")
        # o build MSYS2 pede DLLs da toolchain (zlib, winpthread...), que no runner vêm pelo PATH
        dll_ffmpeg = juntar_dlls(staging / "ffmpeg", dlls_de or [])
        if not ffmpeg_fonte or not (ffmpeg_fonte / "COPYING.LGPLv2.1").is_file():
            raise SystemExit("--ffmpeg-fonte precisa ser a árvore do FFmpeg (com COPYING.LGPLv2.1)")
        shutil.copy2(ffmpeg_fonte / "COPYING.LGPLv2.1", staging / "licencas/FFmpeg-COPYING.LGPLv2.1.txt")
        (staging / "licencas/FFmpeg-LEIA-ME.txt").write_text(
            "FFmpeg 7.1.5, LGPL 2.1 ou posterior, sem GPL e sem nonfree (aprovado pelo dono, ADR-004/P20).\n"
            "Fonte: https://ffmpeg.org/releases/ffmpeg-7.1.5.tar.xz\n"
            "SHA-256 da fonte: de668509caf9e35e3cd162473441fdb29538c6d96ed080292b3cf9e6fc5d558f\n"
            "Receita: tools/p18/build_ffmpeg.sh do piloto P18 (commit 89fb69bd), no repositório do projeto.\n"
            "O FFmpeg fica em programas separados nesta pasta; você pode trocá-los por outra build compatível.\n",
            encoding="utf-8")
    else:
        faltando.append("FFmpeg")
    manifesto = {"nome": NOME, "versao": versao, "arquivos": listar(staging), "faltando_neste_pacote": faltando}
    if ffmpeg:
        manifesto["dlls_ffmpeg"] = dll_ffmpeg
    if out_dir:
        manifesto["dlls_editor"] = {"importadas_do_windows": sorted({d for p in staging.glob("*.*")
                                                                     if p.suffix.lower() in (".exe", ".dll")
                                                                     for d in importacoes_pe(p.read_bytes())
                                                                     if not (staging / d).is_file()})}
    (staging / "MANIFESTO.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifesto


# ------------------------------------------------------------------ scripts

def _arquivos(staging: Path) -> list[str]:
    return sorted(p.relative_to(staging).as_posix() for p in staging.rglob("*") if p.is_file())


def _pastas(arquivos: list[str]) -> list[str]:
    """subpastas, da mais funda para a raiz (ordem de remoção)."""
    ps = set()
    for a in arquivos:
        partes = a.split("/")[:-1]
        for i in range(1, len(partes) + 1):
            ps.add("/".join(partes[:i]))
    return sorted(ps, key=lambda p: (-p.count("/"), p))


def win(p: str) -> str:
    return p.replace("/", "\\")


def script_inno(staging: Path, versao: str) -> str:
    arqs = _arquivos(staging)
    tem_editor = "inochi-creator.exe" in arqs
    linhas = [
        "; J06 (rascunho): gerado por tools/j06_instalador.py, não editar à mão",
        "[Setup]",
        f"AppId={{{APP_ID}",
        f"AppName={NOME}",
        f"AppVersion={versao}",
        f"AppPublisher={NOME} contributors",
        f"DefaultDirName={{autopf}}\\{NOME}",
        "PrivilegesRequired=lowest",
        "PrivilegesRequiredOverridesAllowed=dialog",
        "ArchitecturesAllowed=x64compatible",
        "ArchitecturesInstallIn64BitMode=x64compatible",
        "DisableProgramGroupPage=yes",
        f"OutputBaseFilename={NOME}-instalar-inno",
        "Compression=lzma2/max",
        "SolidCompression=yes",
        "WizardStyle=modern",
        f"UninstallDisplayName={NOME}",
        "",
        "[Files]",
    ]
    for a in arqs:
        sub = "\\" + win(a.rsplit("/", 1)[0]) if "/" in a else ""
        linhas.append(f'Source: "{win(str(staging / a))}"; DestDir: "{{app}}{sub}"; Flags: ignoreversion')
    if tem_editor:
        linhas += ["", "[Icons]", f'Name: "{{autoprograms}}\\{NOME}"; Filename: "{{app}}\\inochi-creator.exe"']
    # Q18: antes de copiar, apaga só o que a versão instalada pôs (a lista dela), para atualizar ou
    # voltar de versão sem deixar arquivo da outra (uma DLL velha seria carregada); o resto da pasta fica
    linhas += ["", "[Code]",
               "procedure CurStepChanged(CurStep: TSetupStep);",
               "var Lista: TArrayOfString; I: Integer; Base: String;",
               "begin",
               "  if CurStep <> ssInstall then Exit;",
               "  Base := ExpandConstant('{app}\\');",
               f"  if not LoadStringsFromFile(Base + '{LISTA}', Lista) then Exit;",
               "  for I := 0 to GetArrayLength(Lista) - 1 do",
               "    if (Lista[I] <> '') and (Pos('..', Lista[I]) = 0) and (Pos(':', Lista[I]) = 0) then",
               "      DeleteFile(Base + Lista[I]);",
               "end;"]
    return "\n".join(linhas) + "\n"


def script_nsis(staging: Path, versao: str) -> str:
    arqs = _arquivos(staging)
    tem_editor = "inochi-creator.exe" in arqs
    l = [
        "; J06 (rascunho): gerado por tools/j06_instalador.py, não editar à mão",
        "Unicode true",
        "ManifestDPIAware true",
        f'Name "{NOME}"',
        f'OutFile "{NOME}-instalar-nsis.exe"',
        "RequestExecutionLevel user",
        f'InstallDir "$LOCALAPPDATA\\Programs\\{NOME}"',
        "SetCompressor /SOLID lzma",
        "Page directory",
        "Page instfiles",
        "UninstPage uninstConfirm",
        "UninstPage instfiles",
        "",
        'Section "Programa"',
    ]
    atual = None
    for a in arqs:
        pasta = a.rsplit("/", 1)[0] if "/" in a else ""
        if pasta != atual:
            l.append(f'  SetOutPath "$INSTDIR{chr(92) + win(pasta) if pasta else ""}"')
            atual = pasta
        l.append(f'  File "{staging / a}"')     # caminho da máquina que compila (o NSIS roda no Linux também)
    l += [
        '  SetOutPath "$INSTDIR"',
        '  WriteUninstaller "$INSTDIR\\desinstalar.exe"',
        f'  WriteRegStr HKCU "{CHAVE_DESINSTALAR}" "DisplayName" "{NOME}"',
        f'  WriteRegStr HKCU "{CHAVE_DESINSTALAR}" "DisplayVersion" "{versao}"',
        f'  WriteRegStr HKCU "{CHAVE_DESINSTALAR}" "UninstallString" \'"$INSTDIR\\desinstalar.exe"\'',
        f'  WriteRegStr HKCU "{CHAVE_DESINSTALAR}" "InstallLocation" "$INSTDIR"',
        f'  WriteRegDWORD HKCU "{CHAVE_DESINSTALAR}" "NoModify" 1',
    ]
    if tem_editor:
        l.append(f'  CreateShortcut "$SMPROGRAMS\\{NOME}.lnk" "$INSTDIR\\inochi-creator.exe"')
    l += ["SectionEnd", "", 'Section "Uninstall"']
    for a in arqs:                       # só o que o instalador pôs, arquivo por arquivo
        l.append(f'  Delete "$INSTDIR\\{win(a)}"')
    for p in _pastas(arqs):              # pasta só sai vazia (RMDir sem /r)
        l.append(f'  RMDir "$INSTDIR\\{win(p)}"')
    if tem_editor:
        l.append(f'  Delete "$SMPROGRAMS\\{NOME}.lnk"')
    l += ['  Delete "$INSTDIR\\desinstalar.exe"', '  RMDir "$INSTDIR"',
          f'  DeleteRegKey HKCU "{CHAVE_DESINSTALAR}"', "SectionEnd"]
    return "\n".join(l) + "\n"


def escrever_scripts(staging: Path, saida: Path, versao: str) -> dict:
    saida.mkdir(parents=True, exist_ok=True)
    iss, nsi = saida / f"{NOME}.iss", saida / f"{NOME}.nsi"
    # os dois compiladores leem UTF-8 com BOM (nomes com acento)
    iss.write_bytes(b"\xef\xbb\xbf" + script_inno(staging, versao).encode("utf-8"))
    nsi.write_bytes(b"\xef\xbb\xbf" + script_nsis(staging, versao).encode("utf-8"))
    return {"inno": iss, "nsis": nsi}


def _achar(nome: str, candidatos: list[str]) -> str | None:
    w = shutil.which(nome)
    if w:
        return w
    return next((c for c in candidatos if Path(c).is_file()), None)


def compilar(staging: Path, saida: Path, versao: str, tipos=("inno", "nsis")) -> dict:
    scripts = escrever_scripts(staging, saida, versao)
    out = {}
    iscc = _achar("iscc", [r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"])
    nsis = _achar("makensis", [r"C:\Program Files (x86)\NSIS\makensis.exe", r"C:\Program Files\NSIS\makensis.exe"])
    for tipo, exe, cmd in (("inno", iscc, lambda e: [e, "/Q", f"/O{saida}", str(scripts["inno"])]),
                           ("nsis", nsis, lambda e: [e, "/V2", "/INPUTCHARSET", "UTF8", str(scripts["nsis"])])):
        if tipo not in tipos:
            continue
        if not exe:
            out[tipo] = {"estado": "compilador ausente"}
            continue
        t = time.perf_counter()
        r = subprocess.run(cmd(exe), cwd=saida, capture_output=True, text=True, encoding="utf-8", errors="replace")
        arq = saida / f"{NOME}-instalar-{tipo}.exe"
        out[tipo] = {"estado": "ok" if r.returncode == 0 and arq.is_file() else "falhou",
                     "compilador": exe, "segundos": round(time.perf_counter() - t, 1),
                     "saida": r.stdout[-600:] + r.stderr[-600:] if r.returncode else ""}
        if arq.is_file():
            out[tipo].update(instalador=str(arq), mib=round(arq.stat().st_size / 2 ** 20, 2), sha256=sha256(arq))
    return out


# ------------------------------------------------------------------ testar (Windows)

def _ps(cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def bloquear_rede(nome: str, programas: list[Path]) -> list[str]:
    regras = []
    for i, p in enumerate(programas):
        r = f"ivt-j06-{nome}-{i}"
        _ps(f"New-NetFirewallRule -DisplayName '{r}' -Direction Outbound -Action Block -Program '{p}' | Out-Null")
        regras.append(r)
    return regras


def liberar_rede(regras: list[str]) -> None:
    for r in regras:
        _ps(f"Remove-NetFirewallRule -DisplayName '{r}' -ErrorAction SilentlyContinue")


def _registro(existe_tipo: str) -> bool:
    chave = CHAVE_DESINSTALAR if existe_tipo == "nsis" else \
        r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\" + APP_ID + "_is1"
    return subprocess.run(["reg", "query", "HKCU\\" + chave], capture_output=True).returncode == 0


def _instalar(instalador: Path, tipo: str, destino: Path, log: Path) -> subprocess.CompletedProcess:
    if tipo == "inno":
        cmd = [str(instalador), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
               f"/DIR={destino}", f"/LOG={log}"]
    else:
        # o NSIS só reconhece /D= sem aspas e por último; a lista do subprocess poria aspas (o caminho tem espaços)
        cmd = f'"{PureWindowsPath(instalador)}" /S /D={PureWindowsPath(destino)}'
    return subprocess.run(cmd, capture_output=True, timeout=600)


def _desinstalar(destino: Path, tipo: str) -> subprocess.CompletedProcess:
    if tipo == "inno":
        unins = sorted(destino.glob("unins*.exe"))[0]
        r = subprocess.run([str(unins), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], capture_output=True, timeout=600)
    else:
        r = subprocess.run([str(destino / "desinstalar.exe"), "/S"], capture_output=True, timeout=600)
    # os dois desinstaladores se copiam para a pasta temporária e voltam antes de terminar
    fim = time.time() + 120
    while time.time() < fim and (destino / "MANIFESTO.json").exists():
        time.sleep(0.5)
    time.sleep(2)
    return r


def conferir_instalado(destino: Path, manifesto: dict) -> list[str]:
    erros = []
    for rel, h in manifesto["arquivos"].items():
        p = destino / rel
        if not p.is_file():
            erros.append(f"faltou {rel}")
        elif sha256(p) != h:
            erros.append(f"{rel} diferente do manifesto")
    return erros


def _path_limpo() -> dict:
    """sem msys64, Git, Strawberry etc.: só o Windows. Pega DLL que só existe no runner."""
    sr = os.environ.get("SystemRoot", r"C:\Windows")
    return dict(os.environ, PATH=os.pathsep.join([sr + r"\System32", sr, sr + r"\System32\Wbem"]))


def fumaca_ffmpeg(destino: Path, work: Path) -> dict:
    ff = destino / "ffmpeg/ffmpeg.exe"
    env = _path_limpo()
    v = subprocess.run([str(ff), "-hide_banner", "-version"], capture_output=True, text=True, timeout=60, env=env)
    # o perfil LGPL não tem lavfi: quadros crus como o editor manda (P18), 1 s a 30 qps
    quadros = work / "quadros.rgb"
    quadros.write_bytes(b"".join(bytes([(i * 8) % 256, 64, 255 - (i * 8) % 256]) * (320 * 240) for i in range(30)))
    saida = work / "fumaca.mp4"
    r = subprocess.run([str(ff), "-hide_banner", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
                        "-video_size", "320x240", "-framerate", "30", "-i", str(quadros),
                        "-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p", str(saida)],
                       capture_output=True, text=True, timeout=120, env=env)
    lgpl = "--enable-gpl" not in v.stdout and "--enable-nonfree" not in v.stdout
    return {"estado": "ok" if r.returncode == 0 and saida.is_file() and lgpl else "falhou",
            "versao": v.stdout.splitlines()[0] if v.stdout else "", "sem_gpl_nem_nonfree": lgpl,
            "codigo_version": v.returncode, "erro": (v.stderr + r.stderr)[-300:] if r.returncode else ""}


def fumaca_editor(destino: Path, work: Path, modelo: Path | None) -> dict:
    import a06_package as a6
    import a06_open_models as opener
    info = opener.prepare_app(destino, work / "mesa", True)     # runner sem GPU: Mesa só no teste
    copiadas = []
    for dll in opener.MESA_DLLS:
        shutil.copy2(work / "mesa" / "app" / dll, destino / dll)
        copiadas.append(destino / dll)
    try:
        r = {"gl": info["gl_backend"], "abrir_vazio": a6.start_empty(destino, work / "vazio", 90, 8)}
        if modelo:
            r["abrir_modelo"] = opener.open_once(destino, modelo, work / PROJETOS / "execucao", 120, 8)
    finally:
        for p in copiadas:
            p.unlink(missing_ok=True)
    ok = r["abrir_vazio"]["state"] == "opened" and (not modelo or r["abrir_modelo"]["state"] == "opened")
    r["estado"] = "ok" if ok else "falhou"
    return r


def testar(instalador: Path, tipo: str, staging: Path, fumaca: str, modelo: Path | None) -> dict:
    manifesto = json.loads((staging / "MANIFESTO.json").read_text(encoding="utf-8"))
    rel: dict = {"tipo": tipo, "instalador_mib": round(instalador.stat().st_size / 2 ** 20, 2)}
    erros: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ivt-j06-") as tmp:
        base = Path(tmp) / INSTALL_PARENT
        destino = base / INSTALL_DIR / NOME
        projetos = base / PROJETOS
        projetos.mkdir(parents=True)
        projeto = projetos / "meu-modelo.inx"
        projeto.write_bytes(b"projeto do usuario")
        regras = bloquear_rede(tipo, [instalador])
        try:
            t = time.perf_counter()
            r = _instalar(instalador, tipo, destino, Path(tmp) / "inst.log")
            rel["instalar_s"] = round(time.perf_counter() - t, 1)
            if r.returncode:
                erros.append(f"instalar: código {r.returncode}")
            erros += [f"instalar: {e}" for e in conferir_instalado(destino, manifesto)]
            rel["registro_desinstalar"] = _registro(tipo)
            if not rel["registro_desinstalar"]:
                erros.append("a desinstalação não ficou registrada em HKCU")
            if not destino.is_dir():
                raise RuntimeError(f"o instalador não criou {destino}")
            programas = sorted(destino.rglob("*.exe"))
            regras += bloquear_rede(tipo + "-prog", programas)
            # um arquivo do usuário dentro da pasta do programa: nada pode apagá-lo
            extra = destino / "anotacoes do usuario.txt"
            extra.write_text("não apagar", encoding="utf-8")
            work = Path(tmp) / "fumaca"
            work.mkdir()
            rel["fumaca"] = fumaca_ffmpeg(destino, work) if fumaca == "ffmpeg" else fumaca_editor(destino, work, modelo)
            if rel["fumaca"]["estado"] != "ok":
                erros.append(f"fumaça {fumaca}: {rel['fumaca']}")
            # atualizar: o mesmo instalador por cima
            t = time.perf_counter()
            r = _instalar(instalador, tipo, destino, Path(tmp) / "inst2.log")
            rel["atualizar_s"] = round(time.perf_counter() - t, 1)
            if r.returncode:
                erros.append(f"atualizar: código {r.returncode}")
            erros += [f"atualizar: {e}" for e in conferir_instalado(destino, manifesto)]
            t = time.perf_counter()
            _desinstalar(destino, tipo)
            rel["desinstalar_s"] = round(time.perf_counter() - t, 1)
        except RuntimeError as e:
            erros.append(str(e))
        finally:
            liberar_rede(regras)
        extra = destino / "anotacoes do usuario.txt"
        sobrou = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*")) if destino.exists() else []
        rel["sobrou_na_pasta"] = sobrou
        if sobrou != ["anotacoes do usuario.txt"]:
            erros.append(f"depois de desinstalar sobrou {sobrou} (só o arquivo do usuário podia ficar)")
        if destino.exists() and not extra.exists():
            erros.append("a desinstalação apagou um arquivo do usuário na pasta do programa")
        if not projeto.exists() or projeto.read_bytes() != b"projeto do usuario":
            erros.append("o projeto do usuário sumiu ou mudou")
        if _registro(tipo):
            erros.append("o registro da desinstalação ficou em HKCU")
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


# ------------------------------------------------------------------ regras

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    with tempfile.TemporaryDirectory() as d:
        st = Path(d) / "stage"
        (st / "modelos").mkdir(parents=True)
        (st / "licencas").mkdir()
        (st / "ffmpeg").mkdir()
        for rel in ("inochi-creator.exe", "SDL2.dll", "modelos/face_landmarker.task", "licencas/LICENSE.txt",
                    "ffmpeg/ffmpeg.exe", "ffmpeg/avcodec-61.dll", "Ação com acento.dll"):
            (st / rel).write_bytes(rel.encode())
        iss, nsi = script_inno(st, "0.0.0-teste"), script_nsis(st, "0.0.0-teste")
        for need, onde, txt in (("PrivilegesRequired=lowest", "inno", iss), ("RequestExecutionLevel user", "nsis", nsi),
                                ("Unicode true", "nsis", nsi), (APP_ID, "inno", iss),
                                ("$LOCALAPPDATA\\Programs", "nsis", nsi), ("{autopf}", "inno", iss)):
            if need not in txt:
                erros.append(f"{onde}: falta '{need}'")
        if "LoadStringsFromFile(Base + 'ARQUIVOS.txt'" not in iss or "ssInstall" not in iss:
            erros.append("inno: falta apagar a lista da versão instalada antes de copiar (Q18)")
        if "RMDir /r" in nsi or "Delete \"$INSTDIR\\*" in nsi:
            erros.append("nsis: desinstalação apaga em bloco (pode levar arquivo do usuário)")
        arqs = _arquivos(st)
        for a in arqs:
            if f'File "{st / a}"' not in nsi or f'Delete "$INSTDIR\\{win(a)}"' not in nsi:
                erros.append(f"nsis: {a} sem instalar e desinstalar")
            if f'Source: "{win(str(st / a))}"' not in iss:
                erros.append(f"inno: {a} fora da lista")
        if _pastas(arqs) != ["ffmpeg", "licencas", "modelos"]:
            erros.append(f"pastas para remover: {_pastas(arqs)}")
        if any(m not in modelos_esperados() for m in ("face_landmarker.task", "pose_lite.task", "hand.task")):
            erros.append("modelos de rastreio fora do catálogo P11/P12")
    return erros


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    m = sub.add_parser("montar")
    m.add_argument("--staging", type=Path, required=True)
    m.add_argument("--versao", required=True)
    m.add_argument("--out-dir", type=Path)
    m.add_argument("--modelos", type=Path, help="pasta para baixar/achar os .task (conferidos pelo SHA-256)")
    m.add_argument("--ffmpeg", type=Path)
    m.add_argument("--ffmpeg-fonte", type=Path)
    m.add_argument("--dlls-de", type=Path, action="append", default=[],
                   help="pasta de onde copiar as DLLs que o FFmpeg pede (ex.: C:\\msys64\\ucrt64\\bin)")
    for nome in ("scripts", "compilar"):
        s = sub.add_parser(nome)
        s.add_argument("--staging", type=Path, required=True)
        s.add_argument("--saida", type=Path, required=True)
        s.add_argument("--versao", default="0.0.0-rascunho")
    t = sub.add_parser("testar")
    t.add_argument("--instalador", type=Path, required=True)
    t.add_argument("--tipo", choices=("inno", "nsis"), required=True)
    t.add_argument("--staging", type=Path, required=True)
    t.add_argument("--fumaca", choices=("editor", "ffmpeg"), required=True)
    t.add_argument("--modelo", type=Path)
    for s in (m, t, sub.choices["scripts"], sub.choices["compilar"]):
        s.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    if a.cmd is None:
        erros = conferir()
        rel = {"j06": "ok" if not erros else "falhou", "erros": erros}
    elif a.cmd == "montar":
        if a.modelos:
            baixar_modelos(a.modelos)
        rel = montar(a.staging, a.versao, a.out_dir, a.modelos, a.ffmpeg, a.ffmpeg_fonte, a.dlls_de)
        erros = [f"DLL que o Windows limpo não tem: {d}" for d in rel.get("dlls_ffmpeg", {}).get("faltando", [])]
    elif a.cmd == "scripts":
        rel = {k: str(v) for k, v in escrever_scripts(a.staging, a.saida, a.versao).items()}
        erros = []
    elif a.cmd == "compilar":
        rel = compilar(a.staging, a.saida, a.versao)
        erros = [f"{k}: {v['estado']}" for k, v in rel.items() if v["estado"] != "ok"]
    else:
        rel = testar(a.instalador, a.tipo, a.staging, a.fumaca, a.modelo)
        erros = rel["erros"]
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if getattr(a, "output", None):
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto, encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
