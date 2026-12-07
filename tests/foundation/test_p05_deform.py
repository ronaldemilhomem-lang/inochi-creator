"""P05: tarefas de referência, métricas de deformação e ferramentas das bibliotecas.

O deformador de caminho original roda no editor (passo P05 do job windows-fork) e o harness do
libigl roda com P05_DEPS (saída de `p05_candidates.py fetch`); aqui ficam as partes puras.
"""
import copy
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p05_candidates as pc  # noqa: E402
import p05_deform as pd  # noqa: E402

ROOT_PT, TIP_PT = (34.0, 96.0), (478.0, 96.0)


class TaskTests(unittest.TestCase):
    def test_bend_is_an_arc_with_the_same_length(self):
        task = pd.Task("dobrar90", ROOT_PT, TIP_PT)
        spec = task.spec()
        radius = task.span / (math.pi / 2)
        base = spec["pose"][0]
        # Integração numérica com passo de 0,25 px: erro bem abaixo de 0,001 px.
        self.assertAlmostEqual(spec["pose"][-1][0], base[0] + radius, places=3)
        self.assertAlmostEqual(spec["pose"][-1][1], base[1] + radius, places=3)
        self.assertEqual([round(math.degrees(a), 6) for a in spec["angulos"]], [0, 22.5, 45, 67.5, 90])

    def test_rigid_tasks_keep_distances_and_half_is_half(self):
        for name in ("transladar", "girar45"):
            task = pd.Task(name, ROOT_PT, TIP_PT)
            a, b = (100.0, 80.0), (400.0, 120.0)
            self.assertAlmostEqual(math.dist(task.map(a), task.map(b)), math.dist(a, b), places=6)
        half = pd.Task("girar45", ROOT_PT, TIP_PT, 0.5).spec()
        self.assertAlmostEqual(math.degrees(half["angulos"][0]), 22.5)

    def test_stretch_only_between_the_end_control_points(self):
        task = pd.Task("esticar", ROOT_PT, TIP_PT)
        spec = task.spec()
        self.assertAlmostEqual(spec["pose"][-1][0] - spec["pose"][0][0], 1.3 * task.span, places=6)
        # A ponta depois do último ponto de controle só translada.
        tip = task.map((TIP_PT[0], 96.0))
        self.assertAlmostEqual(tip[0] - spec["pose"][-1][0], TIP_PT[0] - spec["repouso"][-1][0], places=6)

    def test_handles_are_small_pins_with_at_least_three_vertices(self):
        vertices = [[x, y] for x in range(0, 500, 40) for y in (60.0, 96.0, 132.0)]
        regions = pd.handles(vertices, pd.task("dobrar90", ROOT_PT, TIP_PT))
        self.assertEqual(len(regions), pd.CONTROL_POINTS)
        self.assertTrue(all(len(r) >= pd.HANDLE_MIN for r in regions))

    def test_path_is_extended_beyond_both_ends(self):
        spec = pd.task("dobrar90", ROOT_PT, TIP_PT)
        rest, pose = pd.path_points(spec)
        self.assertEqual((len(rest), len(pose)), (pd.CONTROL_POINTS + 2, pd.CONTROL_POINTS + 2))
        self.assertLess(rest[0][0], ROOT_PT[0])
        self.assertGreater(rest[-1][0], TIP_PT[0])
        # Na pose, a extensão segue a tangente da ponta (90°: para baixo).
        self.assertAlmostEqual(pose[-1][0], pose[-2][0], places=6)
        self.assertGreater(pose[-1][1], pose[-2][1])


class MetricsTests(unittest.TestCase):
    rest = [[0, 0], [10, 0], [0, 10], [10, 10]]
    tris = [0, 1, 2, 1, 3, 2]

    def test_rotation_is_free_and_flip_is_inverted(self):
        rotated = [list(pd.rotate(v, 0.7)) for v in self.rest]
        result = pd.metrics(self.rest, self.tris, rotated)
        self.assertEqual((result["invertidos"], result["conformal_p95"], result["isometrica_p95"]), (0, 1.0, 1.0))
        flipped = [[v[0], -v[1]] for v in self.rest]
        self.assertEqual(pd.metrics(self.rest, self.tris, flipped)["invertidos"], 2)

    def test_stretch_singular_values_and_area(self):
        stretched = [[1.5 * v[0], v[1]] for v in self.rest]
        result = pd.metrics(self.rest, self.tris, stretched)
        self.assertEqual((result["conformal_p95"], result["razao_area_total"], result["isometrica_p95"]), (1.5, 1.5, 1.5))

    def test_non_finite_vertex_counts_as_inverted(self):
        broken = copy.deepcopy(self.rest)
        broken[3] = [math.nan, 1.0]
        result = pd.metrics(self.rest, self.tris, broken)
        self.assertEqual((result["vertices_nao_finitos"], result["invertidos"]), (1, 1))

    def test_loose_component_is_reported_apart(self):
        mesh = {"vertices": self.rest + [[400, 300], [410, 300], [400, 310]], "indices": self.tris + [4, 5, 6]}
        task = pd.Task("transladar", (0.0, 5.0), (10.0, 5.0))
        deformed = [list(task.map(v)) for v in mesh["vertices"][:4]] + [[400, 300], [410, 300], [400, 310]]
        result = pd.evaluate(mesh, deformed, task)
        self.assertEqual((result["vertices_sem_alca"], result["deslocamento_sem_alca_max"]), (3, 0.0))
        self.assertEqual(result["erro_ideal_max"], 0.0)

    def test_loose_policy_moves_islands_with_the_nearest_frame(self):
        strip = [[34.0 + 37 * i, 76.0 + 20 * j] for j in range(3) for i in range(13)]
        tris = [k for j in range(2) for i in range(12)
                for k in (j * 13 + i, j * 13 + i + 1, (j + 1) * 13 + i + 1, j * 13 + i, (j + 1) * 13 + i + 1, (j + 1) * 13 + i)]
        island = [[470.0, 200.0], [480.0, 200.0], [470.0, 210.0]]
        mesh = {"malha": "ilha", "vertices": strip + island, "indices": tris + [39, 40, 41],
                "eixo": {"raiz": [34.0, 96.0], "ponta": [478.0, 96.0]}}
        sub, keep, groups = pd.split_loose(mesh)
        self.assertEqual((len(sub["vertices"]), len(sub["indices"])), (39, len(tris)))
        self.assertEqual([(m, k) for m, k in groups], [([39, 40, 41], pd.CONTROL_POINTS - 1)])
        task = pd.Task("girar45", [34.0, 96.0], [478.0, 96.0])
        out = pd.compose(mesh, keep, groups, [list(task.map(v)) for v in sub["vertices"]], "girar45", 1.0)
        # Rotação rígida: a ilha acompanha o quadro do último ponto, que gira 45° como o resto.
        for v, r in zip(out[39:], island):
            self.assertAlmostEqual(math.dist(v, task.map(r)), 0.0, places=6)

    def test_cage_transfers_reproduce_rigid_motion_and_leave_unmasked_vertices(self):
        mesh = {"malha": "c", "vertices": [[40.0 + 30 * i, 80.0 + 16 * j] for j in range(3) for i in range(14)],
                "indices": [], "eixo": {"raiz": [34.0, 96.0], "ponta": [478.0, 96.0]}}
        task = pd.Task("girar45", [34.0, 96.0], [478.0, 96.0])
        for size in pd.CAGE_SIZES:
            grid = pd.transfer_grid(pd.grid_weights(mesh, size), task)
            group = pd.transfer_meshgroup(pd.meshgroup_lookup(mesh, size), mesh, task)
            for out in (grid, group):
                self.assertLess(max(math.dist(v, task.map(r)) for v, r in zip(out, mesh["vertices"])), 1e-9)
        # No MeshGroup, um vértice cujo pixel não tem triângulo fica parado. A gaiola passa 1 px
        # de cada vértice, então isso só acontece se o dono faltar: simulado aqui.
        nodes, tris, owner = pd.meshgroup_lookup(mesh, 3)
        self.assertNotIn(-1, owner)
        owner[0] = -1
        moved = pd.transfer_meshgroup((nodes, tris, owner), mesh, task)
        self.assertEqual(moved[0], mesh["vertices"][0])

    def test_principal_axis_root_is_the_upper_end(self):
        width, height = 20, 60
        alpha = bytes(255 if 5 <= x < 15 else 0 for y in range(height) for x in range(width))
        root, tip = pd.principal_axis(width, height, alpha)
        self.assertLess(root[1], tip[1])
        self.assertAlmostEqual(root[0], 10.0)

    def test_harness_input_lists_every_pose_and_handle_target(self):
        mesh = {"vertices": [[x, y] for x in range(30, 490, 23) for y in (70.0, 96.0, 122.0)], "eixo": {"raiz": ROOT_PT, "ponta": TIP_PT}}
        mesh["indices"] = [0, 1, 3]
        lines = pd.harness_input(mesh).splitlines()
        self.assertEqual(lines[0], f"V {len(mesh['vertices'])}")
        self.assertIn(f"P {2 * len(pd.TASKS)}", lines)
        self.assertIn("dobrar180 1.0", lines)

    def test_real_parts_are_long_parts_without_shadow_and_duplicates(self):
        temp = Path(tempfile.mkdtemp())
        files = {}
        for i, (name, digest) in enumerate([("Front Hair:: Left1", "a"), ("Front Hair:: Left1:: Shadow", "b"),
                                            ("Arm:: Left", "c"), ("Eye:: Left", "d"), ("Arm:: Left", "c")]):
            (temp / f"m-{i}.png").write_bytes(b"x")
            files[f"m-{i}.png"] = {"nos": [name], "sha256_pixels": digest}
        chosen = pd.select_real({"files": files}, temp, temp / "out")
        self.assertEqual(chosen, ["m-0.png", "m-2.png"])


class CompareTests(unittest.TestCase):
    def row(self, malha, metodo, tarefa, invertidos, quadro="pose", **extra):
        base = {"malha": malha, "tarefa": tarefa, "metodo": metodo, "quadro": quadro, "ok": True, "invertidos": invertidos,
                "razao_area_total": 1.0, "conformal_p95": 1.2, "erro_ideal_p95": 2.0, "erro_alvo_max": 0.5,
                "tempo_pose_ms": 1.0, "tempo_preparo_ms": 3.0}
        base.update(extra)
        return base

    def test_feasible_rows_follow_the_reference_and_groups_split_by_mesh_name(self):
        weights = {"peso_minimo_bruto": -0.01, "desvio_soma_bruto": 0.2, "desvio_soma_final": 0.0, "peso_minimo_final": 0.0,
                   "vertices_sem_influencia": 0, "vertices_com_mais_de_4": 0, "alcas": 5}
        rows = [self.row("Aka-001-e16", "referencia", "dobrar180", 4), self.row("Aka-001-e16", "referencia", "dobrar90", 0),
                self.row("Aka-001-e16", "m", "dobrar180", 9, pesos=weights), self.row("Aka-001-e16", "m", "dobrar90", 1, pesos=weights),
                self.row("faixa-e16", "m", "dobrar90", 0)]
        with tempfile.TemporaryDirectory() as temp:
            import gzip
            path = Path(temp) / "l.jsonl.gz"
            with gzip.open(path, "wt", encoding="utf-8") as handle:
                handle.write("\n".join(json.dumps(r) for r in rows) + "\n")
            result = pd.compare(pd.read_lines(path))
        real = result["reais|m"]
        self.assertEqual((real["linhas"], real["linhas_com_invertidos"], real["invertidos_total"]), (2, 2, 10))
        self.assertEqual((real["linhas_viaveis"], real["viaveis_com_invertidos"], real["invertidos_viaveis"]), (1, 1, 1))
        self.assertEqual(real["malhas_com_invertidos_por_tarefa"]["dobrar180"], 1)
        self.assertEqual(real["pesos"]["malhas"], 1)
        self.assertEqual(real["pesos"]["malhas_com_peso_final_negativo"], 0)
        self.assertEqual(result["sinteticas|m"]["linhas"], 1)
        self.assertNotIn("pesos", result["sinteticas|m"])


class CatalogTests(unittest.TestCase):
    def catalog(self):
        return json.loads(pc.CATALOG.read_text(encoding="utf-8"))

    def test_repository_catalog_passes(self):
        self.assertEqual(pc.check(self.catalog()), {"bibliotecas": 2, "pastas": 3, "adaptados": 2})

    def test_adapted_file_must_keep_the_notice(self):
        root = Path(tempfile.mkdtemp())
        (root / "tools").mkdir()
        (root / "tools/p05_plastic.hpp").write_text("// SPDX-License-Identifier: BSD-3-Clause\n", encoding="utf-8")
        with self.assertRaisesRegex(pc.CandidateError, "aviso"):
            pc.check(self.catalog(), root=root)

    def test_rejections(self):
        cases = {
            "commit": lambda lib: lib.update(commit="v2.6.4"),
            "host": lambda lib: lib.update(repositorio="https://example.com/a/b"),
            "licença": lambda lib: lib["licencas"][0].update(categoria="copyleft"),
            "pasta absoluta": lambda lib: lib["pastas"].update({"/etc": "0" * 64}),
            "permitido fora das pastas": lambda lib: lib["permitidos"].append("tutorial/"),
            "maturidade": lambda lib: lib["maturidade"].pop("commits"),
        }
        for name, change in cases.items():
            data = self.catalog()
            change(data["bibliotecas"][0])
            with self.subTest(name), self.assertRaises(pc.CandidateError):
                pc.check(data)

    def test_license_gate_rejects_copyleft_and_unknown_folders(self):
        deps = Path(tempfile.mkdtemp())
        headers = [str(deps / "libigl/include/igl/arap.h"), str(deps / "libigl/include/igl/copyleft/cgal/x.h"),
                   str(deps / "libigl/tutorial/a.h"), str(deps / "eigen/Eigen/Core"), "/usr/include/stdio.h"]
        gate = pc.license_gate(self.catalog(), deps, headers)
        self.assertEqual(gate["cabecalhos"], {"libigl": 3, "eigen": 1})
        self.assertEqual(len(gate["violacoes"]), 2)

    def test_manifest_hash_is_order_independent(self):
        files = [("b.h", b"2"), ("a.h", b"1")]
        self.assertEqual(pc.manifest_hash(files), pc.manifest_hash(list(reversed(files))))

    def test_windows_show_includes_and_gcc_depfile(self):
        text = "x.cpp\nNote: including file: C:\\deps\\libigl\\include\\igl\\arap.h\nNote: including file:  C:\\a b\\c.h\n"
        self.assertEqual(pc.header_paths(text, True), ["C:\\deps\\libigl\\include\\igl\\arap.h", "C:\\a b\\c.h"])
        self.assertEqual(pc.header_paths("out: a.cpp /x/igl/arap.h \\\n /x/Eigen/Core.h\n", False),
                         ["a.cpp", "/x/igl/arap.h", "/x/Eigen/Core.h"])


DEPS = os.environ.get("P05_DEPS")
COMPILER = "cl" if os.name == "nt" else os.environ.get("CXX", "g++")


@unittest.skipUnless(DEPS and shutil.which(COMPILER), "P05_DEPS (saída de fetch) e compilador C++")
class HarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = Path(tempfile.mkdtemp())
        cls.exe = cls.temp / ("p05_harness.exe" if os.name == "nt" else "p05_harness")
        cls.build = pc.build(json.loads(pc.CATALOG.read_text(encoding="utf-8")), Path(DEPS), cls.exe)
        # Faixa em grade regular 2 x 12 quadrados, eixo no meio.
        verts = [[34.0 + 37 * i, 76.0 + 20 * j] for j in range(3) for i in range(13)]
        tris = []
        for j in range(2):
            for i in range(12):
                a, b, c, d = j * 13 + i, j * 13 + i + 1, (j + 1) * 13 + i, (j + 1) * 13 + i + 1
                tris += [a, b, d, a, d, c]
        cls.mesh = {"malha": "grade", "imagem": "grade.png", "vertices": verts, "indices": tris,
                    "eixo": {"raiz": [34.0, 96.0], "ponta": [478.0, 96.0]}}

    def test_build_uses_only_allowed_headers(self):
        self.assertEqual(self.build["violacoes"], [])
        self.assertGreater(self.build["cabecalhos"]["libigl"], 0)

    def test_every_method_runs_and_rigid_tasks_are_exact_for_arap_and_skinning(self):
        rows = pd.run_harness(self.exe, [self.mesh], self.temp / "run")
        self.assertTrue(all(r["ok"] for r in rows), [r["erro"] for r in rows if not r["ok"]][:3])
        for r in rows:
            if r["quadro"] == "pose" and r["tarefa"] in ("transladar", "girar45") and r["metodo"] in ("arap", "bbw-lbs", "idw-lbs", "plastic", "nijilive-caminho"):
                with self.subTest(f"{r['metodo']} {r['tarefa']}"):
                    # O caminho do nijilive calcula em float, como o original: erro de 1e-4 px.
                    self.assertLess(r["erro_ideal_max"], 0.01 if r["metodo"] == "nijilive-caminho" else 1e-6)
        # R08 na forma escolhida (bbw-lbs4): pesos não negativos, soma 1, até 4 influências.
        chosen = [r["pesos"] for r in rows if r["metodo"] == "bbw-lbs4" and r.get("pesos")]
        self.assertTrue(chosen)
        for weights in chosen:
            self.assertLessEqual(weights["desvio_soma_final"], 1e-3)
            self.assertGreaterEqual(weights["peso_minimo_final"], 0)
            self.assertEqual(weights["vertices_com_mais_de_4"], 0)
            self.assertEqual(weights["vertices_sem_influencia"], 0)


if __name__ == "__main__":
    unittest.main()
