"""P16 (parte do Claude): métricas de tempo das trilhas com respostas conhecidas. Não precisa de
eSpeak, Rhubarb nem do piloto do Codex (isso fica no job lipsync-p16 do CI)."""
import sys
import types
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # o passo de testes da fundação roda antes de instalar o numpy
    raise unittest.SkipTest("numpy ausente")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import p16_tempo as t  # noqa: E402


def seg(ini, fim, f):
    return {"ini": ini, "fim": fim, "fonema": f, "classe": t.classe(f)}


# "_ a p a m a _" com a pausa das pontas já somada
VERDADE = [seg(0.0, 0.15, "_"), seg(0.15, 0.35, "a"), seg(0.35, 0.45, "p"), seg(0.45, 0.65, "a"),
           seg(0.65, 0.75, "m"), seg(0.75, 0.95, "a"), seg(0.95, 1.10, "_")]
for s in VERDADE:
    if s["classe"] == "bilabial":
        s["fechado_ini"], s["fechado_ate"] = s["ini"], s["fim"]


def trilha(cues, dur=1.10, atraso=0.0):
    out, ini = [], 0.0
    for fim, v in cues:
        fim = dur if fim == dur else fim + atraso
        out.append({"start": ini, "end": fim, "value": v})
        ini = fim
    return {"schema_version": 1, "method": "teste", "duration": dur, "mouthCues": out}


PERFEITA = [(0.15, "X"), (0.35, "D"), (0.45, "A"), (0.65, "D"), (0.75, "A"), (0.95, "D"), (1.10, "X")]


class Classes(unittest.TestCase):
    def test_classes(self):
        self.assertEqual([t.classe(f) for f in ("_:", "p", "m", "f", "a", "&U~", "w", "dZ", "'i", ",aI")],
                         ["silencio", "bilabial", "bilabial", "labiodental", "vogal", "vogal", "semivogal", "consoante",
                          "vogal", "vogal"])

    def test_segmentos_contiguos_com_deslocamento(self):
        s = t.segmentos([(0.0, "a"), (0.1, "p"), (0.1, "p"), (0.2, "_")], 0.3, 0.15)
        self.assertEqual([(round(x["ini"], 2), round(x["fim"], 2), x["fonema"]) for x in s],
                         [(0.15, 0.25, "a"), (0.25, 0.35, "p"), (0.35, 0.45, "_")])


class Metricas(unittest.TestCase):
    def test_trilha_perfeita(self):
        m = t.medir(VERDADE, trilha(PERFEITA))
        self.assertEqual(m["vogal_fechada_pct"], 0.0)
        self.assertEqual(m["atraso_ms"], 0.0)
        self.assertGreater(m["correlacao"], 0.9)
        self.assertEqual((m["bilabiais"], m["bilabiais_fechadas"]), (2, 2))
        self.assertEqual(m["bilabiais_por_fonema"], {"m": "1/1", "p": "1/1"})
        self.assertEqual((m["primeira_abertura_ms"], m["ultimo_fechamento_ms"]), (0.0, 0.0))

    def test_atraso_positivo_e_negativo(self):
        self.assertEqual(t.medir(VERDADE, trilha(PERFEITA, atraso=0.06))["atraso_ms"], 60.0)
        self.assertEqual(t.medir(VERDADE, trilha(PERFEITA, atraso=-0.04))["atraso_ms"], -40.0)

    def test_sem_fechamento_e_sem_pausa(self):
        aberta = [(0.15, "X"), (0.95, "C"), (1.10, "X")]
        m = t.medir(VERDADE, trilha(aberta))
        self.assertEqual(m["bilabiais_fechadas"], 0)
        verdade = VERDADE[:3] + [seg(0.45, 0.60, "_")] + VERDADE[4:]
        m = t.medir(verdade, trilha(aberta))
        self.assertEqual((m["pausas_internas"], m["pausas_detectadas"]), (1, 0))

    def test_resumo_e_metas(self):
        linhas = [{"metodos": {"bom": t.medir(VERDADE, trilha(PERFEITA)),
                               "atrasado": t.medir(VERDADE, trilha(PERFEITA, atraso=0.08))}}] * 3
        r = t.resumir(linhas)
        self.assertEqual(r["bom"]["avaliacao"], {"atraso": "aprovada", "bilabiais": "aprovada",
                                                 "vogais_abertas": "aprovada", "pausas": "inconclusiva"})
        self.assertFalse(r["bom"]["todas_aprovadas"])
        self.assertEqual(r["atrasado"]["avaliacao"]["atraso"], "reprovada")
        self.assertEqual(r["bom"]["bilabiais"], "6/6")


class Oclusiva(unittest.TestCase):
    def test_oclusao_silenciosa_vem_antes_do_evento(self):
        taxa = 1000
        audio = np.r_[np.full(200, 1000.0), np.zeros(60), np.full(200, 1000.0)]  # vogal, 60 ms mudo, vogal
        segs = [seg(0.0, 0.26, "a"), seg(0.26, 0.29, "p"), seg(0.29, 0.46, "a")]
        out = t.ajustar_oclusivas(segs, audio, taxa, 0.0)
        self.assertAlmostEqual(out[1]["fechado_ini"], 0.20, places=2)
        self.assertAlmostEqual(out[1]["fechado_ate"], 0.26, places=2)
        self.assertAlmostEqual(out[0]["fim"], out[1]["ini"])

    def test_b_sonoro_fecha_no_proprio_intervalo(self):
        audio = np.full(500, 1000.0)
        out = t.ajustar_oclusivas([seg(0.0, 0.3, "a"), seg(0.3, 0.36, "b"), seg(0.36, 0.5, "a")], audio, 1000, 0.0)
        self.assertEqual((out[1]["fechado_ini"], out[1]["fechado_ate"]), (0.3, 0.36))
        self.assertEqual(out[0]["fim"], 0.3)

    def test_p_sem_silencio_ganha_oclusao_padrao(self):
        audio = np.full(500, 1000.0)
        out = t.ajustar_oclusivas([seg(0.0, 0.3, "a"), seg(0.3, 0.33, "p"), seg(0.33, 0.5, "a")], audio, 1000, 0.0)
        self.assertAlmostEqual(out[1]["fechado_ini"], 0.25, places=3)


class Correcao(unittest.TestCase):
    def test_deslocar_mantem_trilha_valida(self):
        def make_track(metodo, dur, cues):
            fim = 0.0
            for c in cues:
                assert abs(c["start"] - fim) < 1e-6 and c["start"] < c["end"]
                fim = c["end"]
            assert abs(fim - dur) < 1e-6
            return {"schema_version": 1, "method": metodo, "duration": dur, "mouthCues": cues}
        lip = types.SimpleNamespace(make_track=make_track)
        adiantada = trilha(PERFEITA, atraso=-0.03)
        corrigida = t.deslocar(lip, adiantada, 0.03)
        self.assertEqual(t.medir(VERDADE, corrigida)["atraso_ms"], 0.0)
        self.assertEqual(corrigida["method"], "teste+manual")
        # deslocar além do começo some com o intervalo e mantém a cobertura
        t.deslocar(lip, trilha(PERFEITA), -0.2)


class Bilabial(unittest.TestCase):
    """Sinal com resposta conhecida: vogal forte com energia em 700 e 1200 Hz, nasal fraca em 200 Hz."""

    @staticmethod
    def som(partes):
        import p16_bilabial as b
        out = []
        for seg, tipo in partes:
            t_ = np.arange(int(seg * b.RATE)) / b.RATE
            if tipo == "vogal":
                out.append(0.3 * np.sin(2 * np.pi * 700 * t_) + 0.2 * np.sin(2 * np.pi * 1200 * t_))
            elif tipo == "nasal":
                out.append(0.08 * np.sin(2 * np.pi * 200 * t_))
            else:
                out.append(np.zeros_like(t_))
        return np.concatenate(out)

    def make_track(self, metodo, dur, cues):
        fim = 0.0
        for c in cues:
            self.assertAlmostEqual(c["start"], fim, places=6)
            fim = c["end"]
        self.assertAlmostEqual(fim, dur, places=6)
        return {"schema_version": 1, "method": metodo, "duration": dur, "mouthCues": cues}

    def test_nasal_entre_vogais_fecha(self):
        import p16_bilabial as b
        x = self.som([(0.1, "x"), (0.2, "vogal"), (0.08, "nasal"), (0.2, "vogal"), (0.1, "x")])
        dur = len(x) / b.RATE
        trilha = {"schema_version": 1, "method": "teste", "duration": dur,
                  "mouthCues": [{"start": 0.0, "end": 0.1, "value": "X"}, {"start": 0.1, "end": 0.58, "value": "D"},
                                {"start": 0.58, "end": dur, "value": "X"}]}
        out = b.fechar_bilabiais(x, trilha, self.make_track)
        a = [c for c in out["mouthCues"] if c["value"] == "A"]
        self.assertEqual(len(a), 1)
        self.assertLess(abs(a[0]["start"] - 0.30), 0.04)
        self.assertLess(abs(a[0]["end"] - 0.38), 0.04)
        self.assertEqual(out["method"], "teste+bilabial")

    def test_vogal_sozinha_nao_fecha(self):
        import p16_bilabial as b
        x = self.som([(0.1, "x"), (0.5, "vogal"), (0.1, "x")])
        self.assertFalse(b.quadros_fechados(x)[15:55].any())


class Reamostrar(unittest.TestCase):
    def test_tamanho_e_sem_atraso(self):
        x = np.zeros(22050)
        x[11025] = 1.0
        y = t.reamostrar(x, 22050, 16000)
        self.assertEqual(len(y), 16000)
        self.assertLessEqual(abs(int(np.argmax(y)) - 8000), 1)


if __name__ == "__main__":
    unittest.main()
