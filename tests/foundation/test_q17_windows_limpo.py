import struct
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "tools"))
sys.path.insert(0, str(RAIZ / "tests/foundation"))

import q17_windows_limpo as q  # noqa: E402
from test_j06_instalador import pe_minimo  # noqa: E402


def pe_com_atrasada(normais: list[str], atrasadas: list[str]) -> bytes:
    """pe_minimo + diretório 13 (carga atrasada) na mesma seção, depois dos nomes normais."""
    base = bytearray(pe_minimo(normais))
    sec_rva, sec_off = 0x1000, 0x200
    opt = 0x98
    struct.pack_into("<I", base, opt + 108, 16)                   # NumberOfRvaAndSizes
    pos = 0x100                                                   # livre na seção de 0x200
    desc = pos
    pos += 32 * (len(atrasadas) + 1)
    for i, d in enumerate(atrasadas):
        struct.pack_into("<II", base, sec_off + desc + 32 * i, 1, sec_rva + pos)
        base[sec_off + pos:sec_off + pos + len(d) + 1] = d.encode() + b"\0"
        pos += len(d) + 1
    struct.pack_into("<II", base, opt + 112 + 13 * 8, sec_rva + desc, 32 * (len(atrasadas) + 1))
    return bytes(base)


class Q17Tests(unittest.TestCase):
    def test_regras(self):
        self.assertEqual(q.conferir(), [])

    def test_le_carga_atrasada(self):
        dados = pe_com_atrasada(["KERNEL32.dll"], ["dwmapi.dll", "VCRUNTIME140.dll"])
        self.assertEqual(q.importacoes(dados), ["KERNEL32.dll", "dwmapi.dll", "VCRUNTIME140.dll"])

    def test_pacote_sem_runtime_do_compilador_reprova(self):
        with tempfile.TemporaryDirectory() as td:
            st = Path(td)
            (st / "inochi-creator.exe").write_bytes(pe_com_atrasada(["SDL2.dll", "KERNEL32.dll"], ["VCRUNTIME140.dll"]))
            (st / "SDL2.dll").write_bytes(pe_minimo(["KERNEL32.dll", "api-ms-win-crt-heap-l1-1-0.dll"]))
            (st / "ffmpeg").mkdir()
            (st / "ffmpeg/ffmpeg.exe").write_bytes(pe_minimo(["SDL2.dll"]))   # outra pasta: não vê a do editor
            r = q.dlls(st)
        self.assertEqual(len(r["erros"]), 2)
        self.assertTrue(any("vcruntime140" in e for e in r["erros"]))
        self.assertTrue(any("sdl2.dll (pedida por ffmpeg/ffmpeg.exe)" in e for e in r["erros"]))

    def test_pacote_completo_passa(self):
        with tempfile.TemporaryDirectory() as td:
            st = Path(td)
            (st / "inochi-creator.exe").write_bytes(pe_minimo(["SDL2.dll", "KERNEL32.dll"]))
            (st / "SDL2.dll").write_bytes(pe_minimo(["KERNEL32.dll"]))
            self.assertEqual(q.dlls(st)["erros"], [])


if __name__ == "__main__":
    unittest.main()
