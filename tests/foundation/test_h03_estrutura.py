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


if __name__ == "__main__":
    unittest.main()
