"""P20: auditar a compilação Windows da receita da P18."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
SOURCE = "ffmpeg-7.1.5.tar.xz"
SHA = "de668509caf9e35e3cd162473441fdb29538c6d96ed080292b3cf9e6fc5d558f"
RECIPE = "686614399c7f4977b29b77d0d51cb005eab45bdd21e3751598246ad6c443dbad"
REVISION = "239365b95caff71f3da7dd51de43e14814ad7a25"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_config(text):
    flags = dict(re.findall(r"^#define (\w+) ([01])$", text, re.M))
    for key, value in {"CONFIG_GPL": "0", "CONFIG_NONFREE": "0", "CONFIG_VERSION3": "0",
                       "CONFIG_ZLIB": "1", "HAVE_X86ASM": "1", "CONFIG_GIF_PARSER": "1"}.items():
        if flags.get(key) != value:
            raise ValueError(f"Configuração ausente ou divergente: {key}")


def check_recipe(path):
    if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != RECIPE:
        raise ValueError("Receita diferente da P18 revisada")


def run(*args):
    return subprocess.check_output(args, timeout=30, text=True, encoding="utf-8", errors="replace")


RUNTIME = {"libwinpthread-1.dll": ("libwinpthread", "COPYING"),
           "libz-1.dll": ("zlib", "LICENSE")}
SYSTEM = {"kernel32.dll", "shell32.dll", "ws2_32.dll", "bcrypt.dll",
          "api-ms-win-core-synch-l1-2-0.dll"}


def imports(text, program=False):
    names = {n.lower() for n in re.findall(r"DLL Name:\s*(\S+)", text)}
    unknown = {n for n in names - SYSTEM - RUNTIME.keys()
               if not re.fullmatch(r"api-ms-win-crt-[a-z0-9-]+\.dll", n)}
    if not names or unknown or (program and not RUNTIME.keys() <= names):
        raise ValueError(f"Importações inesperadas: {sorted(names)}")
    return sorted(names)


def stage_runtime(rows, source, package, out):
    result = {}
    for row in rows:
        dll, owner, expected, notice_sha = row.split("\t")
        if dll not in RUNTIME or dll in result:
            raise ValueError(f"DLL inesperada ou repetida: {dll}")
        pkg, filename = RUNTIME[dll]
        name, version = owner.split()
        if name != "mingw-w64-ucrt-x86_64-" + pkg:
            raise ValueError(f"Pacote divergente: {name}")
        notice = out / f"{pkg}-{filename}.txt"
        dest = package / dll
        shutil.copyfile(source / dll, dest)
        if digest(dest) != expected or not notice.stat().st_size or digest(notice) != notice_sha:
            raise ValueError(f"DLL ou aviso divergente: {dll}")
        result[dll] = {"pacote": name, "versao": version, "sha256": expected,
                       "aviso": notice.name, "sha256_aviso": notice_sha}
    if result.keys() != RUNTIME.keys():
        raise ValueError("Inventário de DLLs incompleto")
    return result


PROFILE = {
    "External libraries": "zlib",
    "External libraries providing hardware acceleration": "",
    "Libraries": "avcodec avdevice avfilter avformat avutil swresample swscale",
    "Programs": "ffmpeg ffprobe",
    "Enabled decoders": "aac gif h263 mpeg4 pcm_s16le png rawvideo",
    "Enabled encoders": "aac gif h263 mpeg4 png rawvideo wrapped_avframe",
    "Enabled hwaccels": "",
    "Enabled parsers": "aac ac3 gif h263 mpeg4video",
    "Enabled demuxers": "gif image2 mov rawvideo wav",
    "Enabled muxers": "gif image2 mov mp4 null rawvideo",
    "Enabled protocols": "file pipe",
    "Enabled filters": ("aformat anull aresample atrim crop format hflip null "
                        "palettegen paletteuse rotate scale transpose trim vflip"),
    "Enabled bsfs": "aac_adtstoasc vp9_superframe",
    "Enabled indevs": "",
    "Enabled outdevs": "",
}


def components(log):
    profile = {}
    for title, expected in PROFILE.items():
        blocks = re.findall(r"^" + re.escape(title) + r":\n((?:[ \t\w]+\n)*)", log, re.M)
        if len(blocks) != 1 or sorted(blocks[0].split()) != sorted(expected.split()):
            raise ValueError(f"Perfil divergente: {title} {blocks}")
        profile[title] = sorted(blocks[0].split())
    return profile


def audit_build(log, out):
    profile = components(log)
    links = {}
    for prog in profile["Programs"]:
        lines = [line for line in log.splitlines()
                 if re.search(rf" -o\s*{prog}_g\.exe\b", line)]
        if len(lines) != 1:
            raise ValueError(f"Ligação ausente ou ambígua: {prog}")
        args = lines[0].split()
        system = {"m", "atomic", "ws2_32", "z", "ole32", "user32", "bcrypt", "psapi", "shell32"}
        libs = sorted({arg[2:] for arg in args if arg.startswith("-l")} - system)
        if any(f"-Llib{lib}" not in args for lib in libs) or any(
                arg.endswith(".a") for arg in args):
            raise ValueError(f"Caminhos de ligação divergentes: {prog}")
        if libs != profile["Libraries"]:
            raise ValueError(f"Bibliotecas divergentes: {prog} {libs}")
        links[prog] = libs
        (out / f"{prog}-link.txt").write_text(lines[0] + "\n", encoding="utf-8")
        print("P20 ligação", prog, libs, flush=True)
    return {"perfil": profile, "ligacao": links}


def main():
    pilot = BUILD / "p18/tools/p18"
    sys.path.insert(0, str(pilot))
    import pilot as media
    from pilot import Clip, encode, write_audio

    recipe = BUILD / "p20-fontes/build_ffmpeg.sh"
    check_recipe(recipe)
    if digest(recipe.parent / SOURCE) != SHA:
        raise ValueError("Fonte diferente da referência")
    work = BUILD / "p20-fontes/reconstruido/ffmpeg-build"
    verify_config("\n".join((work / name).read_text(encoding="utf-8")
                            for name in ("config.h", "config_components.h")))
    report = {"commit_p18": REVISION, "fonte": SHA, "receita": RECIPE, "programas": {}}
    out = BUILD / "p20-media"
    log = (work.parent / "compilacao.log").read_text(encoding="utf-8", errors="replace")
    report.update(audit_build(log, out))
    report["arquivos_estaticos"] = {}
    for lib in report["perfil"]["Libraries"]:
        archive = work / ("lib" + lib) / f"lib{lib}.a"
        with archive.open("rb") as stream:
            header = stream.read(8)
        if header != b"!<arch>\n":
            raise ValueError(f"Arquivo estático inválido: {archive.name}")
        report["arquivos_estaticos"][archive.name] = digest(archive)
    for name in ("config.h", "config_components.h", "ffbuild/config.mak"):
        shutil.copyfile(work / name, out / Path(name).name)
    package = BUILD / "Mídia local"
    package.mkdir()
    source = Path(os.environ["P20_BIN"])
    rows = (BUILD / "p20-dlls.tsv").read_text(encoding="utf-8").splitlines()
    runtime = report["dependencias"] = stage_runtime(rows, source, package, out)
    for dll, data in runtime.items():
        data["dlls"] = imports(run(source / "objdump.exe", "-p", package / dll))
        print("P20 DLL", dll, data["versao"], data["sha256"], data["dlls"], flush=True)
    for name in ("ffmpeg", "ffprobe"):
        exe = package / (name + ".exe")
        shutil.copyfile(work / exe.name, exe)
        dlls = imports(run(source / "objdump.exe", "-p", exe), program=True)
        report["programas"][name] = {"sha256": digest(exe), "dlls": dlls}
    os.chdir(package)
    os.environ["PATH"] = ""
    for name in ("COPYING.LGPLv2.1", "LICENSE.md"):
        shutil.copyfile(work.parent / "ffmpeg-7.1.5" / name, out / name)
    shutil.copyfile(recipe, out / recipe.name)
    for name in ("ffmpeg", "ffprobe"):
        exe = package / (name + ".exe")
        version = run(exe, "-version")
        license_text = run(exe, "-hide_banner", "-L")
        if not version.startswith(name + " version 7.1.5 ") or "Lesser General Public License" not in license_text:
            raise ValueError(f"Identificação inesperada: {name} {version[:100]} {license_text[:200]}")
        (out / (name + ".txt")).write_text(version + "\n" + license_text, encoding="utf-8")
        print(name, "DLLs", report["programas"][name]["dlls"], flush=True)
    # Keep the original verifier. If it rejects the staged file, obtain the
    # native diagnostic before the pilot cleans up its temporary directory.
    verify = media._validate_staged

    def diagnose(path, clip, audio, ffprobe, cancel):
        try:
            return verify(path, clip, audio, ffprobe, cancel)
        except RuntimeError:
            info = subprocess.run([ffprobe, "-v", "error", "-count_frames", "-show_streams",
                                   "-show_format", "-of", "json", path],
                                  capture_output=True, timeout=30)
            print("Diagnóstico", path.name, info.returncode, repr(info.stderr[:1500]), flush=True)
            raise

    media._validate_staged = diagnose
    clip = Clip(128, 128, 10, 10)
    audio = work / "audio.wav"
    write_audio(audio, float(clip.duration))
    palette = work / "palette.png"
    for filename in ("palette.png", "teste.gif", "teste.mp4"):
        target = work / filename
        print("Exportando", filename, flush=True)
        encode(package / "ffmpeg.exe", None, clip, target,
               audio=audio if target.suffix == ".mp4" else None,
               palette=palette if target.suffix == ".gif" else None,
               ffprobe=package / "ffprobe.exe")
    report["teste"] = {"formatos": ["MP4 MPEG-4 Part 2/AAC", "GIF"], "quadros": clip.frames}
    report["avisos"] = {p.name: digest(p) for p in out.iterdir()}
    (out / "inventario.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("P20 mídia OK", json.dumps(report["teste"]))


if __name__ == "__main__":
    main()
