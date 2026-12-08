"""P10: referência 3D.

As partes puras rodam sempre. O leitor em D roda quando há `ldc2` no PATH, como no CI.
"""
import json
import math
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p10"))
import cabeca  # noqa: E402
import p10_ref3d as pr  # noqa: E402


class HeadTests(unittest.TestCase):
    def test_glb_is_deterministic_and_well_formed(self):
        a, b = cabeca.gerar(), cabeca.gerar()
        self.assertEqual(a, b)
        magic, version, total = struct.unpack_from("<4sII", a)
        self.assertEqual((magic, version, total), (b"glTF", 2, len(a)))
        size, kind = struct.unpack_from("<I4s", a, 12)
        doc = json.loads(a[20:20 + size])
        self.assertEqual(kind, b"JSON")
        names = {n.get("name") for n in doc["nodes"]}
        self.assertTrue(set(cabeca.MARCOS) <= names)
        self.assertIn("KHR_materials_unlit", doc["extensionsUsed"])

    def test_angle_convention(self):
        # ax > 0: o nariz vai para a direita da tela; ay > 0: sobe; az > 0: o topo vai para a direita
        nose = cabeca.MARCOS["nariz"][0]
        top = cabeca.MARCOS["topo"][0]
        x0, y0 = cabeca.projetar(nose, (0, 0, 0), 512, 512)
        self.assertGreater(cabeca.projetar(nose, (30, 0, 0), 512, 512)[0], x0)
        self.assertLess(cabeca.projetar(nose, (0, 30, 0), 512, 512)[1], y0)
        self.assertGreater(cabeca.projetar(top, (0, 0, 30), 512, 512)[0], cabeca.projetar(top, (0, 0, 0), 512, 512)[0])
        # o olho esquerdo do personagem (+X) aparece à direita da tela de frente
        self.assertGreater(cabeca.projetar(cabeca.MARCOS["olho_esquerdo"][0], (0, 0, 0), 512, 512)[0], 256)
        # centro da tela em pixel: 256,256 (centro do pixel em +0,5)
        self.assertEqual(cabeca.projetar((0, 0, 0), (0, 0, 0), 512, 512), (256.0, 256.0))
        self.assertEqual(cabeca.projetar((0, 0, 0), (0, 0, 0), 512, 512, perspectiva=False), (256.0, 256.0))

    def test_marker_visibility(self):
        front = {n: cabeca.situacao_marco(n, (0, 0, 0)) for n in cabeca.MARCOS}
        self.assertEqual(front["nariz"], "inteiro")
        self.assertEqual(front["olho_esquerdo"], "inteiro")
        # virada de 80 graus para a direita da tela: a orelha esquerda (+X) some atrás da cabeça
        self.assertEqual(cabeca.situacao_marco("orelha_esquerda", (80, 0, 0)), "oculto")
        self.assertEqual(cabeca.situacao_marco("orelha_direita", (80, 0, 0)), "inteiro")
        self.assertFalse(cabeca.visivel((0, 0, -0.55), (0, 0, 0)))
        self.assertTrue(cabeca.visivel((0, 0, 0.6), (0, 0, 0)))


class CheckTests(unittest.TestCase):
    def test_projection_cases(self):
        cases = pr.projection_cases()
        self.assertEqual(len(cases), 74)
        self.assertEqual(sum(1 for c in cases if not c["perspectiva"]), 5)
        self.assertIn({"angulos": [0, 0, 0], "perspectiva": True}, cases)

    def test_check_projection_exact_and_shifted(self):
        cases = [{"angulos": [0, 0, 0], "perspectiva": True}, {"angulos": [80, 0, 0], "perspectiva": True}]
        measured = []
        for c in cases:
            marks = []
            for name in pr.MARK_NAMES:
                centre = cabeca.MARCOS[name][0]
                sit = cabeca.situacao_marco(name, c["angulos"])
                x, y = cabeca.projetar(centre, c["angulos"], 512, 512)
                marks.append([0 if sit == "oculto" else 500, x, y])
            measured.append({"marcas": marks})
        out = pr.check_projection(cases, measured, 512, 512)
        self.assertAlmostEqual(out["marcos_inteiros_erro_max_px"], 0.0)
        self.assertEqual(out["oculto_aparece"], 0)
        self.assertGreater(out["inteiro"], 3)
        measured[0]["marcas"][2][1] += 1.0   # nariz um pixel para o lado
        out = pr.check_projection(cases, measured, 512, 512)
        self.assertAlmostEqual(out["marcos_inteiros_erro_max_px"], 1.0)
        self.assertEqual(out["pior"]["marco"], "nariz")
        measured[1]["marcas"][pr.MARK_NAMES.index("orelha_esquerda")][0] = 7
        self.assertEqual(pr.check_projection(cases, measured, 512, 512)["oculto_aparece"], 1)

    def test_png(self):
        data = pr.png(bytes([255, 0, 0, 255] * 4), 2, 2)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (2, 2))

    def test_hostile_files(self):
        with tempfile.TemporaryDirectory() as temp:
            files = pr.hostile(Path(temp))
            names = {f.name for f in files}
            self.assertEqual(len(files), 19)
            self.assertEqual((Path(temp) / "h_chave_repetida.gltf").read_text().count('"scene": 0'), 2)
            self.assertTrue(pr.HOSTIS_VALIDOS <= names)
            valid = json.loads((Path(temp) / "h_valido.gltf").read_text())
            self.assertEqual(valid["accessors"][0]["count"], 3)
            cyc = json.loads((Path(temp) / "h_no_em_ciclo.gltf").read_text())
            self.assertEqual(cyc["nodes"][1]["children"], [0])
            glb = (Path(temp) / "h_glb_tamanho_mentido.glb").read_bytes()
            self.assertGreater(struct.unpack_from("<I", glb, 8)[0], len(glb))
        verdict = pr.hostile_verdict({"por_arquivo": {"h_valido.gltf": "ok", "h_no_em_ciclo.gltf": "queda",
                                                       "h_filho_inexistente.gltf": "ok", "h_cadeia_de_nos_longa.gltf": "erro"}})
        self.assertEqual(verdict, {"aceitou_invalido": ["h_filho_inexistente.gltf"], "recusou_valido": ["h_cadeia_de_nos_longa.gltf"],
                                   "quedas_ou_falhas": ["h_no_em_ciclo.gltf"]})

    def test_mutations_are_reproducible(self):
        with tempfile.TemporaryDirectory() as temp:
            seed = Path(temp) / "s.glb"
            seed.write_bytes(cabeca.gerar())
            a = [p.read_bytes() for p in pr.mutations([seed], 10, Path(temp) / "a")]
            b = [p.read_bytes() for p in pr.mutations([seed], 10, Path(temp) / "b")]
            self.assertEqual(a, b)
            self.assertTrue(all(x != seed.read_bytes() for x in a))

    def test_run_batch_counts_crashes(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            files = [work / f"f{i}" for i in range(4)]
            for f in files:
                f.write_text("x")
            # "leitor" que morre no terceiro arquivo e diz erro no segundo
            fake = work / "fake.py"
            fake.write_text("import sys\nfor i, l in enumerate(open(sys.argv[2])):\n"
                            "    l = l.strip()\n    if l.endswith('f2'): sys.exit(3)\n"
                            "    print(l + '\\t' + ('erro' if l.endswith('f1') else 'ok'), flush=True)\n")
            out = pr.run_batch([sys.executable, str(fake)], files, work)
            self.assertEqual((out["ok"], out["erro"], out["queda"]), (2, 1, 1))
            self.assertEqual(out["por_arquivo"]["f2"], "queda")

    def test_summary_and_editor_ok(self):
        steps = [{"acao": "ref3d", "ok": True, "vertices": 1, "triangulos": 1, "primitivas": 1, "ms_leitura": 0.1, "ms_envio": 1.0},
                 {"acao": "ref3d_conflito", "ok": True, "casos": [{"bytes_diferentes": 0, "pixels_da_cena": 10, "estado_diferente": []}],
                  "iguais": 1, "base_bytes_diferentes": 0, "estados_conferidos": 58, "viewport": [8, 8], "erros_antes": [1282], "erros_inochi2d": [1282],
                  "erros_captura": [], "erros_ref3d": []},
                 {"acao": "ref3d_conflito", "ok": True, "casos": [{"bytes_diferentes": 9, "pixels_da_cena": 10,
                                                                   "estado_diferente": ["POLYGON_MODE"]}], "iguais": 0}]
        for _ in range(3):
            steps.append({"acao": "ref3d_ciclos", "ok": True, "objetos_vivos": 0, "erros_gl": [], "memoria_antes": 1000,
                          "memoria_por_25_ciclos": [1000, 1000, 1000, 1000]})
        steps.append({"acao": "ref3d_fim", "ok": True, "objetos_vivos": 0, "programa_comum_vivo": False, "erros_gl": []})
        report = {"processo": {"concluido": True}, "passos": steps,
                  "projecao": {"marcos_inteiros_erro_max_px": 0.2, "inteiro_sem_pixel": 0, "oculto_aparece": 0, "erros_gl": []}}
        summ = pr.summary(report)
        self.assertEqual(summ["controle"]["bytes_diferentes"], 9)
        self.assertEqual(summ["vazamento"]["fracao"], 0)
        self.assertGreater(summ["vazamento"]["kb_alocados_por_ciclo"], 2560)
        self.assertTrue(pr.editor_ok(summ))
        # erro do OpenGL vindo da referência 3D reprova; o do Inochi2D só é registrado
        steps[1]["erros_ref3d"] = [1282]
        self.assertFalse(pr.editor_ok(pr.summary(report)))
        steps[1]["erros_ref3d"] = []
        steps[1]["base_bytes_diferentes"] = 5   # a cena muda sozinha entre dois desenhos: não vale
        self.assertFalse(pr.editor_ok(pr.summary(report)))
        steps[1]["base_bytes_diferentes"] = 0
        steps[2]["casos"][0]["bytes_diferentes"] = 0   # o controle não pegou: a comparação não vale
        self.assertFalse(pr.editor_ok(pr.summary(report)))

    def test_catalog(self):
        cat = json.loads(pr.CATALOG.read_text(encoding="utf-8"))["fontes"]
        self.assertEqual(set(cat), {"modelos_exemplo", "fastgltf", "simdjson", "simdutf", "cgltf", "raylib"})
        for name, c in cat.items():
            if "baixar" in c:
                self.assertTrue(all(d["url"].startswith("https://github.com/") and len(d["sha256"]) == 64 for d in c["baixar"].values()))
                continue
            self.assertEqual(len(c["commit"]), 40)
            self.assertTrue(all(len(h) == 64 for h in c["arquivos"].values()))
            pats = [s.strip("/") for s in c["sparse"]]
            self.assertTrue(all(any(f == s or f.startswith(s + "/") for s in pats) for f in c["arquivos"]), name)
        self.assertTrue(set(cat["modelos_exemplo"]["modelos"]) <= set(cat["modelos_exemplo"]["arquivos"]))
        self.assertTrue(set(cat["fastgltf"]["fontes_compiladas"]) <= set(cat["fastgltf"]["arquivos"]))


@unittest.skipUnless(shutil.which("ldc2"), "ldc2 no PATH")
class ReaderTests(unittest.TestCase):
    def test_d_reader(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            built = pr.build_d(work / "p10_gltf")
            self.assertTrue(built["unittest_ok"], built["unittest_saida"])
            self.assertTrue(built["executavel_ok"], built["executavel_erro"])
            head = work / "cabeca.glb"
            head.write_bytes(cabeca.gerar())
            rows = pr.read_models([str(built["exe"])], [head])
            self.assertTrue(rows[0]["ok"])
            self.assertEqual((rows[0]["primitivas"], rows[0]["vertices"]), (8, 2818))
            res = pr.run_batch([str(built["exe"])], pr.hostile(work / "h"), work)
            verdict = pr.hostile_verdict(res)
            self.assertEqual(verdict["aceitou_invalido"], [])
            self.assertEqual(verdict["quedas_ou_falhas"], [])
            self.assertEqual(res["por_arquivo"]["h_valido.gltf"], "ok")


if __name__ == "__main__":
    unittest.main()
