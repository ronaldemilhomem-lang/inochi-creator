"""D01 (rascunho): papel e lado das camadas por nome e posição, com confirmação."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import d01_associar as m  # noqa: E402


class Palavras(unittest.TestCase):
    def test_normaliza(self):
        self.assertEqual(m.palavras("Sobrancelha_E"), ["sobrancelha", "e"])
        self.assertEqual(m.palavras("LeftEyebrow"), ["left", "eyebrow"])
        self.assertEqual(m.palavras("Mouth_Open_1"), ["mouth", "open", "1"])
        self.assertEqual(m.palavras("Pálpebra"), ["palpebra"])
        self.assertEqual(m.palavras("目 左"), ["目", "左"])


class Associar(unittest.TestCase):
    def test_nome_e_posicao_concordam(self):
        r = m.associar("Head/Eye_L", 600, 1000)
        self.assertEqual((r["papel"], r["lado"], r["confianca"]), ("olho", "esq", "alta"))
        self.assertIn("olho.abrir", r["parametros"])
        self.assertEqual(r["alvo"], "olho_esq")

    def test_lado_e_do_personagem(self):
        # à esquerda de quem olha = lado direito do personagem
        r = m.associar("Rosto/Olho", 380, 1000)
        self.assertEqual(r["lado"], "dir")
        self.assertTrue(r["confirmar"])

    def test_conflito_pede_confirmacao(self):
        r = m.associar("Eye_L", 300, 1000)
        self.assertEqual(r["confianca"], "baixa")
        self.assertIn("nome e posição discordam", r["motivos"])

    def test_especifico_antes_do_geral(self):
        self.assertEqual(m.associar("Head/Iris_R", 400, 1000)["papel"], "iris")
        self.assertEqual(m.associar("Hair/Front Hair")["papel"], "cabelo_frente")
        self.assertEqual(m.associar("髪/後ろ髪")["papel"], "cabelo_tras")

    def test_papel_do_grupo_e_media(self):
        r = m.associar("Eye L/ArtMesh12", 600, 1000)
        self.assertEqual((r["papel"], r["lado"], r["confianca"]), ("olho", "esq", "media"))

    def test_sem_papel(self):
        r = m.associar("Layer 12", 500, 1000)
        self.assertIsNone(r["papel"])
        self.assertTrue(r["confirmar"])

    def test_palavra_a_mais_derruba_confianca(self):
        # "hairband" só bate com "hair" pelo começo: não pode sair com confiança alta
        self.assertNotEqual(m.associar("Hairband")["confianca"], "alta")
        self.assertNotEqual(m.associar("目のハイライト右", 400, 1000)["confianca"], "alta")


class Fixtures(unittest.TestCase):
    def test_meta_e_nenhum_erro_confiante(self):
        self.assertEqual(m.conferir(), [])
        r = m.avaliar()
        self.assertGreaterEqual(r["acerto"], 0.9)

    def test_erro_confiante_reprova(self):
        fix = [{"caminho": "Hair", "esperado": {"papel": "roupa", "lado": None}}]  # resposta errada de propósito
        self.assertTrue(any("confiança alta" in e for e in m.conferir(fix=fix)))


if __name__ == "__main__":
    unittest.main()
