"""P17 (psd-d): a comparação da montagem do editor com o PSD esperado."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p17_psdd as p  # noqa: E402


def no(caminho, grupo=False, mistura="Normal", editor=True, psd=True, comp=False, masc=0, mistura_editor=None):
    return {"caminho": caminho, "grupo": grupo, "mistura_psd": mistura, "mistura_no_editor": mistura_editor or mistura,
            "visivel_no_editor": editor, "visivel_no_psd": psd, "vira_composite": comp, "mascaras": masc}


class Grupos(unittest.TestCase):
    def test_achados_saem_da_arvore(self):
        doc = {"arvore": [no("/G", True, editor=False, psd=False), no("/G/a", psd=False),
                          no("/b", mistura="Hue", mistura_editor="Normal"), no("/S", True, "Multiply", comp=True),
                          no("/m", masc=1)]}
        esp = [{"caminho": c, "grupo": g, "mistura_psd": m} for c, g, m in
               [("/G", True, "normal"), ("/G/a", False, "normal"), ("/b", False, "hue"), ("/S", True, "multiply"),
                ("/m", False, "normal")]]
        r = p.comparar_grupos(doc, esp)
        self.assertEqual(r["oculto_por_grupo_aparece"], ["/G/a"])
        self.assertEqual(r["mistura_perdida"], {"/b": "Hue"})
        self.assertEqual(r["composites"], ["/S"])
        self.assertEqual(r["mascaras"], ["/m"])
        self.assertEqual((r["faltando"], r["a_mais"], r["grupo_errado"], r["mistura_lida_errada"]), ([], [], [], []))

    def test_estrutura_errada(self):
        r = p.comparar_grupos({"arvore": [no("/x", True)]}, [{"caminho": "/x", "grupo": False, "mistura_psd": "screen"},
                                                             {"caminho": "/y", "grupo": False, "mistura_psd": "normal"}])
        self.assertEqual((r["grupo_errado"], r["mistura_lida_errada"], r["faltando"]), (["/x"], ["/x"], ["/y"]))

    def test_caracterizacao_cobre_os_seis_psds_do_piloto(self):
        self.assertEqual(len(p.CARACTERIZACAO), 6)
        self.assertEqual({v for k, v in p.CARACTERIZACAO.items() if "photoshopapi" in k}, {"queda_zip"})


if __name__ == "__main__":
    unittest.main()
