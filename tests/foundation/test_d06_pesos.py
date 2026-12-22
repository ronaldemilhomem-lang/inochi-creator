"""D06 (rascunho): pesos R08, pincel, skinning e plano de exportação sem perda calada."""
import copy
import json
import math
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import d04_esqueleto as d4  # noqa: E402
import d06_pesos as m  # noqa: E402


def soma_ok(linha):
    return abs(sum(linha.values()) - 1) <= 1e-9


def pior(a, b):
    return max(math.dist(p, q) for p, q in zip(a, b))


class Normalizar(unittest.TestCase):
    def test_tira_negativos_e_fica_com_4(self):
        l, notas = m.normalizar({"a": 0.5, "b": -0.2, "c": 0.3, "d": 0.1, "e": 0.05, "f": 0.02, "g": float("nan")})
        self.assertEqual(set(l), {"a", "c", "d", "e"})
        self.assertTrue(soma_ok(l))
        self.assertTrue(all(w > 0 for w in l.values()))
        self.assertTrue(any("cortada" in n for n in notas) and any("removido" in n for n in notas))

    def test_sem_influencia_e_erro_nao_zero(self):
        l, notas = m.normalizar({"a": 0.0, "b": -1.0})
        self.assertIsNone(l)
        self.assertIn("sem influência", notas)

    def test_preencher_vai_para_o_osso_mais_proximo_e_avisa(self):
        rig, _, partes, _ = m.exemplo()
        pos, linhas = partes["braco-e"]
        linhas = list(linhas)
        linhas[0] = None  # vértice na raiz do braço
        novas, feitos = m.preencher(rig, linhas, pos, ["b-braco-e", "b-antebraco-e"])
        self.assertEqual(feitos, [0])
        self.assertEqual(novas[0], {"b-braco-e": 1.0})


class Pintar(unittest.TestCase):
    def setUp(self):
        rnd = random.Random(6)
        ossos = ["a", "b", "c", "d", "e"]
        self.pos = [[rnd.uniform(0, 100), rnd.uniform(0, 100)] for _ in range(200)]
        self.linhas = [m.normalizar({o: rnd.random() for o in rnd.sample(ossos, rnd.randint(1, 4))})[0]
                       for _ in self.pos]

    def test_soma_1_maximo_4_e_travado_intacto(self):
        rnd = random.Random(7)
        linhas = self.linhas
        for _ in range(60):
            alvo = rnd.choice(["a", "b", "c", "d", "e"])
            trav = {rnd.choice(["a", "b", "c", "d", "e"])} - {alvo}
            antes = linhas
            linhas, rel = m.pintar(linhas, self.pos, [rnd.uniform(0, 100), rnd.uniform(0, 100)],
                                   rnd.uniform(5, 60), alvo, rnd.uniform(-1, 1), trav)
            for a, d in zip(antes, linhas):
                self.assertTrue(soma_ok(d), d)
                self.assertLessEqual(len(d), 4)
                self.assertTrue(all(w >= 0 for w in d.values()))
                for t in trav:
                    self.assertAlmostEqual(a.get(t, 0.0), d.get(t, 0.0), places=12)

    def test_forca_total_no_centro_leva_tudo_que_esta_livre(self):
        pos = [[0.0, 0.0]]
        linhas, _ = m.pintar([{"a": 0.5, "b": 0.3, "c": 0.2}], pos, [0, 0], 10, "a", 1.0, {"c"})
        self.assertAlmostEqual(linhas[0]["a"], 0.8)
        self.assertAlmostEqual(linhas[0]["c"], 0.2)
        self.assertNotIn("b", linhas[0])

    def test_osso_novo_entra_sem_passar_de_4(self):
        linhas, _ = m.pintar([{"a": 0.4, "b": 0.3, "c": 0.2, "d": 0.1}], [[0, 0]], [0, 0], 10, "e", 0.5)
        self.assertEqual(len(linhas[0]), 4)
        self.assertIn("e", linhas[0])
        self.assertNotIn("d", linhas[0])
        self.assertTrue(soma_ok(linhas[0]))

    def test_apagar_sem_para_onde_mandar_bloqueia_e_conta(self):
        linhas, rel = m.pintar([{"a": 1.0}], [[0, 0]], [0, 0], 10, "a", -0.5)
        self.assertEqual(linhas[0], {"a": 1.0})
        self.assertEqual(rel["bloqueados"], 1)

    def test_pintar_osso_travado_e_recusado(self):
        _, rel = m.pintar(self.linhas, self.pos, [50, 50], 30, "a", 0.5, {"a"})
        self.assertIn("recusado", rel)


class Skin(unittest.TestCase):
    def setUp(self):
        self.rig, self.par, self.partes, self.doc = m.exemplo()

    def test_pose_neutra_nao_mexe(self):
        for pos, linhas in self.partes.values():
            self.assertLess(pior(m.skin(self.rig, linhas, pos, {}), pos), 1e-9)

    def test_pesos_do_exemplo_passam_na_r08(self):
        r = copy.deepcopy(self.rig)
        r["pesos"] = {n: m.para_rig(l) for n, (_, l) in self.partes.items()}
        self.assertTrue(d4.validar(r)["valido"])
        self.assertEqual(m.de_rig(r["pesos"]["mecha"]), self.partes["mecha"][1])

    def test_ancestral_comum_sai_como_no_exato(self):
        # braco-e: girar braço e antebraço = girar o nó do braço sobre a peça com só o antebraço girado
        pos, linhas = self.partes["braco-e"]
        tudo = m.skin(self.rig, linhas, pos, {"b-braco-e": 0.7, "b-antebraco-e": 1.2})
        so_filho = m.skin(self.rig, linhas, pos, {"b-antebraco-e": 1.2})
        rest, pose = d4.fk(self.rig), d4.fk(self.rig, {"b-braco-e": 0.7})
        no = m._transf(rest["b-braco-e"], pose["b-braco-e"])
        self.assertLess(pior(tudo, [no(p) for p in so_filho]), 1e-9)

    def test_ossos_independentes_somam_e_encadeados_nao(self):
        def desloc(nome, dv):
            pos, linhas = self.partes[nome]
            return [[a[0] - b[0], a[1] - b[1]] for a, b in zip(m.skin(self.rig, linhas, pos, dv), pos)]

        def soma(a, b):
            return [[x[0] + y[0], x[1] + y[1]] for x, y in zip(a, b)]
        # gola: braço esquerdo e direito não são um ancestral do outro -> soma de 1D é exata
        a = {"b-braco-e": 0.6}
        b = {"b-braco-d": 1.1}
        self.assertLess(pior(desloc("gola", {**a, **b}), soma(desloc("gola", a), desloc("gola", b))), 1e-9)
        # manga-e: braço e antebraço encadeados -> soma de 1D erra muito (por isso a grade 2D)
        a = {"b-braco-e": 0.8}
        b = {"b-antebraco-e": 1.5}
        self.assertGreater(pior(desloc("manga-e", {**a, **b}), soma(desloc("manga-e", a), desloc("manga-e", b))), 20)

    def test_desvios_de_parametro(self):
        d = m.desvios_de(self.par, {"cabeca-giro": -1.0, "antebraco-e": 0.5})
        self.assertAlmostEqual(d["b-pescoco"], -0.2)
        self.assertAlmostEqual(d["b-cabeca"], -0.3)
        self.assertAlmostEqual(d["b-antebraco-e"], 1.0)


class Plano(unittest.TestCase):
    def setUp(self):
        self.rig, self.par, self.partes, self.doc = m.exemplo()

    def plano(self, nome):
        return m.plano(self.rig, self.par, nome, self.partes[nome][1])

    def test_bate_com_o_esperado(self):
        for nome in self.partes:
            self.assertEqual(self.plano(nome)["destinos"], self.doc["plano_esperado"][nome], nome)

    def test_braco_de_2_ossos_sai_exato(self):
        p = self.plano("braco-e")
        self.assertTrue(p["exato"])
        self.assertEqual(p["destinos"]["braco-e"], "no-rotacao")
        self.assertEqual(p["destinos"]["antebraco-e"], "1d-cubica-17")

    def test_perdas_nunca_caladas(self):
        for nome in self.partes:
            p = self.plano(nome)
            perdidos = [n for n, d in p["destinos"].items() if "perda" in d]
            self.assertEqual(bool(perdidos), bool(p["perdas"]), nome)
            for n in perdidos:
                self.assertTrue(any(n in t for t in p["perdas"]), (nome, n))
            for n, d in p["destinos"].items():
                if "2d" in d:
                    self.assertTrue(any(n in t for t in p["avisos"]), (nome, n))
        self.assertIn("perda-ik", self.plano("braco-d")["destinos"].values())

    def test_tres_encadeados_viram_perda(self):
        par = self.par
        # um pouco de peso na cabeça tira a mecha 1 do ancestral comum: sobram 3 encadeados
        pos, linhas = self.partes["mecha"]
        linhas = [dict(l, **{"b-cabeca": 0.1}) for l in linhas]
        linhas = [m.normalizar(l)[0] for l in linhas]
        p = m.plano(self.rig, par, "mecha", linhas)
        self.assertEqual({p["destinos"][n] for n in ("mecha-1", "mecha-2", "mecha-3")}, {"perda-3+"})
        self.assertFalse(p["exato"])

    def test_tamanho_da_grade(self):
        p = self.plano("manga-e")
        self.assertEqual(p["bytes_deformacao"], 17 * 17 * p["vertices"] * 8)

    def test_conferir_e_lacuna_que_some(self):
        self.assertEqual(m.conferir(), [])
        doc = json.loads(m.LACUNAS.read_text(encoding="utf-8"))
        doc["lacunas"][0]["trecho"] = "isso não existe no código"
        self.assertTrue(m.b5.conferir(doc))


if __name__ == "__main__":
    unittest.main()
