"""J06 (rascunho): instalador offline por usuário, que só desinstala o que pôs."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import j06_instalador as m  # noqa: E402


def pe_minimo(dlls: list[str]) -> bytes:
    """PE32+ com uma seção e uma tabela de importação que só tem os nomes."""
    sec_rva, sec_off = 0x1000, 0x200
    corpo = bytearray(0x200)
    desc_off, nomes_off = 0, 20 * (len(dlls) + 1)
    pos = nomes_off
    for i, d in enumerate(dlls):
        struct.pack_into("<IIIII", corpo, desc_off + 20 * i, 0, 0, 0, sec_rva + pos, 0)
        corpo[pos:pos + len(d) + 1] = d.encode() + b"\0"
        pos += len(d) + 1
    dados = bytearray(0x200)
    dados[:2] = b"MZ"
    struct.pack_into("<I", dados, 0x3C, 0x80)
    dados[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", dados, 0x84, 0x8664, 1, 0, 0, 0, 240, 0x22)
    opt = 0x98
    struct.pack_into("<H", dados, opt, 0x20B)
    struct.pack_into("<II", dados, opt + 112 + 8, sec_rva, 20 * (len(dlls) + 1))
    sec = opt + 240
    dados[sec:sec + 8] = b".idata\0\0"
    struct.pack_into("<IIII", dados, sec + 8, 0x200, sec_rva, 0x200, sec_off)
    return bytes(dados) + bytes(corpo)


class Regras(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_importacoes(self):
        self.assertEqual(m.importacoes_pe(pe_minimo(["KERNEL32.dll", "zlib1.dll"])), ["KERNEL32.dll", "zlib1.dll"])

    def test_junta_dll_transitiva_e_acusa_a_que_falta(self):
        with tempfile.TemporaryDirectory() as d:
            pasta, fonte = Path(d) / "ff", Path(d) / "ucrt64"
            pasta.mkdir()
            fonte.mkdir()
            (pasta / "ffmpeg.exe").write_bytes(pe_minimo(["KERNEL32.dll", "zlib1.dll", "estranha.dll"]))
            (fonte / "zlib1.dll").write_bytes(pe_minimo(["libwinpthread-1.dll", "msvcrt.dll"]))
            (fonte / "libwinpthread-1.dll").write_bytes(pe_minimo(["KERNEL32.dll"]))
            r = m.juntar_dlls(pasta, [fonte])
            self.assertEqual(r["copiadas"], ["libwinpthread-1.dll", "zlib1.dll"])
            self.assertEqual(r["faltando"], ["estranha.dll"])
            self.assertTrue((pasta / "libwinpthread-1.dll").is_file())

    def test_desinstalar_so_o_que_pos(self):
        with tempfile.TemporaryDirectory() as d:
            st = Path(d)
            (st / "modelos").mkdir()
            (st / "inochi-creator.exe").write_bytes(b"x")
            (st / "modelos" / "hand.task").write_bytes(b"y")
            nsi = m.script_nsis(st, "1")
            self.assertIn('Delete "$INSTDIR\\modelos\\hand.task"', nsi)
            self.assertIn('RMDir "$INSTDIR\\modelos"', nsi)
            self.assertNotIn("RMDir /r", nsi)

    @unittest.skipUnless(shutil.which("makensis"), "sem NSIS")
    def test_nsis_compila(self):
        with tempfile.TemporaryDirectory() as d:
            st = Path(d) / "stage é"
            (st / "licencas").mkdir(parents=True)
            (st / "inochi-creator.exe").write_bytes(pe_minimo(["KERNEL32.dll"]))
            (st / "licencas" / "LICENSE.txt").write_text("x", encoding="utf-8")
            scripts = m.escrever_scripts(st, Path(d) / "s", "1")
            env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8")
            r = subprocess.run(["makensis", "-V2", "-INPUTCHARSET", "UTF8", str(scripts["nsis"])],
                               cwd=Path(d) / "s", capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
