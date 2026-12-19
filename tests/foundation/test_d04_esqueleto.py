"""D04 (rascunho): formato rig.ivt.json, hierarquia, ciclos, pose neutra e round-trip."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import d04_esqueleto as m  # noqa: E402


def exemplo():
    return json.loads(m.EXEMPLO.read_text(encoding="utf-8"))


def mundo_igual(a, b, ids):
    qa, qb = m.fk(a), m.fk(b)
    for i in ids:
        if math.dist(qa[i][0], qb[i][0]) > 1e-9 or abs(m.embrulhar(qa[i][1] - qb[i][1])) > 1e-9:
            return False
    return True


class Validar(unittest.TestCase):
    def test_exemplo_valido_com_avisos_de_ramificacao(self):
        v = m.validar(exemplo())
        self.assertTrue(v["valido"], v["erros"])
        self.assertTrue(any("b-ombro-e" in a for a in v["avisos"]))

    def test_ciclo_mostra_o_caminho(self):
        r = exemplo()
        next(o for o in r["ossos"] if o["id"] == "b-corpo")["pai"] = "b-cabeca"
        erros = m.validar(r)["erros"]
        ciclos = [e for e in erros if e.startswith("ciclo")]
        self.assertEqual(len(ciclos), 1)
        for i in ("b-corpo", "b-pescoco", "b-cabeca"):
            self.assertIn(i, ciclos[0])

    def test_ids_pais_e_numeros(self):
        r = exemplo()
        r["ossos"][1]["id"] = "b-corpo"
        r["ossos"][2]["pai"] = "nao-existe"
        r["ossos"][3]["comprimento"] = -1
        r["ossos"][4]["limite"] = [1.0, 0.5]
        erros = " | ".join(m.validar(r)["erros"])
        for trecho in ("id repetido", "não existe", "negativo", "mínimo > máximo"):
            self.assertIn(trecho, erros)

    def test_pesos_r08(self):
        r = exemplo()
        inf = r["pesos"]["parte-braco-e"]["influencias"]
        inf[0] = [["b-braco-e", 0.7]]                                   # soma 0,7
        inf[1] = [["b-braco-e", 1.2], ["b-antebraco-e", -0.2]]           # negativo
        inf[2] = []                                                      # sem influência
        inf[3] = [[b, 0.2] for b in ("b-corpo", "b-pescoco", "b-cabeca", "b-braco-e", "b-antebraco-e")]
        erros = " | ".join(m.validar(r)["erros"])
        for trecho in ("soma 0.7000", "negativo", "sem influência", "5 influências"):
            self.assertIn(trecho, erros)


class Formato(unittest.TestCase):
    def test_round_trip_e_ordem_independente(self):
        r = exemplo()
        c = m.canonico(r)
        self.assertEqual(m.canonico(json.loads(c)), c)
        embaralhado = copy.deepcopy(r)
        embaralhado["ossos"].reverse()
        self.assertEqual(m.canonico(embaralhado), c)

    def test_ordem_pai_antes_do_filho(self):
        r = exemplo()
        ordem = m.ordem(r)
        pos = {i: k for k, i in enumerate(ordem)}
        for o in r["ossos"]:
            if o["pai"]:
                self.assertLess(pos[o["pai"]], pos[o["id"]])

    def test_fk_cadeia(self):
        r = exemplo()
        q = m.fk(r)
        (x, y), ang = q["b-cabeca"]
        self.assertAlmostEqual(x, 500)
        self.assertAlmostEqual(y, 900 - 220 - 60)
        self.assertAlmostEqual(ang, math.radians(-90))


class Editar(unittest.TestCase):
    def test_reparentar_mantem_pose_no_mundo(self):
        r = exemplo()
        novo = m.reparentar(r, "b-mecha-1", "b-pescoco")
        self.assertEqual(next(o for o in novo["ossos"] if o["id"] == "b-mecha-1")["pai"], "b-pescoco")
        self.assertTrue(mundo_igual(r, novo, ["b-mecha-1", "b-mecha-2", "b-mecha-3"]))
        self.assertTrue(m.validar(novo)["valido"])

    def test_reparentar_recusa_ciclo(self):
        with self.assertRaises(ValueError):
            m.reparentar(exemplo(), "b-corpo", "b-mecha-3")

    def test_remover_passa_filhos_e_pesos(self):
        r = exemplo()
        novo, rel = m.remover(r, "b-mecha-2")
        self.assertEqual(rel["filhos_reparentados"], ["b-mecha-3"])
        self.assertEqual(rel["pesos_movidos_para"], "b-mecha-1")
        self.assertEqual(rel["influencias_movidas"], 1)
        self.assertTrue(mundo_igual(r, novo, ["b-mecha-3"]))
        v = m.validar(novo)
        self.assertTrue(v["valido"], v["erros"])
        linha = novo["pesos"]["parte-mecha"]["influencias"][1]
        self.assertAlmostEqual(dict(linha)["b-mecha-1"], 0.7)

    def test_remover_raiz_sem_pai_vira_erro_visivel(self):
        r = exemplo()
        r["pesos"]["so-corpo"] = {"vertices": 1, "influencias": [[["b-corpo", 1.0]]]}
        novo, _ = m.remover(r, "b-corpo")
        self.assertTrue(any("sem influência" in e for e in m.validar(novo)["erros"]))

    def test_main(self):
        self.assertEqual(m.main([]), 0)


if __name__ == "__main__":
    unittest.main()
