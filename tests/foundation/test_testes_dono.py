"""Pacote único de testes do dono: montagem, conferência dos executáveis, tradução e roteiro."""
from __future__ import annotations

import ast
import base64
import gettext
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import testes_app as ta  # noqa: E402
import testes_dono as td  # noqa: E402

COMMIT = "a" * 40


class TestesDono(unittest.TestCase):
    def setUp(self) -> None:
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.base = Path(self._t.name)
        self.origem = {k: self.base / k for k in td.PASTAS}
        for k, nomes in td.OBRIGATORIOS.items():
            for n in nomes:
                p = self.origem[k] / n
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(n.encode())
        exe = self.origem["editor"] / "inochi-creator.exe"
        (self.origem["editor"] / "MANIFESTO.json").write_text(json.dumps(
            {"commit": COMMIT, "arquivos": {exe.name: {"sha256": td.sha256(exe)}}}), encoding="utf-8")
        for k, nome in td.REGISTROS.items():
            e = self.origem[k] / "programa" / "inochi-creator-automacao.exe"
            # o PowerShell do CI grava com BOM
            (self.origem[k] / nome).write_text(json.dumps(
                {"commit": COMMIT, "executaveis_sha256": {e.name: td.sha256(e)}}), encoding="utf-8-sig")

    def test_monta_o_programa_com_tudo_dentro(self) -> None:
        saida = self.base / "saida"
        r = td.montar(self.origem, COMMIT, saida)
        self.assertEqual(r["erros"], [])
        # na raiz só o que a pessoa abre
        self.assertEqual(sorted(p.name for p in saida.iterdir()), [td.ABRIR, "LEIA-PRIMEIRO.txt", "arquivos"])
        for k, nomes in td.OBRIGATORIOS.items():
            for n in nomes:
                self.assertTrue((saida / td.MIOLO / td.PASTAS[k] / n).is_file(), n)
        self.assertEqual(json.loads((saida / td.MIOLO / "pacote.json").read_text(encoding="utf-8")), {"commit": COMMIT})
        self.assertTrue((saida / td.MIOLO / "testes.pyw").is_file())
        bruto = (saida / td.ABRIR).read_bytes()
        self.assertEqual(bruto.count(b"\n"), bruto.count(b"\r\n"))
        self.assertIn(b"arquivos\\testes.pyw", bruto)
        roteiro = (saida / "LEIA-PRIMEIRO.txt").read_text(encoding="utf-8-sig")
        for texto in (td.ABRIR, ta.FINAL, "arquivos\\1-editor", "O notebook já está limpo"):
            self.assertIn(texto, roteiro)

    def test_conferencia_leva_todos_os_modulos(self) -> None:
        vistos, fila = set(), ["testes_conferencia.py"]
        while fila:
            nome = fila.pop()
            if nome in vistos:
                continue
            vistos.add(nome)
            for n in ast.walk(ast.parse((ROOT / "tools" / nome).read_text(encoding="utf-8"))):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
                fila += [f"{m}.py" for m in mods if (ROOT / "tools" / f"{m}.py").is_file()]
        self.assertEqual(vistos, set(td.CONFERENCIA))

    def test_recusa_outro_commit_e_executavel_trocado(self) -> None:
        self.assertFalse(td.montar(self.origem, "b" * 40, self.base / "s")["aprovado"])
        (self.origem["q13"] / "programa" / "inochi-creator-automacao.exe").write_bytes(b"outro")
        self.assertEqual(td.montar(self.origem, COMMIT, self.base / "s")["erros"],
                         ["q13: inochi-creator-automacao.exe diferente do registro"])

    def test_recusa_pasta_incompleta(self) -> None:
        (self.origem["p19"] / "medir.py").unlink()
        self.assertEqual(td.montar(self.origem, COMMIT, self.base / "s")["erros"], ["p19: falta medir.py"])

    def test_traducao_do_editor(self) -> None:
        textos = td.ler_po((ROOT / "tl" / "pt-BR.po").read_text(encoding="utf-8"))
        t = gettext.GNUTranslations(io.BytesIO(td.montar_mo(textos)))
        self.assertEqual(t.gettext("Modeling"), "Modelagem")
        self.assertEqual(t.gettext("LANG_NAME"), "Brasileiro")
        # os itens citam os rótulos que a pessoa vê na tela
        roteiro = td.ROTEIRO.with_name("itens.json").read_text(encoding="utf-8")
        for rotulo in ("View", "Reset Layout", "Help", "Keyboard Shortcuts", "Model", "Puppet Recovery",
                       "Regenerate Node IDs", "Rigging", "Live", "Export", "Video", "Restore"):
            self.assertIn(t.gettext(rotulo), roteiro)

    def test_po_pula_fuzzy_e_junta_linhas(self) -> None:
        po = 'msgid ""\nmsgstr "X: 1\\n"\n\n#, fuzzy\nmsgid "a"\nmsgstr "b"\n\nmsgid ""\n"c"\n"d"\nmsgstr "e\\"f"\n'
        self.assertEqual(td.ler_po(po), {"": "X: 1\n", "cd": 'e"f'})


class ProgramaDeTestes(unittest.TestCase):
    def setUp(self) -> None:
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.pasta = Path(self._t.name)
        self.teste = {"id": "q13", "resultado": "resultado-q13.json"}

    def esperar(self, cond) -> None:
        fim = time.monotonic() + 20
        while not cond():
            self.assertLess(time.monotonic(), fim, "não terminou a tempo")
            time.sleep(0.05)

    def test_pergunta_resposta_e_fim(self) -> None:
        codigo = "print('Olá'); r = input('Ficou na tomada? '); print('ouvi', r); raise SystemExit(3)"
        e = ta.Execucao([sys.executable, "-c", codigo], self.pasta)
        texto = []

        def perguntou() -> bool:
            texto.append(e.novidades())
            return e.pergunta() == "Ficou na tomada?"
        self.esperar(perguntou)
        e.responder("não")
        self.esperar(lambda: texto.append(e.novidades()) or e.fim() is not None)
        self.assertEqual(e.fim(), 3)
        self.assertEqual("".join(texto), "Olá\nFicou na tomada? ouvi não\n")

    def test_parar_encerra_o_teste(self) -> None:
        e = ta.Execucao([sys.executable, "-c", "import time; time.sleep(60)"], self.pasta)
        e.parar()
        self.assertIsNotNone(e.proc.poll())

    def test_situacao(self) -> None:
        feito = {"testes": {"q13": {"codigo": 0}}}
        self.assertEqual(ta.situacao(self.teste, {}, self.pasta, None), "nao")
        self.assertEqual(ta.situacao(self.teste, {}, self.pasta, "q13"), "rodando")
        self.assertEqual(ta.situacao(self.teste, feito, self.pasta, None), "parou")
        ta.gravar_json(self.pasta / "resultado-q13.json", {"parcial": True})
        self.assertEqual(ta.situacao(self.teste, feito, self.pasta, None), "parou")
        ta.gravar_json(self.pasta / "resultado-q13.json", {"parcial": False})
        self.assertEqual(ta.situacao(self.teste, feito, self.pasta, None), "terminou")
        self.assertEqual(ta.situacao(self.teste, {"testes": {"q13": {"codigo": 1}}}, self.pasta, None), "falhas")

    def test_repetir_nao_apaga_o_anterior(self) -> None:
        for i in range(3):
            ta.guardar_anterior(self.pasta, ["r.json"])
            (self.pasta / "r.json").write_text(str(i), encoding="utf-8")
        self.assertEqual({p.name: p.read_text(encoding="utf-8") for p in self.pasta.iterdir()}, {"r-1.json": "0", "r-2.json": "1", "r.json": "2"})

    def test_arquivo_unico_junta_tudo_sem_nome_de_usuario(self) -> None:
        ta.gravar_json(self.pasta / "resultado-q13.json", {"erro": "C:\\Users\\Fulano de Tal\\x.log"})
        (self.pasta / "falha-q13.txt").write_text("em C:/Users/Fulano/y", encoding="utf-8")
        (self.pasta / "falha-q13.dmp").write_bytes(b"MDMP" * 10)
        grupos = [{"itens": [{"id": "a", "titulo": "A"}, {"id": "b", "titulo": "B"}]}]
        r = ta.juntar(self.pasta, {"itens": {"a": {"resposta": "falhou", "nota": "sumiu"}}}, grupos, [self.teste], COMMIT)
        self.assertNotIn("Fulano", json.dumps(r))
        self.assertEqual(r["editor"]["itens"][0]["nota"], "sumiu")
        self.assertEqual(r["editor"]["itens"][1]["resposta"], "sem_resposta")
        self.assertEqual(r["testes"]["q13"]["resultado"]["erro"], "C:\\Users\\*\\x.log")
        self.assertEqual(zlib.decompress(base64.b64decode(r["falha_q13_dmp_zlib_base64"])), b"MDMP" * 10)

    def test_itens_com_id_unico_e_texto(self) -> None:
        itens = [i for g in json.loads(td.ROTEIRO.with_name("itens.json").read_text(encoding="utf-8")) for i in g["itens"]]
        self.assertEqual(len({i["id"] for i in itens}), len(itens))
        self.assertIn(f"faz {len(itens)} itens", td.ROTEIRO.read_text(encoding="utf-8"))
        self.assertTrue(all(i["titulo"] and i["como"] for i in itens))


if __name__ == "__main__":
    unittest.main()
