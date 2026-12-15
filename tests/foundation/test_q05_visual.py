"""Q05: testes do comparador visual (tools/q05_visual.py) sem o editor."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import q05_visual as q  # noqa: E402


def imagem(l: int, h: int, caixa=None, cor=(200, 100, 50, 255)) -> bytes:
    """Fundo transparente e um retângulo opaco em caixa = (x0, y0, x1, y1)."""
    d = bytearray(l * h * 4)
    if caixa:
        x0, y0, x1, y1 = caixa
        for y in range(y0, y1):
            for x in range(x0, x1):
                p = (y * l + x) * 4
                d[p:p + 4] = bytes(((cor[0] + x) % 256, (cor[1] + y) % 256, cor[2], cor[3]))
    return bytes(d)


TOL = {"padrao": dict(q.M13), "piso": {"limite_por_canal": 16, "fracao_pixels": 0.95, "ssim": 0.95,
                                        "iou_alfa": 0.95, "fracao_mascarada": 0.05}, "cenas": {}}


class Png(unittest.TestCase):
    def test_ida_e_volta(self):
        d = imagem(37, 21, (3, 4, 30, 18))
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.png"
            q.png_escrever(p, d, 37, 21)
            self.assertEqual(q.png_ler(p), (37, 21, d))

    def test_filtros_de_outro_codificador(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow ausente")
        d = imagem(64, 40, (5, 5, 60, 35))
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "b.png"
            Image.frombytes("RGBA", (64, 40), d).save(p, optimize=True)
            self.assertEqual(q.png_ler(p), (64, 40, d))

    def test_tamanho_errado(self):
        with tempfile.TemporaryDirectory() as t, self.assertRaises(ValueError):
            q.png_escrever(Path(t) / "c.png", b"\x00" * 10, 2, 2)


class Comparacao(unittest.TestCase):
    def test_numpy_e_python_dao_o_mesmo(self):
        if q._numpy() is None:
            self.skipTest("numpy ausente")
        a = imagem(48, 32, (4, 4, 40, 28))
        b = bytearray(a)
        for p in range(0, len(b), 28):
            b[p] = (b[p] + 9) % 256
        b = bytes(b)
        com = q.pixels_e_ssim(a, b, 48, 32, 4)
        with mock.patch.object(q, "_numpy", return_value=None):
            sem = q.pixels_e_ssim(a, b, 48, 32, 4)
        self.assertAlmostEqual(com[0], sem[0], places=9)
        self.assertAlmostEqual(com[1], sem[1], places=6)

    def test_identico_aprova(self):
        a = imagem(32, 32, (4, 4, 20, 20))
        r = q.avaliar(a, a, 32, 32, q.tolerancia_da_cena("x", TOL))
        self.assertTrue(r["aprovado"] and r["identico"])
        self.assertEqual(r["iou_alfa"], 1.0)

    def test_deslocado_reprova_e_geometria_mede(self):
        a = imagem(64, 64, (10, 10, 40, 40))
        b = imagem(64, 64, (13, 10, 43, 40))
        r = q.avaliar(a, b, 64, 64, q.tolerancia_da_cena("x", TOL))
        self.assertFalse(r["aprovado"])
        self.assertAlmostEqual(r["deslocamento_centro_px"], 3.0, places=3)
        geo = dict(TOL, cenas={"x": {"modo": "geometrico", "iou_alfa": 0.8, "deslocamento_centro_px": 4}})
        self.assertTrue(q.avaliar(a, b, 64, 64, q.tolerancia_da_cena("x", geo))["aprovado"])

    def test_vazio_reprova(self):
        a = imagem(16, 16)
        self.assertFalse(q.avaliar(a, a, 16, 16, q.tolerancia_da_cena("x", TOL))["aprovado"])

    def test_mascara_ignora_so_o_retangulo(self):
        a = imagem(64, 64, (0, 0, 64, 64))
        b = bytearray(a)
        for y in range(0, 20):
            for x in range(0, 20):
                b[(y * 64 + x) * 4] ^= 0x80
        b = bytes(b)
        self.assertFalse(q.avaliar(a, b, 64, 64, q.tolerancia_da_cena("x", TOL))["aprovado"])
        m = dict(TOL, cenas={"x": {"mascaras": [[0, 0, 20, 20]]}})
        self.assertTrue(q.avaliar(a, b, 64, 64, q.tolerancia_da_cena("x", m))["aprovado"])
        m = dict(TOL, cenas={"x": {"mascaras": [[0, 0, 10, 20]]}})
        self.assertFalse(q.avaliar(a, b, 64, 64, q.tolerancia_da_cena("x", m))["aprovado"])


class Tolerancias(unittest.TestCase):
    def test_excecao_sem_registro_reprova(self):
        t = copy.deepcopy(TOL)
        t["cenas"]["Aka--00"] = {"fracao_pixels": 0.98}
        self.assertTrue(any("sem motivo" in p for p in q.validar_tolerancias(t)))
        t["cenas"]["Aka--00"].update(motivo="m", origem="o", data="d")
        self.assertEqual(q.validar_tolerancias(t), [])

    def test_piso(self):
        t = copy.deepcopy(TOL)
        reg = {"motivo": "m", "origem": "o", "data": "d"}
        t["cenas"]["a"] = dict(reg, fracao_pixels=0.5)
        t["cenas"]["b"] = dict(reg, limite_por_canal=40)
        t["cenas"]["c"] = dict(reg, mascaras=[[0, 0, q.LARGURA, q.ALTURA]])
        t["cenas"]["d"] = dict(reg, modo="geometrico")
        t["cenas"]["e"] = dict(reg, modo="qualquer")
        self.assertEqual(len(q.validar_tolerancias(t)), 5)

    def test_padrao_tem_de_ser_m13(self):
        t = copy.deepcopy(TOL)
        t["padrao"]["ssim"] = 0.9
        self.assertTrue(q.validar_tolerancias(t))


class Manifesto(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.pasta = Path(self.t.name)
        self.d = imagem(20, 10, (2, 2, 18, 8))
        q.png_escrever(self.pasta / "M--00.png", self.d, 20, 10)
        self.man = {"cenas": {"M--00": {"largura": 20, "altura": 10, "sha256_rgba": q.sha256(self.d), "origem": "CI 1"}}}

    def tearDown(self):
        self.t.cleanup()

    def test_ok(self):
        self.assertEqual(q.conferir(self.man, self.pasta, TOL), [])

    def test_imagem_trocada(self):
        q.png_escrever(self.pasta / "M--00.png", imagem(20, 10, (3, 2, 18, 8)), 20, 10)
        self.assertTrue(any("trocada" in p for p in q.conferir(self.man, self.pasta, TOL)))

    def test_imagem_a_mais_e_tolerancia_orfa(self):
        q.png_escrever(self.pasta / "X--00.png", self.d, 20, 10)
        t = dict(TOL, cenas={"Y--00": {"motivo": "m", "origem": "o", "data": "d"}})
        self.assertEqual(len(q.conferir(self.man, self.pasta, t)), 2)

    def test_registrar_recusa_ruido(self):
        rel = {"janela": [20, 10], "espera_quadros": {}, "app": {}, "cenas": {"M--00": {
            "modelo": "M.inx", "pose": "neutra", "valores": {}, "sha256_rgba": q.sha256(self.d),
            "ruido_proprio": {"identico": False}}}}
        (self.pasta / "rel.json").write_text(json.dumps(rel))
        with mock.patch.object(q, "REFERENCIAS", self.pasta / "man.json"), \
                mock.patch.object(q, "PASTA_REF", self.pasta / "ref"), self.assertRaises(SystemExit):
            q.registrar(argparse.Namespace(relatorio=self.pasta / "rel.json", imagens=self.pasta, origem="CI",
                                           motivo=None, cena=None))
        rel["cenas"]["M--00"]["ruido_proprio"]["identico"] = True
        (self.pasta / "rel.json").write_text(json.dumps(rel))
        with mock.patch.object(q, "REFERENCIAS", self.pasta / "man.json"), \
                mock.patch.object(q, "PASTA_REF", self.pasta / "ref"):
            self.assertEqual(q.registrar(argparse.Namespace(relatorio=self.pasta / "rel.json", imagens=self.pasta,
                                                            origem="CI", motivo=None, cena=None))["registradas"], 1)
            self.assertEqual(q.conferir(json.loads((self.pasta / "man.json").read_text()), self.pasta / "ref", TOL), [])


class Repositorio(unittest.TestCase):
    def test_referencias_e_tolerancias_do_repositorio(self):
        man = json.loads(q.REFERENCIAS.read_text(encoding="utf-8"))
        tol = json.loads(q.TOLERANCIAS.read_text(encoding="utf-8"))
        self.assertEqual(q.conferir(man, q.PASTA_REF, tol), [])


class CoberturaAreas(unittest.TestCase):
    def test_todas_as_areas_da_auditoria(self):
        d = json.loads((ROOT / "docs/q05/cobertura-areas.json").read_text(encoding="utf-8"))["areas"]
        metas = {"core": 80, "mesh": 80, "rig": 80, "physics": 70, "anim": 70, "tracking": 70, "export": 70,
                 "lab3d": 70, "ui": 30}
        self.assertEqual({k: v["meta"] for k, v in d.items()}, metas)
        cob = json.loads((ROOT / "docs/qualidade/cobertura.json").read_text(encoding="utf-8"))["modulos"]
        etapas = {linha.split(",")[0] for linha in (ROOT / "docs/dependencias.csv").read_text(encoding="utf-8").splitlines()[1:]}
        for area, v in d.items():
            for nome in v.get("areas_cobertura_json", []):
                medidos = [m for m in cob if m["area"] == nome]
                self.assertTrue(medidos, f"{area}: {nome} não existe em cobertura.json")
                self.assertTrue(all(m["meta"] >= v["meta"] for m in medidos), area)
            if v["estado"] != "medida":
                self.assertIn(v.get("entra_em"), etapas, area)


if __name__ == "__main__":
    unittest.main()
