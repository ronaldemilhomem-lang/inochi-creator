"""H03 (rascunho): validar estrutura (referências, ciclos, valores, texturas)."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import h03_estrutura as m  # noqa: E402
import q01_fixtures as q1  # noqa: E402


class Estrutura(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_modelo_limpo_sem_problema(self):
        mod, tex = m._modelo()
        self.assertEqual(m.validar(mod, tex), [])

    def test_cada_estrago_tem_codigo_e_gravidade(self):
        for nome, codigo, estraga in m.mutacoes():
            mod, tex = m._modelo()
            estraga(mod, tex)
            probs = [p for p in m.validar(mod, tex) if p["codigo"] == codigo]
            self.assertTrue(probs, nome)
            for p in probs:
                self.assertIn(p["gravidade"], (m.ERRO, m.AVISO))
                self.assertTrue(p["onde"] and p["msg"])

    def test_nao_muda_o_modelo(self):
        mod, tex = m._modelo()
        m.mutacoes()[10][2](mod, tex)  # eixo repetido
        antes = copy.deepcopy(mod)
        m.validar(mod, tex)
        self.assertEqual(antes["param"], mod["param"])

    def test_arquivo_lixo(self):
        self.assertEqual([p["codigo"] for p in m.validar_arquivo(b"nada")], ["A01"])

    def test_arquivo_cli_falha_com_erro(self):
        import tempfile
        mod, tex = q1.make_model("cli", 5, 0.4)
        mod["param"][0]["bindings"][0]["node"] = 31337
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "x.inx"
            arq.write_bytes(q1.pack_model(mod, tex))
            self.assertEqual(m.main([str(arq)]), 1)


h3 = m

class ModelosReais(unittest.TestCase):
    """achados na Aka (exemplo oficial): textura > 64 KB, zSort, malha com sobreposição, UV um pouco fora."""

    def test_textura_grande_abre(self):
        import struct
        m, tex = h3.q1.make_model("grande", 5, 0.4)
        L = A = 200
        tga = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, L, A, 32, 0x28) + bytes(L * A * 4)
        tex[0] = tga   # 160 KB, acima do limite do corpus da Q01
        dados = h3.q1.pack_model(m, tex)
        puppet, texturas = h3.ler_puppet(dados)
        self.assertEqual(len(texturas), len(tex))
        self.assertFalse([x for x in h3.validar_arquivo(dados) if x["codigo"] == "A01"])

    def test_zsort_e_alpha_threshold_sao_alvos(self):
        m, t = h3._modelo()
        parte = h3._partes(m)[0]
        for alvo in ("zSort", "alphaThreshold"):
            m["param"][0]["bindings"].append({"node": parte["uuid"], "param_name": alvo, "values": [[0.0]], "isSet": [[True]]})
        self.assertFalse([x for x in h3.validar(m, t) if x["codigo"] == "V07"])

    def test_uv_pouco_fora_nao_avisa(self):
        m, t = h3._modelo()
        h3._partes(m)[0]["mesh"]["uvs"][0] = -0.05
        self.assertFalse([x for x in h3.validar(m, t) if x["codigo"] == "T05"])

    def test_sobreposicao_e_aviso(self):
        m, t = h3._modelo()
        mesh = h3._partes(m)[0]["mesh"]
        mesh["indices"] = list(mesh["indices"]) + list(mesh["indices"][:3])   # triângulo repetido por cima
        cods = {(x["codigo"], x["gravidade"]) for x in h3.validar(m, t)}
        self.assertNotIn(("V08", h3.ERRO), cods)


if __name__ == "__main__":
    unittest.main()
