"""F02 (rascunho): predefinições de física dentro do objetivo, estáveis e com nome reconhecido."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import f02_predefinicoes as m  # noqa: E402


class Predefinicoes(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_so_campos_do_inochi2d(self):
        doc = json.loads((ROOT / "docs/f02/predefinicoes.json").read_text(encoding="utf-8"))
        for c in m.PREDEFINICOES:
            self.assertEqual(sorted(m.no(c, 400)), sorted(doc["campos_inochi2d"]))

    def test_peca_maior_balanca_mais_devagar(self):
        for c in m.PREDEFINICOES:
            self.assertGreaterEqual(m.frequencia(c, 100), m.frequencia(c, 1600))

    def test_altura_fora_da_faixa(self):
        with self.assertRaises(ValueError):
            m.no("franja", 10)

    def test_replica_bate_com_a_conta(self):
        doc = json.loads((ROOT / "docs/f02/predefinicoes.json").read_text(encoding="utf-8"))
        for c, p in doc["predefinicoes"].items():
            self.assertLess(abs(p["replica"]["passa_pct"] - p["linear"]["passa_pct"]), 2.0, c)
            self.assertLessEqual(p["replica"]["passa_pct"], m.PREDEFINICOES[c]["objetivo"]["passa_max"], c)
            self.assertLessEqual(p["replica"]["assenta_s"], m.PREDEFINICOES[c]["objetivo"]["assenta_max"], c)
            self.assertEqual(p["no_400px"], m.no(c, 400), c)

    def test_mola_quica_mais_rapido_que_balanca(self):
        for c, p in m.PREDEFINICOES.items():
            if p["modelo"] == "mola":
                cfg = m.no(c, 2000)
                self.assertGreaterEqual(cfg["frequency"], 1.5 * m.frequencia(c, 2000) - 1e-12)
                self.assertGreater(cfg["length_damping"], 0)


class Sugerir(unittest.TestCase):
    def test_nomes(self):
        casos = {"Front Hair L": "franja", "前髪": "franja", "cabelo_de_tras": "cabelo_longo",
                 "Ponytail": "rabo_de_cavalo", "rabo de cavalo": "rabo_de_cavalo", "Cat ear L": "orelha_animal",
                 "猫耳": "orelha_animal", "Tail": "cauda", "Laço": "fita", "Earring R": "pingente",
                 "Saia": "roupa", "Side hair": "cabelo_lado"}
        for nome, cat in casos.items():
            self.assertEqual(m.sugerir(nome), cat, nome)

    def test_sem_palpite(self):
        for nome in ("Ear L", "Orelha", "Olho", "Rosto", "Bowl"):
            self.assertIsNone(m.sugerir(nome), nome)


if __name__ == "__main__":
    unittest.main()
