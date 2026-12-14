"""P14: celular — o celular simulado fala os dois formatos, o coletor do dono lê os dois e mede
buracos, e a avaliação do orquestrador conta entrega, falsos e volta com respostas conhecidas.
Só biblioteca padrão; não abre rede nem compila (isso fica no passo do CI)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p14"))

import simulador as sim  # noqa: E402
import p14_celular_dono as dono  # noqa: E402
import p14_celular as pc  # noqa: E402


class SimuladorTests(unittest.TestCase):
    def test_vts(self):
        j = json.loads(sim.pacote_vts(1234))
        self.assertEqual(set(j), {"Timestamp", "Hotkey", "FaceFound", "Rotation", "Position", "EyeLeft", "EyeRight", "BlendShapes"})
        k = {e["k"]: e["v"] for e in j["BlendShapes"]}
        self.assertEqual(len(k), 52)
        self.assertIn("eyeLookOutLeft", k)           # nome que o facetrack-d procura no MeowFace
        self.assertEqual(round(k["cheekPuff"] * 100) + 100 * round(k["tongueOut"] * 100), 1234)

    def test_ifm(self):
        s = sim.pacote_ifm(77).decode()
        corpo, cab = s.split("=")
        partes = [p for p in corpo.split("|") if p]
        self.assertEqual(len(partes), 52)
        self.assertIn("eyeBlink_L-", s)
        self.assertIn("mouthLeft-", s)                # sem sufixo: é o lado da boca, não do rosto
        self.assertTrue(cab.startswith("head#") and cab.endswith("|leftEye#0.0,0.0,0.0|"))
        self.assertEqual(len(cab.split("|")[0][5:].split(",")), 6)
        self.assertEqual(sim.nome_ifm("EyeBlinkRight"), "eyeBlink_R")
        self.assertEqual(sim.nome_ifm("JawOpen"), "jawOpen")

    def test_parcial_e_ruins(self):
        self.assertEqual(len(json.loads(sim.pacote_parcial("vts", 5))["BlendShapes"]), 4)
        self.assertNotIn("Hotkey", json.loads(sim.pacote_parcial("vts", 5)))
        self.assertTrue(sim.pacote_parcial("ifm", 5).endswith(b"=head#0,0,0,0,0,0|"))
        import random
        for p in ("vts", "ifm"):
            self.assertGreaterEqual(len(sim.ruins(p, random.Random(1))), 8)


class ColetorTests(unittest.TestCase):
    def test_le_os_dois_formatos(self):
        m = dono.Medida()
        self.assertTrue(dono.ler_vts(sim.pacote_vts(3), m))
        self.assertEqual(m.rosto, [1, 1])
        self.assertEqual(len(m.nomes), 52)
        self.assertTrue(m.exemplo_formato.startswith("campos: BlendShapes"))
        self.assertFalse(dono.ler_vts(b"\xff", m))
        self.assertFalse(dono.ler_vts(b'{"x":1}', m))
        m2 = dono.Medida()
        self.assertTrue(dono.ler_ifm(sim.pacote_ifm(3), m2))
        self.assertIn("head#6", m2.nomes)
        self.assertIn("separador '-'", m2.exemplo_formato)
        self.assertFalse(dono.ler_ifm(b"sem igual", m2))

    def test_resumo_conta_buracos(self):
        m = dono.Medida()
        m.chegadas = [i / 60 for i in range(60)] + [1.5 + i / 60 for i in range(60)]   # um buraco de ~0,5 s
        m.tamanhos = [1800] * 120
        r = m.resumo(0.0, 2.5)
        self.assertEqual(r["pacotes"], 120)
        self.assertEqual(r["buracos"]["> 250 ms"], 1)
        self.assertEqual(r["buracos"]["> 1000 ms"], 0)
        self.assertAlmostEqual(r["intervalo_ms"]["p50"], 16.667, places=2)

    def test_resultado_sem_ip(self):
        """O resumo nunca leva IP nem valores quadro a quadro: só nomes, faixas e tempos."""
        m = dono.Medida()
        dono.ler_vts(sim.pacote_vts(9), m)
        m.chegadas = [0.0, 0.016]
        texto = json.dumps(m.resumo(0, 1))
        self.assertNotRegex(texto, r"\d+\.\d+\.\d+\.\d+")


class AvaliacaoTests(unittest.TestCase):
    def test_entrega_falsos_e_volta(self):
        rot = [{"ate_s": 1, "modo": "normal"}, {"ate_s": 2, "modo": "falso"}, {"ate_s": 3, "modo": "normal"}]
        ini = 1_000_000
        envios = [{"inicio_ms": ini}] + [{"p": "vts", "n": n, "ms": ini + n * 20} for n in range(1, 150)]
        # vê tudo de 0–1 s, metade de 1–2 s, nada nos primeiros 200 ms de 2–3 s; dois falsos
        vistos = []
        for e in envios[1:]:
            t = e["ms"] - ini
            if t < 1000 or (t < 2000 and e["n"] % 2 == 0) or t >= 2200:
                vistos.append([e["ms"] + 5, e["n"], 0.5, True])
        vistos += [[ini + 1500, 9999, 1.0, True], [ini + 1600, 9998, 1.0, True]]
        vistos.sort()
        r = pc.avaliar({"amostras": vistos, "caiu": None, "iniciou": True}, envios, "vts", rot)
        pt = r["por_trecho"]
        self.assertEqual(pt["antes"]["entrega"], 1.0)
        self.assertAlmostEqual(pt["falso"]["entrega"], 0.5, delta=0.02)
        self.assertEqual(pt["antes"]["atraso_ms_p50"], 5)
        self.assertEqual(r["falsos_aceitos"], 2)
        self.assertAlmostEqual(r["volta_ms"], 205, delta=25)
        self.assertLess(pt["depois"]["entrega"], 0.9)

    def test_cenarios(self):
        for nome, rot in pc.CENARIOS.items():
            self.assertEqual(rot[0]["modo"], "normal", nome)
            self.assertEqual(rot[-1]["modo"], "normal", nome)
            self.assertEqual(sorted(r["ate_s"] for r in rot), [r["ate_s"] for r in rot])


if __name__ == "__main__":
    unittest.main()
