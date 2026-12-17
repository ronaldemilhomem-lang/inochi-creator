"""Contrato das evidências do ensaio P19 com o editor Windows."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from p19_retomada_ci import conferir


class EvidenciasRetomada(unittest.TestCase):
    def setUp(self):
        sessao = {"numero": 1, "faltou": [], "amostrador_parcial": False,
                  "rastreio": {"fonte": "sintetica", "fps": 20}, "editor": {"fps": 25, "falhas_envio": 0,
                  "spout": {"modo_cpu": True, "enviados": 120, "falhas": 0}},
                  "receptor": {"quadros_novos": 120}, "latencia_estimada_p95_ms": 80}
        ab = {"Midori.inx": {"abertas": "1/1"}, "Aka.inx": {"abertas": "1/1"}}
        self.antes = {"parcial": True, "aberturas": ab, "sessoes": [sessao],
                      "coleta_em_andamento": {"numero": 2, "parcial": True, "amostras": 1}}
        self.depois = {"parcial": False, "preflight_faltou": [], "preflight": dict(sessao),
                       "aberturas": copy.deepcopy(ab), "sessoes": [copy.deepcopy(sessao), dict(sessao, numero=2)],
                       "metas": {str(i): {"resultado": "inconclusiva"} for i in range(5)},
                       "retomada": {"origem_sha256": "abc", "sessoes_reutilizadas": 1,
                                    "aberturas_reutilizadas": True}}

    def test_fluxo_completo(self):
        conferir(self.antes, self.depois, "abc")

    def test_transporte_invalido_em_cada_fase(self):
        for fase in ("preflight", 0, 1):
            with self.subTest(fase=fase):
                dados = copy.deepcopy(self.depois)
                s = dados["preflight"] if fase == "preflight" else dados["sessoes"][fase]
                s["editor"] = copy.deepcopy(s["editor"])
                del s["editor"]["spout"]["modo_cpu"]
                antes = copy.deepcopy(self.antes)
                antes["sessoes"][0] = dados["sessoes"][0]
                with self.assertRaisesRegex(RuntimeError, "Spout2"):
                    conferir(antes, dados, "abc")

    def test_origem_errada(self):
        with self.assertRaises(RuntimeError):
            conferir(self.antes, self.depois, "outro")

    def test_primeira_sessao_alterada(self):
        self.depois["sessoes"][0]["editor"]["fps"] = 30
        with self.assertRaises(RuntimeError):
            conferir(self.antes, self.depois, "abc")

    def test_ensaio_nao_aprova_meta(self):
        self.depois["metas"]["0"]["resultado"] = "aprovada"
        with self.assertRaises(RuntimeError):
            conferir(self.antes, self.depois, "abc")

    def test_segunda_sessao_sem_telemetria(self):
        self.depois["sessoes"][1]["amostrador_parcial"] = True
        with self.assertRaises(RuntimeError):
            conferir(self.antes, self.depois, "abc")
