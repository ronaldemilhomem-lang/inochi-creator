"""P12: pose do corpo e mãos — ângulos e curvas com respostas conhecidas, sequências, regra de
escolha, catálogo e as métricas com um rastreador "perfeito" feito da própria verdade. Precisa
de numpy; não baixa nada nem chama o MediaPipe (isso fica no passo do CI)."""
import json
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p12"))

try:
    import numpy as np
    TEM_NUMPY = True
except ImportError:
    TEM_NUMPY = False

if TEM_NUMPY:
    import p12_pose_maos as pm  # noqa: E402
    import cenas as C  # noqa: E402


@unittest.skipUnless(TEM_NUMPY, "numpy")
class GeometriaTests(unittest.TestCase):
    def test_angulo(self):
        self.assertAlmostEqual(pm._ang([1, 0, 0], [0, 0, 0], [0, 1, 0]), 90.0)
        self.assertAlmostEqual(pm._ang([1, 0, 0], [0, 0, 0], [-1, 0, 0]), 180.0)
        self.assertIsNone(pm._ang([0, 0, 0], [0, 0, 0], [1, 0, 0]))

    def _corpo(self):
        X = [[math.nan] * 3 for _ in range(33)]
        X[11], X[12] = [0.2, 1.4, 0], [-0.2, 1.4, 0]      # ombros
        X[23], X[24] = [0.1, 0.9, 0], [-0.1, 0.9, 0]      # quadris
        X[13], X[15] = [0.5, 1.4, 0], [0.5, 1.7, 0]       # braço esquerdo na horizontal, antebraço para cima
        X[14], X[16] = [-0.2, 1.1, 0], [-0.2, 0.8, 0]     # braço direito caído e esticado
        X[25], X[27], X[26], X[28] = [0.1, 0.5, 0], [0.1, 0.1, 0], [-0.1, 0.5, 0.0], [-0.1, 0.5, -0.4]
        return X

    def test_angulos_corpo(self):
        a = pm.angulos_corpo(self._corpo(), mp=False)
        self.assertAlmostEqual(a["cotovelo_e"], 90.0, places=6)
        self.assertAlmostEqual(a["ombro_e"], 90.0, places=6)
        self.assertAlmostEqual(a["cotovelo_d"], 0.0, places=6)
        self.assertAlmostEqual(a["ombro_d"], 0.0, places=6)
        self.assertAlmostEqual(a["joelho_e"], 0.0, places=6)
        self.assertAlmostEqual(a["joelho_d"], 90.0, places=6)
        self.assertAlmostEqual(a["tronco_incl"], 0.0, places=6)
        self.assertAlmostEqual(a["tronco_giro"], 0.0, places=6)

    def test_convencao_do_mediapipe(self):
        """Os pontos de mundo do MediaPipe têm y para baixo e z para longe: a conversão tem de
        dar os mesmos ângulos, inclusive o giro e a inclinação do tronco com o sinal certo."""
        X = np.array(self._corpo())
        X[11] += [0, 0.05, 0.1]          # ombro esquerdo mais alto e mais perto da câmera
        ref = pm.angulos_corpo(X.tolist(), mp=False)
        mp = (X * np.array([1, -1, -1])).tolist()
        got = pm.angulos_corpo(mp, mp=True)
        for k, v in ref.items():
            if v is None:
                self.assertIsNone(got[k])
            else:
                self.assertAlmostEqual(got[k], v, places=6, msg=k)
        self.assertGreater(ref["tronco_giro"], 0)
        self.assertGreater(ref["tronco_incl"], 0)

    def test_curvas_mao(self):
        M = np.zeros((21, 3))
        for d, (a, b, c, t) in pm.DEDO_IDX.items():
            x = list(pm.DEDO_IDX).index(d) * 0.02
            for k, i in enumerate((a, b, c, t)):
                M[i] = [x, 0.05 + 0.03 * k, 0]
        reta = pm.curvas_mao(M)
        for d in pm.DEDO_IDX:
            self.assertAlmostEqual(reta[d], 0.0 if d == "polegar" else math.degrees(math.atan2(
                list(pm.DEDO_IDX).index(d) * 0.02, 0.05)), places=4)
        # dobra 90° na junta do meio do indicador
        M[7] = M[6] + [0, 0, 0.03]
        M[8] = M[7] + [0, 0, 0.03]
        self.assertAlmostEqual(pm.curvas_mao(M)["indicador"], reta["indicador"] + 90.0, places=4)


@unittest.skipUnless(TEM_NUMPY, "numpy")
class SequenciasTests(unittest.TestCase):
    def test_trilha(self):
        t = C.trilha(31, [(0, {"L_elev": 0}), (30, {"L_elev": 90, "L_gesto": "punho"})])
        self.assertEqual(len(t), 31)
        self.assertEqual(t[0]["L_elev"], 0)
        self.assertEqual(t[30]["L_elev"], 90)
        self.assertAlmostEqual(t[15]["L_elev"], 45, places=6)
        self.assertEqual([t[30][f"L_c{k}"] for k in range(5)], [1.0] * 5)
        self.assertEqual([t[0][f"L_c{k}"] for k in range(5)], [0.0] * 5)
        self.assertEqual(t[0]["L_ab"], C.P.GESTOS["aberta"]["abertura"])

    def test_sequencias(self):
        S = C.sequencias()
        nomes = [s["nome"] for s in S]
        self.assertEqual(len(nomes), len(set(nomes)))
        for s in S:
            if s["base"]:
                self.assertIn(s["base"], nomes[:nomes.index(s["nome"])])
            else:
                self.assertEqual(len(s["params"]), len(s["oclusores"]))
        self.assertIn("neutro", nomes)
        self.assertIn("maos_neutro", nomes)
        self.assertTrue(any(s["espelho"] for s in S))
        total = sum(len(s["params"]) if s["params"] else len(next(x for x in S if x["nome"] == s["base"])["params"]) for s in S)
        self.assertEqual(total, 2730)

    def test_oclusor(self):
        o = [{"ret": (10, 10, 20, 20)}]
        self.assertEqual(C.dentro(o, [[15, 15], [25, 15], [10, 20]]).tolist(), [True, False, True])
        img = np.zeros((C.H, C.W, 3), dtype=np.uint8)
        out = C.desenhar(img, [{"ret": (10, 10, 20, 20), "cor": (200, 100, 50)}])
        self.assertGreater(int(out[15, 15, 0]), 150)
        self.assertEqual(int(out[30, 30, 0]), 0)


@unittest.skipUnless(TEM_NUMPY, "numpy")
class RegraTests(unittest.TestCase):
    def _g(self, det, p50, ms):
        return {"geral": {"deteccao": det, "bracos_ang_cal_p50": p50, "bracos_ang_cal_p95": 50, "ms_p50": ms}}

    def test_mais_barato_perto_do_melhor(self):
        av = {"pose_lite": self._g(0.995, 7.6, 12), "pose_full": self._g(0.995, 6.7, 17), "pose_heavy": self._g(0.997, 5.9, 50)}
        self.assertEqual(pm.escolher_pose(av)["escolha"], "pose_lite")
        av["pose_lite"] = self._g(0.995, 8.0, 12)
        self.assertEqual(pm.escolher_pose(av)["escolha"], "pose_full")
        av["pose_full"] = self._g(0.97, 6.0, 17)          # detecta menos
        self.assertEqual(pm.escolher_pose(av)["escolha"], "pose_heavy")


@unittest.skipUnless(TEM_NUMPY, "numpy")
class MetricasTests(unittest.TestCase):
    """Um rastreador que devolve a própria verdade tem erro zero, detecção 1 e lado certo."""

    def _gt_quadro(self, desloc=0.0):
        rng = np.random.default_rng(3)
        X = np.full((33, 3), np.nan)
        base = {11: [0.18, 0.4, -1.2], 12: [-0.18, 0.4, -1.2], 13: [0.3, 0.15, -1.15], 14: [-0.3, 0.15, -1.15],
                15: [0.32, -0.05, -1.05], 16: [-0.32, -0.05, -1.05], 23: [0.1, -0.1, -1.25], 24: [-0.1, -0.1, -1.25],
                0: [0, 0.62, -1.1]}
        for k, v in base.items():
            X[k] = np.array(v) + [desloc, 0, 0]
        P2 = C.projetar(X)
        maos = {}
        for lado, s in (("L", 1), ("R", -1)):
            M = np.array([[s * 0.15 + 0.01 * (i % 5) + desloc, 0.1 + 0.012 * i, -0.9 - 0.001 * i] for i in range(21)])
            M += rng.normal(0, 0.003, M.shape)
            m2 = C.projetar(M)
            dentro = [bool(0 <= x < C.W and 0 <= y < C.H) for x, y in m2]
            maos[lado] = {"2d": m2.tolist(), "3d": M.tolist(), "na_imagem": dentro, "visivel": dentro}
        def L(a):
            return [None if not np.all(np.isfinite(v)) else [float(x) for x in v] for v in a]
        dentro = [bool(np.all(np.isfinite(v)) and 0 <= v[0] < C.W and 0 <= v[1] < C.H) for v in P2]
        return {"pose2d": L(P2), "pose3d": L(X), "pose_na_imagem": dentro, "pose_visivel": dentro, "oclusores": [], "maos": maos}

    def _perfeito(self, g, mao=False):
        if mao:
            r = []
            for lado in ("L", "R"):
                m = g["maos"][lado]
                M = np.array(m["3d"])
                r.append({"img": [[x, y, 0.0, -1, -1] for x, y in m["2d"]], "mundo": (M * [1, -1, -1]).tolist(),
                          "lado": "Left" if lado == "L" else "Right", "lado_score": 0.9})
            return [r, 10.0, 10.0]
        X = np.array([[0, 0, 0] if v is None else v for v in g["pose3d"]])
        img = [[0, 0, 0, 0.0, 0.0] if v is None else [v[0], v[1], 0.0, 0.99, 0.99] for v in g["pose2d"]]
        return [[{"img": img, "mundo": (X * [1, -1, -1]).tolist()}], 10.0, 10.0]

    def test_pose_perfeita(self):
        gts = [self._gt_quadro(0.001 * i) for i in range(40)]
        meta = {"sequencias": [{"nome": "neutro", "tipo": "corpo", "espelho": False, "lugar": list(C.MEIO), "gt": gts}]}
        res = {"sequencias": [{"nome": "neutro", "quadros": [self._perfeito(g) for g in gts]}]}
        av = pm.avaliar_pose(meta, res)
        g = av["geral"]
        self.assertEqual(g["deteccao"], 1.0)
        self.assertAlmostEqual(g["erro2d_p95"], 0.0, places=6)
        self.assertAlmostEqual(g["erro2d_cal_p95"], 0.0, places=6)
        self.assertAlmostEqual(g["bracos_ang_cal_p95"], 0.0, places=4)
        self.assertEqual(g["visibilidade"]["visivel"]["acima_0_5"], 1.0)

    def test_maos_perfeitas(self):
        gts = [self._gt_quadro(0.0005 * i) for i in range(95)]
        meta = {"sequencias": [{"nome": "maos_neutro", "tipo": "mao", "espelho": False, "lugar": list(C.MEIO), "gt": gts}]}
        res = {"sequencias": [{"nome": "maos_neutro", "quadros": [self._perfeito(g, mao=True) for g in gts]}]}
        av = pm.avaliar_maos(meta, res)
        s = av["sequencias"]["maos_neutro"]
        self.assertEqual(s["deteccao"], 1.0)
        self.assertEqual(s["lado_igual_anatomico"], 1.0)
        self.assertEqual(s["nao_casadas"], 0)
        self.assertAlmostEqual(s["erro2d_p95"], 0.0, places=6)
        self.assertAlmostEqual(s["curva"]["mundo"]["graus_p95"], 0.0, places=4)


class CatalogoTests(unittest.TestCase):
    def test_catalogo(self):
        cat = json.loads((ROOT / "docs" / "p12" / "candidatos.json").read_text(encoding="utf-8"))["fontes"]
        mh = cat["makehuman"]
        self.assertEqual(len(mh["commit"]), 40)
        pats = [p.strip("/") for p in mh["sparse"]]
        self.assertTrue(all(f in pats for f in mh["arquivos"]))
        self.assertIn("CC0", mh["licenca"])
        for nome, d in cat["mediapipe_modelos"]["baixar"].items():
            self.assertRegex(d["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(re.search(r"/float16/1/", d["url"]), nome)   # versão fixa, nunca "latest"


if __name__ == "__main__":
    unittest.main()
