"""E02 (rascunho): manequins próprios, medidas com faixa, sem distorção não intencional, glb conferido."""
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import e02_manequins as m  # noqa: E402


def mudar(nome, controle, fator=1.1):
    md = dict(m.PREDEFINICOES[nome])
    lo, hi, _ = m.CONTROLES[controle]
    md[controle] = min(hi, max(lo, md[controle] * fator))
    if md[controle] == m.PREDEFINICOES[nome][controle]:
        md[controle] = min(hi, max(lo, m.PREDEFINICOES[nome][controle] / fator))
    return md


class Medidas(unittest.TestCase):
    def test_predefinicoes_validas_e_tronco(self):
        for n, md in m.PREDEFINICOES.items():
            m.validar(md)
            self.assertGreaterEqual(m.tronco(md), m.TRONCO_MIN, n)
        self.assertLess(m.PREDEFINICOES["chibi"]["altura_cabecas"], 3)

    def test_fora_da_faixa_e_erro(self):
        md = dict(m.PREDEFINICOES["chibi"], bracos=9.0)
        with self.assertRaisesRegex(m.MedidasInvalidas, "bracos"):
            m.validar(md)

    def test_incoerente_e_erro_nao_correcao(self):
        md = dict(m.PREDEFINICOES["adulto-feminino"], pernas=4.6, altura_cabecas=5.5)
        with self.assertRaisesRegex(m.MedidasInvalidas, "incoerentes"):
            m.validar(md)

    def test_controle_desconhecido_e_versao(self):
        with self.assertRaisesRegex(m.MedidasInvalidas, "desconhecido"):
            m.validar(dict(m.PREDEFINICOES["chibi"], rabo=1.0))
        with self.assertRaisesRegex(m.MedidasInvalidas, "versão"):
            m.validar(dict(m.PREDEFINICOES["chibi"], versao=9))

    def test_persistencia_ida_e_volta(self):
        for md in m.PREDEFINICOES.values():
            texto = m.salvar(md)
            self.assertEqual(m.carregar(texto), m.validar(md))
            self.assertEqual(m.salvar(m.carregar(texto)), texto)


class SemDistorcao(unittest.TestCase):
    def test_cada_controle_so_mexe_no_que_declara(self):
        for nome in m.PREDEFINICOES:
            p0, k0 = m.corpo(m.PREDEFINICOES[nome])
            for controle, mexe in m.MEXE.items():
                p1, k1 = m.corpo(mudar(nome, controle))
                mudou_p = {x for x in p0 if p0[x] != p1[x]}
                mudou_k = {x for x in k0 if k0[x] != k1[x]}
                self.assertTrue(mudou_p | mudou_k, (nome, controle))
                self.assertLessEqual(mudou_p, mexe["partes"], (nome, controle, mudou_p - mexe["partes"]))
                self.assertLessEqual(mudou_k, mexe["marcos"], (nome, controle, mudou_k - mexe["marcos"]))

    def test_altura_escala_tudo_por_igual(self):
        md = m.PREDEFINICOES["adulto-masculino"]
        _, k0 = m.corpo(md)
        _, k1 = m.corpo(dict(md, altura_m=md["altura_m"] * 1.2))
        for x in k0:
            for a, b in zip(k0[x], k1[x]):
                self.assertAlmostEqual(b, a * 1.2, places=9)

    def test_simetria_e_pes_no_chao(self):
        for md in m.PREDEFINICOES.values():
            _, k = m.corpo(md)
            for x in k:
                if x.endswith("_e"):
                    e, d = k[x], k[x[:-2] + "_d"]
                    self.assertAlmostEqual(e[0], -d[0])
                    self.assertEqual(e[1:], d[1:])
            self.assertLess(k["tornozelo_e"][1], 0.1 * md["altura_m"] / md["altura_cabecas"] + 1e-9)
            self.assertAlmostEqual(k["topo"][1], md["altura_m"])
            self.assertGreater(k["olho_e"][0], 0)  # esquerdo do personagem em +X


class Glb(unittest.TestCase):
    def test_bytes_iguais_e_registro(self):
        for n, md in m.PREDEFINICOES.items():
            self.assertEqual(m.glb(n, md), m.glb(n, dict(md)))
        self.assertEqual(m.conferir(), [])

    def test_leitura_conferida_e_marcos(self):
        reg = json.loads(m.REGISTRO.read_text(encoding="utf-8"))
        for n, md in m.PREDEFINICOES.items():
            doc = m.ler_glb(m.glb(n, md))
            self.assertEqual(doc["extras"]["ivt"]["medidas"], {"versao": 1, **m.validar(md)})
            k = m.marcos_do_glb(doc)
            self.assertTrue(set(reg["marcos_obrigatorios"]) <= set(k))
            _, esperado = m.corpo(md)
            for x in esperado:
                for a, b in zip(k[x], esperado[x]):
                    self.assertAlmostEqual(a, b, places=5)

    def test_hostis_sao_recusados(self):
        bom = m.glb("chibi", m.PREDEFINICOES["chibi"])
        with self.assertRaises(ValueError):
            m.ler_glb(bom[:-4])
        with self.assertRaises(ValueError):
            m.ler_glb(b"glTF" + bom[4:8] + struct.pack("<I", 999) + bom[12:])
        # índice apontando além dos vértices
        n_js = struct.unpack_from("<I", bom, 12)[0]
        doc = json.loads(bom[20:20 + n_js])
        ini = 20 + n_js + 8 + doc["bufferViews"][1]["byteOffset"]
        ruim = bom[:ini] + struct.pack("<H", 60000) + bom[ini + 2:]
        with self.assertRaisesRegex(ValueError, "índice"):
            m.ler_glb(ruim)

    def test_hash_mudado_e_pego(self):
        reg = json.loads(m.REGISTRO.read_text(encoding="utf-8"))
        self.assertEqual(set(reg["manequins"]), set(m.PREDEFINICOES))
        for item in reg["manequins"].values():
            self.assertEqual(item["licenca"], "BSD-2-Clause")
            self.assertEqual(len(item["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
