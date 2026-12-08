"""P11: comparação de rastreamento facial — partes puras, avaliação com um rastreador perfeito
de mentira e o rasterizador (quando há ldc2 no PATH, como no CI). Precisa de numpy."""
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p11"))

try:
    import numpy as np  # noqa: F401
    TEM_NUMPY = True
except ImportError:
    TEM_NUMPY = False

import p11_rastreamento as pr  # noqa: E402


def matriz(R):
    return [x for linha in R for x in linha]


def falso(meta, C, ruido_geo=0.0, perde=(), atraso=0, nariz_dx=0.0):
    """Resultado de um rastreador que acerta a pose (na convenção C), opcionalmente com atraso."""
    seqs = []
    for s in meta["sequencias"]:
        linhas = []
        for k, q in enumerate(s["quadros"]):
            fonte = s["quadros"][max(0, k - atraso)]
            if not fonte["rosto"] or s["nome"] in perde:
                linhas.append([0, None, None, 1.0, 1.0, None])
                continue
            R = pr.rot(*fonte["angulos"])
            if ruido_geo:
                R = pr.mm(R, pr.rot(ruido_geo, 0, 0))
            Rc = pr.mm(C, pr.mm(R, pr.mt(C)))
            linhas.append([1, matriz(Rc), [fonte["nariz_px"][0] + nariz_dx, fonte["nariz_px"][1]], 2.0, 1.5, {"boca_abre": 0.0}])
        seqs.append({"nome": s["nome"], "quadros": linhas, "cpu_ms": 1.5 * len(linhas), "ms": 2.0 * len(linhas)})
    return {"sequencias": seqs, "ms_criar": [10.0, 12.0], "memoria": {"antes": 100 << 20, "com_rastreador": 150 << 20,
                                                                         "fim": 160 << 20, "pico": 170 << 20}}


def meta_falsa():
    seqs = pr.sequencias()
    out = {"sequencias": []}
    for s in seqs:
        out["sequencias"].append({"nome": s["nome"], "tipo": s["tipo"], "W": s["W"], "H": s["H"],
                                  "quadros": [{**q, "nariz_px": [320.0, 240.0]} for q in s["quadros"]]})
    return out


class PureTests(unittest.TestCase):
    def test_rot_and_decompose(self):
        for ang in ((0, 0, 0), (30, 0, 0), (0, 20, 0), (0, 0, -25), (40, -15, 10), (-60, 30, 25)):
            got = pr.decompor(pr.rot(*ang))
            for a, b in zip(ang, got):
                self.assertAlmostEqual(a, b, places=9)
        self.assertAlmostEqual(pr.angulo(pr.rot(35, 0, 0)), 35, places=9)

    def test_axis_changes(self):
        cs = pr.trocas_de_eixo()
        self.assertEqual(len(cs), 24)
        self.assertEqual(len({json.dumps(c) for c in cs}), 24)

    def test_sequences(self):
        seqs = pr.sequencias()
        grade = [s for s in seqs if s["tipo"] == "grade"]
        self.assertEqual(len(grade), 7 * 5 * 3)
        self.assertTrue(all(len(s["quadros"]) == pr.REPETE for s in grade))
        tipos = {s["tipo"] for s in seqs}
        self.assertEqual(tipos, {"grade", "escuro", "jpeg", "longe", "deslocado", "hd", "parado", "movimento", "perda"})
        perda = next(s for s in seqs if s["nome"] == "perda")
        self.assertEqual(sum(1 for q in perda["quadros"] if not q["rosto"]), 30)
        self.assertEqual(json.dumps(seqs), json.dumps(pr.sequencias()))
        self.assertEqual(sum(len(s["quadros"]) for s in seqs), 1000)

    def test_percentile(self):
        self.assertEqual(pr.pct([3, 1, 2], 0.5), 2)
        self.assertIsNone(pr.pct([], 0.5))
        self.assertAlmostEqual(pr.pct([0, 10], 0.95), 9.5)

    def test_catalog(self):
        cat = json.loads(pr.CATALOG.read_text(encoding="utf-8"))["fontes"]
        self.assertEqual(set(cat), {"cabeca", "openseeface", "mediapipe", "mediapipe_modelo", "cenas_python"})
        for name in ("cabeca", "openseeface"):
            c = cat[name]
            self.assertEqual(len(c["commit"]), 40)
            self.assertTrue(all(len(h) == 64 for h in c["arquivos"].values()))
            pats = [p.strip("/") for p in c["sparse"]]
            self.assertTrue(all(any(f == p or f.startswith(p + "/") for p in pats) for f in c["arquivos"]), name)
        d = cat["mediapipe_modelo"]["baixar"]["face_landmarker.task"]
        self.assertTrue(d["url"].startswith("https://storage.googleapis.com/mediapipe-models/"))
        self.assertEqual(d["sha256"], "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff")
        for name in ("openseeface", "mediapipe", "cenas_python"):
            self.assertTrue(all("==" in p for p in cat[name]["pip"]), name)


class EvaluateTests(unittest.TestCase):
    def setUp(self):
        self.meta = meta_falsa()
        self.C = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]

    def test_perfect_tracker(self):
        out = pr.avaliar(self.meta, falso(self.meta, self.C))
        self.assertEqual(out["convencao"], self.C)
        self.assertEqual(out["grade"]["detectadas"], 105)
        self.assertLess(out["grade"]["erro_geo_max"], 1e-4)
        for k in out["grade"]["ganho_por_eixo"]:
            self.assertAlmostEqual(k, 1.0, places=6)
        self.assertEqual(out["perda"]["falsos_positivos"], 0)
        self.assertEqual(out["perda"]["quadros_para_voltar"], 0)
        self.assertEqual(out["movimento"]["atraso_quadros"], 0)
        self.assertEqual(out["memoria_mb"]["rastreador"], 50.0)
        self.assertEqual(out["tempo_640x480"]["ms_p50"], 2.0)
        self.assertAlmostEqual(out["tempo_640x480"]["cpu_ms_por_quadro"], 1.5)
        self.assertAlmostEqual(out["tempo_640x480"]["nucleos_em_uso"], 0.75)
        for t in ("escuro", "jpeg", "longe", "deslocado", "hd"):
            self.assertEqual(out[t]["detectadas"], 9)

    def test_constant_error_and_lag(self):
        out = pr.avaliar(self.meta, falso(self.meta, self.C, ruido_geo=5.0))
        # o erro fixo está também na pose neutra: a calibração tira quase tudo
        self.assertLess(out["grade"]["erro_geo_p50"], 5.0)
        out = pr.avaliar(self.meta, falso(self.meta, self.C, atraso=2))
        self.assertEqual(out["movimento"]["atraso_quadros"], 2)
        self.assertAlmostEqual(out["movimento"]["atraso_ms"], 66.7)
        self.assertEqual(out["perda"]["quadros_para_voltar"], 2)

    def test_missing_poses(self):
        perde = {s["nome"] for s in self.meta["sequencias"] if s["nome"].startswith("grade_60_")}
        out = pr.avaliar(self.meta, falso(self.meta, self.C, perde=perde))
        self.assertEqual(out["grade"]["detectadas"], 105 - 15)
        self.assertEqual(out["grade"]["por_faixa"]["alem_de_30"]["detectadas"], 60 - 15)
        out = pr.avaliar(self.meta, falso(self.meta, self.C, perde={"grade_0_0_0"}))
        self.assertIn("erro", out)

    def test_compare_outputs(self):
        a = falso(self.meta, self.C)
        self.assertLess(pr.comparar_saidas(a, a)["graus_max"], 1e-4)
        b = falso(self.meta, self.C, ruido_geo=2.0, perde={"grade_0_0_0"})
        c = pr.comparar_saidas(a, b)
        self.assertEqual(c["detecao_diferente"], pr.REPETE)
        self.assertAlmostEqual(c["graus_max"], 2.0, places=4)

    def test_summary(self):
        rel = {"cenas": {"quadros": 1000}, "rastreadores": {"x": {"ambiente": {"mb_instalados": 10.0},
                                                                   **pr.avaliar(self.meta, falso(self.meta, self.C))},
                                                             "y": {"erro": "falhou"}}}
        s = pr.summary(rel)
        self.assertEqual(s["rastreadores"]["x"]["grade"], "105/105")
        self.assertEqual(s["rastreadores"]["y"], {"erro": "falhou"})


@unittest.skipUnless(TEM_NUMPY, "numpy")
class SceneTests(unittest.TestCase):
    def test_projection_and_degradation(self):
        import numpy as np
        import cena
        x, y = cena.projetar((0, 0, 0), (0, 0, 0), 0.6, (0, 0), 640, 480)
        self.assertEqual((x, y), (320.0, 240.0))
        x2, _ = cena.projetar((0, 0, 0.1), (30, 0, 0), 0.6, (0, 0), 640, 480)
        self.assertGreater(x2, 320)   # nariz para a direita da tela
        q = (np.arange(48 * 64 * 3) % 251).astype("uint8").reshape(48, 64, 3)
        for tipo in ("ruido", "escuro"):
            a, b = cena.degradar(q, tipo, 7), cena.degradar(q, tipo, 7)
            self.assertTrue((a == b).all())
            self.assertFalse((a == cena.degradar(q, tipo, 8)).all())
        self.assertTrue((cena.degradar(q, "limpo", 1) == q).all())
        self.assertEqual(cena.degradar(q, "escuro", 1).mean() < q.mean(), True)

    def test_neck_weights(self):
        import numpy as np
        import cena
        pos = np.array([[0, 3.9, 0], [0, -0.5, 0], [0, -1.0, 0], [0, -1.6, 0], [0, -3.9, 0]], dtype="float32")
        p, escala, peso = cena.normalizar(pos)
        self.assertAlmostEqual(peso[0], 1.0)
        self.assertAlmostEqual(peso[1], 1.0)
        self.assertTrue(0 < peso[2] < 1)
        self.assertAlmostEqual(peso[3], 0.0)
        self.assertAlmostEqual(peso[4], 0.0)
        self.assertAlmostEqual(escala * (cena.TOPO_BRUTO - cena.QUEIXO_BRUTO), cena.ALTURA_CABECA)

    @unittest.skipUnless(shutil.which("ldc2"), "ldc2 no PATH")
    def test_rasterizer(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as temp:
            w = Path(temp)
            exe = w / "p11_cena"
            r = subprocess.run([shutil.which("ldc2"), "-O", f"-of={exe}", str(pr.D_SRC)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            # um quadrado de frente para a câmera, textura vermelha, peso 1
            pos = np.array([[-0.1, -0.1, 0], [0.1, -0.1, 0], [0.1, 0.1, 0], [-0.1, 0.1, 0]], "float32")
            nor = np.array([[0, 0, 1]] * 4, "float32")
            uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], "float32")
            peso = np.ones(4, "float32")
            idx = np.array([[0, 1, 2], [0, 2, 3]], "uint32")
            (w / "m.bin").write_bytes(b"IVTM" + struct.pack("<II", 4, 2) + pos.tobytes() + nor.tobytes() + uv.tobytes()
                                      + peso.tobytes() + idx.tobytes())
            (w / "t.rgb").write_bytes(bytes([200, 0, 0]) * 4)
            (w / "c.txt").write_text("0 0 0 0.6 0 0 64 48 44\n0 0 0 0.6 5 0 64 48 44\n")
            exe_ = exe.with_suffix(".exe") if (exe.with_suffix(".exe")).exists() else exe
            subprocess.run([str(exe_), str(w / "m.bin"), str(w / "t.rgb"), "2", "2", str(w / "c.txt"), str(w / "o.raw")], check=True)
            q = np.fromfile(w / "o.raw", dtype="uint8").reshape(2, 48, 64, 3)
            centro = q[0, 24, 32]
            self.assertGreater(int(centro[0]), 150)
            self.assertLess(int(centro[1]), 10)
            # fora do quadro: só o fundo, igual nos dois quadros longe do quadrado
            self.assertTrue((q[1, :, :] == q[1, :, :]).all())
            self.assertFalse((q[1, 24, 32] == centro).all())
            self.assertTrue((q[0, 2, 2] == q[1, 2, 2]).all())


if __name__ == "__main__":
    unittest.main()
