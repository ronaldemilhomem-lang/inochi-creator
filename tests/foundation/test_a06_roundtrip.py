"""A06/QC05 e QC09: partes puras de tools/a06_roundtrip.py (o editor roda só no CI ou sob Xvfb)."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import a06_roundtrip as rt  # noqa: E402


def tga(width, height, pixels, rle=False, top_left=True):
    header = bytes([0, 0, 10 if rle else 2]) + bytes(9) + struct.pack("<HH", width, height) \
        + bytes([32, 0x28 if top_left else 0x08])
    if not rle:
        return header + pixels
    body = bytearray()
    for i in range(0, len(pixels), 4):  # um pacote de repetição por pixel
        body += bytes([0x80]) + pixels[i:i + 4]
    return header + bytes(body)


class RoundtripTests(unittest.TestCase):
    def test_tga_decoding_normalizes_rle_and_origin(self):
        rows = [bytes([1, 2, 3, 255]) * 2, bytes([9, 8, 7, 0]) * 2]
        top = rows[0] + rows[1]
        plain = rt.decode_tga(tga(2, 2, top))
        self.assertEqual(rt.decode_tga(tga(2, 2, top, rle=True)), plain)
        self.assertEqual(rt.decode_tga(tga(2, 2, rows[1] + rows[0], top_left=False)), plain)
        self.assertIsNone(rt.decode_tga(b"\x00\x00\x01" + bytes(20)))
        self.assertIsNone(rt.decode_tga(tga(2, 2, top)[:-1]))

    def test_meta_rule_accepts_only_sdk_normalization(self):
        before = {"name": "Q01 chibi-30", "version": "0.8.7", "artist": "x"}
        after = dict(before, version="v0.8.7", contact=None, reference=None, preservePixels=False)
        self.assertTrue(rt.meta_normalized_by_sdk(before, after))
        self.assertFalse(rt.meta_normalized_by_sdk(before, dict(after, artist="y")))
        self.assertFalse(rt.meta_normalized_by_sdk(before, dict(after, preservePixels=True)))
        empty = {"name": "", "version": "v0.7.2", "reference": ""}
        self.assertTrue(rt.meta_normalized_by_sdk(empty, {"name": None, "version": "v0.8.7", "reference": None,
                                                          "contact": None, "preservePixels": False}))
        self.assertFalse(rt.meta_normalized_by_sdk({"name": "Midori"}, {"name": None, "version": "v0.8.7",
                                                                         "contact": None, "reference": None,
                                                                         "preservePixels": False}))
        self.assertEqual(rt.used([5, 4294967295, -1, "x", 2], 6), [5, 2])
        allowed = [{"campo": "meta", "passo": "original_para_salvo_1", "fixtures": ["a.inx"],
                    "regra": "meta_normalizada_pelo_sdk", "justificativa": "j"}]
        diff = [{"campo": "meta", "antes": before, "depois": after}]
        self.assertEqual(len(rt.accepted(diff, allowed, "a.inx", "original_para_salvo_1")[0]), 1)
        self.assertEqual(len(rt.accepted(diff, allowed, "b.inx", "original_para_salvo_1")[1]), 1)
        self.assertEqual(len(rt.accepted(diff, allowed, "a.inx", "salvo_1_para_salvo_2")[1]), 1)

    def test_texture_changes_are_classified_by_alpha(self):
        header = struct.pack("<HHB", 2, 1, 4)
        hidden = rt.pixel_changes(header + bytes([10, 20, 30, 0, 100, 100, 100, 128]),
                                  header + bytes([0, 0, 0, 0, 101, 99, 100, 128]))
        self.assertEqual((hidden["rgb_sob_alfa_zero"], hidden["rgb_sob_alfa_parcial"]), (1, 1))
        self.assertTrue(rt.invisible_texture_change(hidden))
        opaque = rt.pixel_changes(header + bytes([0, 0, 0, 0, 110, 100, 100, 255]),
                                  header + bytes([0, 0, 0, 0, 100, 100, 100, 255]))
        self.assertFalse(rt.invisible_texture_change(opaque))
        alpha = rt.pixel_changes(header + bytes([0, 0, 0, 0, 1, 1, 1, 128]), header + bytes([0, 0, 0, 0, 1, 1, 1, 129]))
        self.assertFalse(rt.invisible_texture_change(alpha))
        far = rt.pixel_changes(header + bytes([0, 0, 0, 0, 100, 100, 100, 200]),
                               header + bytes([0, 0, 0, 0, 110, 100, 100, 200]))
        self.assertEqual(far["parcial_fora_do_arredondamento"], 1)
        self.assertTrue(rt.pixel_changes(header + bytes(8), struct.pack("<HHB", 1, 2, 4) + bytes(8))["dimensoes_diferentes"])

    def test_m13_comparison(self):
        a = bytes([10, 10, 10, 255]) * 256
        self.assertTrue(rt.compare_rgba(a, a, 16, 16)["aprovado"])
        nudged = bytearray(a)
        nudged[0] = 14
        self.assertTrue(rt.compare_rgba(a, bytes(nudged), 16, 16)["aprovado"])
        broken = bytearray(a)
        for p in range(0, 16 * 4 * 4, 4):  # 4 linhas inteiras muito diferentes
            broken[p] = 250
        self.assertFalse(rt.compare_rgba(a, bytes(broken), 16, 16)["aprovado"])
        self.assertFalse(rt.compare_rgba(a, a[:-4], 16, 16)["comparavel"])
        self.assertFalse(rt.compare_rgba(bytes(1024), bytes(1024), 16, 16)["aprovado"], "captura vazia")

    def test_qc09_verdicts(self):
        open_ok = {"acao": "abrir", "ok": True, "dialogos": []}
        state = {"acao": "estado", "projeto": "/p/chibi.inx", "nos": 31}
        refused = {"acao": "abrir", "ok": False, "dialogos": ["Invalid data"]}
        good = rt.qc09_verdict([open_ok, state, refused, state], "/p/chibi.inx")
        self.assertEqual((good["comportamento"], good["aprovado"]), ("recusou_com_mensagem", True))
        silent = rt.qc09_verdict([open_ok, state, dict(refused, dialogos=[]), state], "/p/chibi.inx")
        self.assertEqual(silent["comportamento"], "recusou_sem_mensagem")
        accepted = rt.qc09_verdict([open_ok, state, open_ok, dict(state, projeto="/x/bad.inx")], "/p/chibi.inx")
        self.assertEqual((accepted["comportamento"], accepted["aprovado"]), ("aceitou", False))
        self.assertEqual(rt.qc09_verdict([open_ok], "/p")["comportamento"], "incompleto")

    def test_qc06_poses_cover_neutral_limits_and_combination(self):
        params = [{"name": "X", "is_vec2": False, "min": [-1, -1], "max": [1, 1], "defaults": [0, 0]},
                  {"name": "XY", "is_vec2": True, "min": [-1, -2], "max": [1, 2], "defaults": [0, 0]}]
        found = rt.poses(params)
        self.assertEqual([p["pose"] for p in found], ["neutra", "X=min", "X=max", "XY=min", "XY=max", "combinacao_max"])
        self.assertEqual(found[1]["valores"], {"X": [-1.0, 0.0]}, "parâmetro 1D mantém o eixo Y no padrão")
        self.assertEqual(found[4]["valores"], {"XY": [1.0, 2.0]})
        self.assertEqual(found[5]["valores"], {"X": [1.0, 0.0], "XY": [1.0, 2.0]})
        self.assertEqual(len(rt.poses(params * 10, limit=12)), 1 + 2 * 12 + 1)
        steps = rt.pose_steps(found[:2], Path("/c"), "original")
        self.assertEqual([s["acao"] for s in steps],
                         ["esperar", "capturar", "parametro", "esperar", "capturar", "parametro"])
        self.assertEqual(steps[-1], {"acao": "parametro", "nome": "X", "valor": "neutro"})
        self.assertTrue(all(isinstance(v, float) for v in found[1]["valores"]["X"]), "JSON com float para o D")

    def test_dump_split_and_exit_code(self):
        crash, reports = rt.split_dumps({"inochi-creator-crashdump-1.txt", "inochi-creator-runtime-error-2.txt"})
        self.assertEqual((crash, reports), (["inochi-creator-crashdump-1.txt"], ["inochi-creator-runtime-error-2.txt"]))
        ok = {"comportamento": "recusou_com_mensagem", "arquivos_inalterados": True, "projeto_preservado": True}
        self.assertEqual(rt.exit_code({"qc05_aprovado": True, "qc09": [ok, dict(ok, comportamento="aceitou")]}), 0)
        self.assertEqual(rt.exit_code({"qc05_aprovado": True, "qc09": [dict(ok, comportamento="caiu")]}), 1)
        self.assertEqual(rt.exit_code({"qc05_aprovado": True, "qc09": [dict(ok, arquivos_inalterados=False)]}), 1)
        self.assertEqual(rt.exit_code({"qc05_aprovado": False, "qc09": []}), 1)
        self.assertEqual(rt.exit_code({"qc05_aprovado": True, "qc09": [], "qc06": [{"abre_e_responde": False}]}), 1)
        self.assertEqual(rt.exit_code({"qc05_aprovado": True, "qc09": [], "qc06": [{"abre_e_responde": True}]}), 0)


if __name__ == "__main__":
    unittest.main()
