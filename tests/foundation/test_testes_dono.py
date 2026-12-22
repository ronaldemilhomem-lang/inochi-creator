"""Pacote único de testes do dono: montagem, conferência dos executáveis, tradução e roteiro."""
from __future__ import annotations

import gettext
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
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

    def test_monta_as_tres_pastas_com_roteiro_e_lancadores(self) -> None:
        saida = self.base / "saida"
        r = td.montar(self.origem, COMMIT, saida)
        self.assertEqual(r["erros"], [])
        for k, nomes in td.OBRIGATORIOS.items():
            for n in nomes:
                self.assertTrue((saida / td.PASTAS[k] / n).is_file(), n)
        roteiro = (saida / "LEIA-PRIMEIRO.txt").read_text(encoding="utf-8-sig")
        for nome in td.LANCADORES:
            self.assertIn(nome, roteiro)
            bruto = (saida / nome).read_bytes()
            self.assertEqual(bruto.count(b"\n"), bruto.count(b"\r\n"))
        for pasta in td.PASTAS.values():
            self.assertIn(pasta, roteiro)
        for resultado in ("resultado-p19.json", "resultado-q13.json", "falha-q13.txt", "falha-q13.dmp"):
            self.assertIn(resultado, roteiro)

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
        # o roteiro cita os rótulos que a pessoa vê na tela
        roteiro = td.ROTEIRO.read_text(encoding="utf-8")
        for rotulo in ("View", "Reset Layout", "Help", "Keyboard Shortcuts", "Model", "Puppet Recovery",
                       "Regenerate Node IDs", "Rigging", "Live", "Export", "Video", "Settings", "Restore"):
            self.assertIn(t.gettext(rotulo), roteiro)

    def test_po_pula_fuzzy_e_junta_linhas(self) -> None:
        po = 'msgid ""\nmsgstr "X: 1\\n"\n\n#, fuzzy\nmsgid "a"\nmsgstr "b"\n\nmsgid ""\n"c"\n"d"\nmsgstr "e\\"f"\n'
        self.assertEqual(td.ler_po(po), {"": "X: 1\n", "cd": 'e"f'})


if __name__ == "__main__":
    unittest.main()
