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


class Corrigido(unittest.TestCase):
    def test_patch_existe_e_so_mexe_no_parser(self):
        texto = p.PATCH.read_text(encoding="utf-8")
        self.assertEqual([l[6:] for l in texto.splitlines() if l.startswith("+++ ")], ["source/psd/parser.d"])
        codigo_novo = [l for l in texto.splitlines() if l.startswith("+") and not l[1:].lstrip().startswith("//")]
        self.assertNotIn("assert(0", "\n".join(codigo_novo))
        self.assertIn('-            default: assert(0, "Unsupported compression type.");', texto.splitlines())

    def test_corrigido_nao_espera_queda(self):
        self.assertEqual(p.CARACTERIZACAO_CORRIGIDO.keys(), p.CARACTERIZACAO.keys())
        self.assertNotIn("queda_zip", p.CARACTERIZACAO_CORRIGIDO.values())
        self.assertFalse(p.ACHADOS_GRUPOS_CORRIGIDO["queda_com_mascara"])
        # grupo oculto e Hue são do importador do editor: o patch do psd-d não muda isso
        self.assertEqual(p.ACHADOS_GRUPOS_CORRIGIDO["oculto_por_grupo_aparece"], p.ACHADOS_GRUPOS["oculto_por_grupo_aparece"])

    def test_pixels_dos_grupos(self):
        boa = {"name": "fundo", "width": 2, "height": 1, "rgba": p.pixels_grupos(2, 1, 1)}
        self.assertEqual(p.pixels_grupos(1, 1, 1), "01035cff")
        outras = [{"name": n, "width": 1, "height": 1, "rgba": p.pixels_grupos(1, 1, s)}
                  for n, s in p.SEMENTES_GRUPOS.items() if n != "fundo"]
        self.assertEqual(p.conferir_pixels_grupos({"layers": [boa] + outras}), [])
        ruim = dict(boa, rgba="00" * 8)
        self.assertEqual(p.conferir_pixels_grupos({"layers": [ruim] + outras[1:]}), sorted(["fundo", outras[0]["name"]]))


if __name__ == "__main__":
    unittest.main()
