"""B02: o mapa de menus cobre o editor, não repete atalho e todo item tem ação."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import b02_menus as m  # noqa: E402


def doc():
    return json.loads(m.MENUS.read_text(encoding="utf-8"))


class Menus(unittest.TestCase):
    def test_mapa_real_ok_e_md_em_dia(self):
        self.assertEqual(m.main(["check"]), 0)

    def test_atalho_repetido(self):
        d = doc(); d["itens"][1]["atalho"] = d["itens"][0]["atalho"]
        self.assertTrue(any("já é de" in e for e in m.conferir(d)))

    def test_atalho_diferente_do_editor(self):
        d = doc(); d["itens"][0]["atalho"] = "Ctrl+Alt+N"
        self.assertTrue(any("no editor" in e for e in m.conferir(d)))

    def test_item_sem_acao_ou_menu_fora_do_plano(self):
        d = doc(); d["itens"][0]["acao"] = ""
        self.assertTrue(any("sem acao" in e for e in m.conferir(d)))
        d = doc(); d["itens"][0]["menu"] = "Ferramentas"
        self.assertTrue(any("fora da lista" in e for e in m.conferir(d)))

    def test_item_do_editor_esquecido(self):
        d = doc(); d["itens"] = [i for i in d["itens"] if i["id"] != "rig.pares"]
        self.assertTrue(any("rig.pares" in e for e in m.conferir(d)))
        d = doc(); d["removidos"] = [r for r in d["removidos"] if r["rotulo"] != "Merge"]
        self.assertTrue(any("Merge" in e for e in m.conferir(d)))

    def test_rotulo_inventado_e_etapa_inexistente(self):
        d = doc(); d["itens"][0]["origem"] = {"tipo": "existente", "rotulo": "Nao existe"}
        self.assertTrue(any("não existe em" in e for e in m.conferir(d)))
        d = doc(); d["itens"][0]["origem"] = {"tipo": "novo", "etapa": "Z99"}
        self.assertTrue(any("Z99" in e for e in m.conferir(d)))


if __name__ == "__main__":
    unittest.main()
