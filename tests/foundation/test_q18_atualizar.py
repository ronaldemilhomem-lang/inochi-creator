"""Q18: versões que diferem, lista do que cada versão pôs, sobras e o que tem de ser preservado.
Só biblioteca padrão; instalar e abrir o editor ficam no passo do CI no Windows."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import j06_instalador as j6  # noqa: E402
import q18_atualizar as q18  # noqa: E402


def staging(d: Path) -> Path:
    st = d / "stage"
    (st / "licencas").mkdir(parents=True)
    for rel in ("inochi-creator.exe", "SDL2.dll", "licencas/LICENSE.txt"):
        (st / rel).write_bytes(rel.encode())
    (st / "MANIFESTO.json").write_text(json.dumps({"nome": j6.NOME, "versao": "x", "arquivos": j6.listar(st)}),
                                       encoding="utf-8")
    return st


class Regras(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(q18.conferir(), [])

    def test_lista_tem_tudo_que_o_instalador_poe(self):
        with tempfile.TemporaryDirectory() as d:
            st = staging(Path(d))
            hashes = j6.listar(st)
            self.assertIn(j6.LISTA, hashes)
            self.assertNotIn("MANIFESTO.json", hashes)
            lista = q18.lista_instalada(st)
            self.assertEqual(sorted(lista), sorted(set(hashes) | {"MANIFESTO.json"}))
            # rodar de novo não duplica nem muda
            self.assertEqual(j6.listar(st), hashes)

    def test_script_inno_apaga_a_lista_antes_de_copiar(self):
        with tempfile.TemporaryDirectory() as d:
            iss = j6.script_inno(staging(Path(d)), "1.0")
            self.assertIn("[Code]", iss)
            self.assertIn("if CurStep <> ssInstall then Exit;", iss)
            self.assertIn("LoadStringsFromFile(Base + 'ARQUIVOS.txt', Lista)", iss)


class Passos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.st = staging(d)
        q18.versoes(self.st, d / "v", compilar=False)
        self.antiga = json.loads((d / "v/antiga/staging/MANIFESTO.json").read_text(encoding="utf-8"))
        self.nova = json.loads((d / "v/nova/staging/MANIFESTO.json").read_text(encoding="utf-8"))
        # "instalado" = cópia da nova, com o que o Inno e a pessoa põem
        import shutil
        self.dest = d / "inst"
        shutil.copytree(d / "v/nova/staging", self.dest)
        (self.dest / "unins000.exe").write_bytes(b"u")
        (self.dest / "unins000.dat").write_bytes(b"u")
        self.usuario = self.dest / "anotacoes do usuario.txt"
        self.usuario.write_text("x", encoding="utf-8")
        self.cfg = d / "settings.json"
        self.cfg.write_text(json.dumps({"hasDoneQuickSetup": True, **q18.MARCA, "lang": "pt_BR"}), encoding="utf-8")
        self.proj = d / "meu projeto.inx"
        self.proj.write_bytes(b"projeto")
        self.sha = q18.sha256(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def passo(self, manifesto):
        return q18.conferir_passo(self.dest, manifesto, self.cfg, self.proj, self.sha, self.usuario)

    def test_versoes_diferem_como_de_verdade(self):
        self.assertIn(q18.SO_NA_ANTIGA, self.antiga["arquivos"])
        self.assertNotIn(q18.SO_NA_ANTIGA, self.nova["arquivos"])
        self.assertIn(q18.SO_NA_NOVA, self.nova["arquivos"])
        self.assertNotEqual(self.antiga["arquivos"][j6.LISTA], self.nova["arquivos"][j6.LISTA])

    def test_nova_limpa_passa(self):
        r = self.passo(self.nova)
        self.assertEqual(r["erros"], [])
        self.assertEqual(r["versao_na_pasta"], q18.NOVA)

    def test_sobra_da_outra_versao_reprova(self):
        (self.dest / q18.SO_NA_ANTIGA).write_text("velho", encoding="utf-8")
        r = self.passo(self.nova)
        self.assertEqual(r["sobras"], [q18.SO_NA_ANTIGA])
        self.assertTrue(any("sobrou" in e for e in r["erros"]))

    def test_versao_errada_na_pasta(self):
        r = self.passo(self.antiga)
        self.assertTrue(any("versão na pasta" in e for e in r["erros"]))
        self.assertTrue(any("faltou" in e for e in r["erros"]))

    def test_configuracao_e_projeto(self):
        self.cfg.write_text(json.dumps({"hasDoneQuickSetup": True}), encoding="utf-8")
        self.assertTrue(any("chave" in e for e in self.passo(self.nova)["erros"]))
        self.cfg.write_text(json.dumps({**q18.MARCA}), encoding="utf-8")
        self.assertTrue(any("padrão" in e for e in self.passo(self.nova)["erros"]))
        self.cfg.unlink()
        self.assertTrue(any("ilegível" in e for e in self.passo(self.nova)["erros"]))
        self.cfg.write_text(json.dumps({"hasDoneQuickSetup": True, **q18.MARCA}), encoding="utf-8")
        self.proj.write_bytes(b"outro")
        self.assertTrue(any("projeto" in e for e in self.passo(self.nova)["erros"]))
        self.proj.write_bytes(b"projeto")
        self.usuario.unlink()
        self.assertTrue(any("usuário" in e for e in self.passo(self.nova)["erros"]))


if __name__ == "__main__":
    unittest.main()
