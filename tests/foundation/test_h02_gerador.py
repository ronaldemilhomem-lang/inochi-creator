"""H02 (rascunho): assistente de parâmetros com prévia e sem duplicar."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import h01_catalogo as h1  # noqa: E402
import h02_gerador as m  # noqa: E402


class Gerador(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_sem_camadas_nao_cria_nada(self):
        p = m.planejar([], [])
        self.assertEqual(p["resumo"]["criar"], 0)

    def test_so_olho_esquerdo(self):
        p = m.planejar([{"caminho": "olho esq/palpebra", "centro_x": 600, "largura": 1000}], [])
        criar = [l["ids"] for l in p["linhas"] if l["acao"] == "criar"]
        self.assertEqual(criar, [["olho_esq.abrir"]])

    def test_escolher_nada_nao_muda(self):
        p = m.planejar(m.CAMADAS, [])
        hist = []
        params, _ = m.aplicar(p, [], None, escolhidos=set(), historico=hist)
        self.assertEqual(params, [])
        self.assertEqual(hist, [])

    def test_ext_gravada_aponta_para_os_novos(self):
        p = m.planejar(m.CAMADAS, [])
        params, ext = m.aplicar(p, [], None)
        ligs, _ = h1.ler_ext(ext)
        self.assertEqual(set(ligs), {x["uuid"] for x in params})


if __name__ == "__main__":
    unittest.main()
