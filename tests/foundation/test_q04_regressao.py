"""Q04: o portão de divergências contra o upstream, num repositório git de mentira, e os
detectores de trechos só da automação. Só biblioteca padrão e git."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import q04_regressao as q  # noqa: E402


class Detectores(unittest.TestCase):
    def test_bloco_e_linha_de_automacao(self):
        linhas = ["version (InAutomation) import x;", "", "version (InAutomation) {", "    void f() {", "    }", "}",
                  "int y = 1;", "version (InAutomation)", "{", "  g();", "}"]
        self.assertEqual(q.blocos_automacao(linhas),
                         [True, False, True, True, True, True, False, True, True, True, True])

    def test_configuracao_de_automacao_no_sdl(self):
        linhas = ['configuration "win32-automacao" {', '\tversions "InAutomation"', "}", 'dflags "-x"']
        self.assertEqual(q.blocos_config_automacao(linhas), [True, True, True, False])

    def test_comentario(self):
        self.assertTrue(q.comentario("  // nota"))
        self.assertTrue(q.comentario("/// doc"))
        self.assertFalse(q.comentario("x = 1; // nota"))


@unittest.skipIf(shutil.which("git") is None, "sem git")
class Portao(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        self.g("init", "-q")
        self.g("config", "user.email", "t@t")
        self.g("config", "user.name", "t")
        (self.r / "source").mkdir()
        (self.r / "source/a.d").write_text("void a() {\n    b();\n}\n", encoding="utf-8")
        (self.r / "source/c.d").write_text("int c;\n", encoding="utf-8")
        self.g("add", "-A")
        self.g("commit", "-qm", "base")
        self.base = self.g("rev-parse", "HEAD").strip()
        (self.r / "BASE.lock").write_text(json.dumps({"creator": {"commit": self.base}}), encoding="utf-8")
        self.antiga = q.RAIZ
        q.RAIZ = self.r
        self.addCleanup(setattr, q, "RAIZ", self.antiga)

    def g(self, *a):
        return subprocess.run(["git", *a], cwd=self.r, check=True, capture_output=True, text=True).stdout

    def commit(self):
        self.g("add", "-A")
        self.g("commit", "-qm", "x")

    def registro(self, d):
        p = self.r / "div.json"
        p.write_text(json.dumps({"divergencias": d}), encoding="utf-8")
        return p

    def test_so_automacao_passa_sem_registro(self):
        (self.r / "source/a.d").write_text("version (InAutomation) import auto;\nvoid a() {\n    b();\n"
                                           "    version (InAutomation) passo();\n}\n// nota nova\n", encoding="utf-8")
        (self.r / "source/auto.d").write_text("module auto;\nversion (InAutomation):\nvoid passo() {}\n", encoding="utf-8")
        self.commit()
        rel = q.estatico(self.base, self.registro({}))
        self.assertTrue(rel["aprovado"], rel["problemas"])
        self.assertEqual(rel["so_automacao"], ["source/a.d", "source/auto.d"])

    def test_mudanca_sem_revisao_reprova_e_com_revisao_passa(self):
        (self.r / "source/c.d").write_text("int c = 2;\n", encoding="utf-8")
        self.commit()
        rel = q.estatico(self.base, self.registro({}))
        self.assertFalse(rel["aprovado"])
        self.assertIn("não está em divergencias.json", rel["problemas"][0])
        h = rel["arquivos"]["source/c.d"]["sha256"]
        rel = q.estatico(self.base, self.registro({"source/c.d": {"sha256": h, "motivo": "m", "origem": "o"}}))
        self.assertTrue(rel["aprovado"], rel["problemas"])
        # mexer de novo no mesmo arquivo muda o hash e volta a reprovar
        (self.r / "source/c.d").write_text("int c = 3;\n", encoding="utf-8")
        self.commit()
        rel = q.estatico(self.base, self.registro({"source/c.d": {"sha256": h}}))
        self.assertIn("mudou desde a revisão", rel["problemas"][0])

    def test_registro_velho_reprova(self):
        rel = q.estatico(self.base, self.registro({"source/c.d": {"sha256": "x"}}))
        self.assertIn("não diverge mais", rel["problemas"][0])


class RegistroReal(unittest.TestCase):
    def test_todas_com_motivo_e_origem(self):
        reg = json.loads((ROOT / "docs/q04/divergencias.json").read_text(encoding="utf-8"))["divergencias"]
        self.assertTrue(reg)
        for k, v in reg.items():
            self.assertEqual(len(v["sha256"]), 64, k)
            self.assertTrue(v["motivo"] and v["origem"], k)


class Invalidos(unittest.TestCase):
    def test_mesma_queda_nos_dois_e_achado_do_upstream(self):
        r = q.reacao_invalido({"upstream": "saiu_3221225477", "fork": "saiu_3221225477"},
                              {"upstream": ["a.txt"], "fork": ["b.txt"]})
        self.assertTrue(r["aprovado"])
        self.assertEqual(r["achados_do_upstream"], ["A06-QC09-RELATORIO"])

    def test_abre_nos_dois(self):
        r = q.reacao_invalido({"upstream": "aberto", "fork": "aberto"}, {})
        self.assertTrue(r["aprovado"])
        self.assertEqual(r["achados_do_upstream"], ["Q02-SER-VALIDA"])

    def test_so_o_fork_cai_reprova(self):
        r = q.reacao_invalido({"upstream": "saiu_1", "fork": "saiu_1"}, {"fork": ["b.txt"]})
        self.assertFalse(r["aprovado"])

    def test_estado_diferente_reprova(self):
        self.assertFalse(q.reacao_invalido({"upstream": "saiu_1", "fork": "aberto"}, {})["aprovado"])


if __name__ == "__main__":
    unittest.main()
