import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import q11_gpu as q11  # noqa: E402

MAPA = {"glClear": {"exige": "1.1"}, "glDrawElementsBaseVertex": {"exige": "3.2"},
        "glBindSampler": {"exige": "3.3"}, "glBegin": {"exige": "obsoleta"},
        "glBlendBarrierKHR": {"exige": "extensao", "has": "hasKHRBlendEquationAdvancedCoherent"}}


def c(f, ctx):
    return {"funcao": f, "arquivo": "x.d", "linha": 9, "contexto": ctx + "\n" + f + "();"}


class Q11Tests(unittest.TestCase):
    def test_versao_acima_sem_conferir_e_achado(self):
        a = q11.classificar([c("glBindSampler", "")], MAPA)
        self.assertEqual(a[0]["tipo"], "acima_do_contexto")
        self.assertIn("3.2", a[0]["risco"])
        a = q11.classificar([c("glDrawElementsBaseVertex", "")], MAPA)
        self.assertIn("3.1", a[0]["risco"])

    def test_conferencia_de_versao_tem_de_cobrir(self):
        self.assertEqual(q11.classificar([c("glBindSampler", "if (g_GlVersion >= 330)")], MAPA), [])
        # conferir 3.2 não cobre uma função de 3.3
        self.assertTrue(q11.classificar([c("glBindSampler", "if (g_GlVersion >= 320)")], MAPA))
        self.assertEqual(q11.classificar([c("glDrawElementsBaseVertex", "if (g_GlVersion >= 320)")], MAPA), [])

    def test_extensao_com_has_ou_apelido(self):
        self.assertTrue(q11.classificar([c("glBlendBarrierKHR", "")], MAPA))
        self.assertEqual(q11.classificar([c("glBlendBarrierKHR", "if (hasKHRBlendEquationAdvancedCoherent())")], MAPA), [])
        self.assertEqual(q11.classificar([c("glBlendBarrierKHR", "if (inAdvancedBlending && !inAdvancedBlendingCoherent)")],
                                         MAPA), [])

    def test_obsoleta_desconhecida_e_palavras(self):
        tipos = [a["tipo"] for a in q11.classificar([c("glBegin", ""), c("glFoo", ""), c("glTF", ""), c("glClear", "")], MAPA)]
        self.assertEqual(tipos, ["obsoleta", "desconhecida"])

    def test_chamadas_ignora_comentario_e_metodo(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.d").write_text("// glClear(0);\nfoo.glClear(1);\nglClear(2); // glBegin()\n", encoding="utf-8")
            cs = q11.chamadas([d], d)
        self.assertEqual([(x["funcao"], x["linha"]) for x in cs], [("glClear", 3)])

    def test_mapa_le_versao_extensao_e_obsoleta(self):
        with tempfile.TemporaryDirectory() as td:
            b = Path(td) / "i2d-opengl" / "source" / "bindbc" / "opengl" / "bind"
            for sub in ("arb", "khr", "dep"):
                (b / sub).mkdir(parents=True)
            (b / "gl33.d").write_text('lib.bindGLSymbol(cast(void**)&glVertexAttribDivisor, "x");', encoding="utf-8")
            (b / "arb" / "core_33.d").write_text('bool hasARBSamplerObjects() { }\nlib.bindGLSymbol(cast(void**)&glBindSampler, "x");',
                                                  encoding="utf-8")
            (b / "khr" / "khr_01.d").write_text('bool hasKHRBlendEquationAdvanced() {}\n'
                                                'lib.bindGLSymbol(cast(void**)&glBlendBarrierKHR, "x");', encoding="utf-8")
            (b / "dep" / "dep11.d").write_text('lib.bindGLSymbol(cast(void**)&glBegin, "x");', encoding="utf-8")
            mp = q11.mapa(Path(td))
        self.assertEqual(mp["glVertexAttribDivisor"]["exige"], "3.3")
        self.assertEqual(mp["glBindSampler"], {"exige": "3.3", "ou_extensao": "hasARBSamplerObjects", "arquivo": "arb/core_33.d"})
        self.assertEqual(mp["glBlendBarrierKHR"]["has"], "hasKHRBlendEquationAdvanced")
        self.assertEqual(mp["glBegin"]["exige"], "obsoleta")

    def test_conferir_novo_e_sobra(self):
        inv = {"editor": {"achados": [{"tipo": "obsoleta", "funcao": "glBegin", "onde": "source/a.d:3"}]}}
        with tempfile.TemporaryDirectory() as td:
            k = Path(td) / "c.json"
            k.write_text(json.dumps({"achados": {}}), encoding="utf-8")
            with mock.patch.object(q11, "CONHECIDOS", k):
                self.assertEqual(len(q11.conferir(inv)), 1)
                k.write_text(json.dumps({"achados": {"obsoleta:glBegin:source/a.d": {}}}), encoding="utf-8")
                self.assertEqual(q11.conferir(inv), [])
                k.write_text(json.dumps({"achados": {"obsoleta:glBegin:source/a.d": {}, "obsoleta:glEnd:source/b.d": {}}}),
                             encoding="utf-8")
                self.assertEqual(len(q11.conferir(inv)), 1)

    def test_repositorio_sem_achado_novo(self):
        # o mapa versionado cobre o que o editor chama hoje
        inv = q11.inventario(None)
        self.assertEqual(q11.conferir(inv), [])
        self.assertGreater(inv["editor"]["resumo"]["funcoes_usadas"], 50)


if __name__ == "__main__":
    unittest.main()
