"""E01 (rascunho): guarda estática do isolamento do estado OpenGL da referência 3D."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import e01_estado as m  # noqa: E402

FONTE = m.PADRAO.read_text(encoding="utf-8")


def erros_com(trocar_de, trocar_para):
    assert trocar_de in FONTE, trocar_de
    return m.auditar(FONTE.replace(trocar_de, trocar_para, 1))["erros"]


class Prototipo(unittest.TestCase):
    def test_render_da_p10_passa(self):
        r = m.auditar(FONTE)
        self.assertEqual(r["erros"], [])
        self.assertIn("render", r["funcoes"])
        self.assertGreaterEqual(len(r["funcoes"]["render"]["estados"]), 18)
        self.assertIn("capi:GL_BLEND", r["funcoes"]["render"]["estados"])

    def test_conferir_inteiro(self):
        self.assertEqual(m.conferir(), [])


class Mutacoes(unittest.TestCase):
    def test_sem_devolver(self):
        e = erros_com("glClearDepth(clearDepth0);", "")
        self.assertTrue(any("DEPTH_CLEAR_VALUE: muda e não devolve" in x for x in e), e)

    def test_sem_ler_antes(self):
        e = erros_com("glGetIntegerv(GL_VIEWPORT, vp.ptr);", "")
        self.assertTrue(any("VIEWPORT: muda sem ler antes" in x for x in e), e)

    def test_ler_depois_de_mudar_nao_vale(self):
        src = FONTE.replace("glGetIntegerv(GL_VIEWPORT, vp.ptr);", "", 1)
        src = src.replace("glViewport(0, 0, largura, altura);",
                          "glViewport(0, 0, largura, altura);\n        glGetIntegerv(GL_VIEWPORT, vp.ptr);", 1)
        self.assertTrue(any("VIEWPORT: muda sem ler antes" in x for x in m.auditar(src)["erros"]))

    def test_estado_novo_sem_guarda(self):
        e = erros_com("glDisable(GL_BLEND);", "glDisable(GL_BLEND);\n        glBlendFunc(GL_ONE, GL_ZERO);")
        self.assertTrue(any("BLEND_FUNC: muda sem ler antes" in x for x in e), e)

    def test_indices_do_blend(self):
        e = erros_com("foreach (i; 0 .. 3) blendi0[i] = glIsEnabledi(GL_BLEND, i);", "")
        self.assertTrue(any("capi:GL_BLEND" in x for x in e), e)

    def test_chamada_desconhecida_reprova(self):
        e = erros_com("glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);",
                      "glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);\n        glHint(GL_LINE_SMOOTH_HINT, GL_NICEST);")
        self.assertTrue(any("glHint" in x and "não classificada" in x for x in e), e)

    def test_isentas_nao_contam(self):
        src = "void f() {\n glUniform1i(u, 1);\n glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);\n" \
              " glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo);\n}\n"
        r = m.auditar(src)
        self.assertEqual(r["erros"], [])
        self.assertEqual(r["funcoes"], {})


class Lacunas(unittest.TestCase):
    def test_lacuna_que_some_e_pega(self):
        doc = json.loads(m.LACUNAS.read_text(encoding="utf-8"))
        self.assertGreaterEqual(sum(g["prioridade"] == "alta" for g in doc["lacunas"]), 2)
        doc["lacunas"][0]["trecho"] = "não existe"
        self.assertTrue(m.b5.conferir(doc))


if __name__ == "__main__":
    unittest.main()
