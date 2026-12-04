"""P04: catálogo dos candidatos, PGM de entrada e tabela (tools/p04_candidates.py).

O harness C++ e a busca das bibliotecas rodam no CI (passo P04 do job windows-fork); aqui ficam
as partes puras e o harness compilado só quando as bibliotecas já estão em P04_DEPS.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p04_candidates as pc  # noqa: E402
import p04_corpus as corpus  # noqa: E402
import p04_mesh_metrics as mm  # noqa: E402


def catalog():
    return json.loads(pc.CATALOG.read_text(encoding="utf-8"))


class CatalogTests(unittest.TestCase):
    def test_repository_catalog_passes(self):
        result = pc.check(catalog())
        self.assertEqual(result["bibliotecas"], 3)
        self.assertEqual(result["arquivos_externos_no_repositorio"], 0)

    def test_every_compiled_source_and_include_belongs_to_the_pinned_files(self):
        for lib in catalog()["bibliotecas"]:
            for source in lib["fontes"]:
                self.assertIn(source, lib["arquivos"])
            for folder in lib["include"]:
                self.assertTrue(any(path.startswith(folder + "/") for path in lib["arquivos"]), (lib["id"], folder))

    def test_rejections(self):
        def broken(change):
            data = copy.deepcopy(catalog())
            change(data["bibliotecas"][0])
            return data
        cases = {
            "commit": lambda lib: lib.update(commit="main"),
            "repositorio": lambda lib: lib.update(repositorio="https://gitlab.com/x/y"),
            "licença": lambda lib: lib["licencas"][0].update(categoria="copyleft"),
            "licença sem abrangência": lambda lib: lib["licencas"][0].pop("cobre"),
            "arquivo absoluto": lambda lib: lib["arquivos"].update({"/etc/passwd": "0" * 64}),
            "arquivo com ..": lambda lib: lib["arquivos"].update({"../x.h": "0" * 64}),
            "arquivo com unidade": lambda lib: lib["arquivos"].update({"C:/x.h": "0" * 64}),
            "arquivo com barra invertida": lambda lib: lib["arquivos"].update({"a\\x.h": "0" * 64}),
            "fonte fora da lista": lambda lib: lib["fontes"].append("CPP/outro.cpp"),
            "maturidade": lambda lib: lib["maturidade"].pop("commits"),
            "riscos": lambda lib: lib.update(riscos=[]),
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(pc.CandidateError):
                pc.check(broken(change))

    def test_copied_external_file_is_rejected(self):
        root = Path(tempfile.mkdtemp())
        data = catalog()
        fake = b"conteudo externo"
        data["bibliotecas"][1]["arquivos"]["CDT/include/CDT.h"] = pc.sha256(fake)
        (root / "copiado.h").write_bytes(fake)
        with self.assertRaisesRegex(pc.CandidateError, "copiado"):
            pc.check(data, root=root)


class PartsTests(unittest.TestCase):
    def test_fuzz_masks_are_deterministic_and_varied(self):
        first = list(pc.fuzz_masks(6, 5))
        self.assertEqual(first, list(pc.fuzz_masks(6, 5)))
        self.assertEqual([len(a) for w, h, a in first], [w * h for w, h, _a in first])
        self.assertTrue(any(set(a) - {0, 255} for _w, _h, a in first[1::2]), "alfa suave nas manchas")

    def test_pgm_header_and_bytes(self):
        path = Path(tempfile.mkdtemp()) / "a.pgm"
        pc.write_pgm(path, 3, 2, bytes([0, 15, 255, 1, 2, 3]))
        self.assertEqual(path.read_bytes(), b"P5 3 2 255\n" + bytes([0, 15, 255, 1, 2, 3]))

    def test_table_lists_failures_and_formats_numbers(self):
        report = {"resultados": [
            {"imagem": "anel.png", "gerador": "cdt", "ok": True, "triangulos": 81, "vertices_internos": 0,
             "cobertura": 1.0, "sobra": 0.0191, "pixels_sobrepostos": 0, "degenerados": 0, "angulo_minimo_mediano": 11.6,
             "fracao_angulo_menor_20": 1.0, "aresta_maxima": 114.7, "tempo_ms": 1.8},
            {"imagem": "anel.png", "gerador": "original-contorno", "ok": False, "erro": "x"}]}
        lines = pc.table([report]).splitlines()
        self.assertIn("| anel | original-contorno | falhou: x |", lines[2])
        self.assertIn("| anel | cdt | 81 | 0 | 1,000 | 0,019 |", lines[3])

    def test_summary_counts_failures_overlap_and_worst_cases(self):
        rows = [{"imagem": f"m-{i}.png", "gerador": "cdt", "ok": True, "indices_validos": True, "degenerados": 0,
                 "pixels_sobrepostos": 3 if i == 2 else 0, "cobertura": [1.0, 0.9, 1.0][i], "sobra": 0.1 * i,
                 "triangulos": 10 + i, "tempo_ms": float(i)} for i in range(3)]
        rows.append({"imagem": "m-3.png", "gerador": "cdt", "ok": False, "erro": "x"})
        result = pc.summary([{"resultados": rows}])["cdt"]
        self.assertEqual((result["execucoes"], result["ok"], result["falhas"]), (4, 3, ["x"]))
        self.assertEqual((result["malhas_com_sobreposicao"], result["malhas_com_cobertura_menor_que_1"]), (1, 1))
        self.assertEqual(result["pior_cobertura"][0], ("m-1.png", 0.9))
        self.assertEqual(result["mais_sobreposicao"], [("m-2.png", 3)])
        self.assertEqual((result["triangulos_mediana"], pc.quantile([], 0.5)), (11, None))


DEPS = os.environ.get("P04_DEPS")
COMPILER = "cl" if os.name == "nt" else os.environ.get("CXX", "g++")


@unittest.skipUnless(DEPS and shutil.which(COMPILER), "P04_DEPS (saída de fetch) e compilador C++")
class HarnessTests(unittest.TestCase):
    """Roda com P04_DEPS apontando para a pasta de `p04_candidates.py fetch`."""

    @classmethod
    def setUpClass(cls):
        cls.temp = Path(tempfile.mkdtemp())
        cls.exe = cls.temp / ("p04_harness.exe" if os.name == "nt" else "p04_harness")
        pc.build(catalog(), Path(DEPS), cls.exe)
        corpus.generate(cls.temp / "corpus", only=["anel", "minusculo", "vazio"])

    def mesh(self, name, image):
        width, height, alpha = mm.read_png_alpha(self.temp / "corpus" / f"{image}.png")
        pc.write_pgm(self.temp / f"{image}.pgm", width, height, alpha)
        output = self.temp / f"{image}-{name}.json"
        subprocess.run([str(self.exe), name, str(self.temp / f"{image}.pgm"), image, str(output), "--reps", "1"], check=True)
        data = json.loads(output.read_text(encoding="utf-8"))
        return data, mm.metrics(width, height, alpha, data["vertices"], data["indices"])

    def test_every_candidate_keeps_the_hole_open(self):
        for name in pc.CANDIDATES:
            data, result = self.mesh(name, "anel")
            with self.subTest(name):
                self.assertIsNone(data["erro"])
                self.assertEqual((result["cobertura"], result["pixels_sobrepostos"], result["degenerados"]), (1.0, 0, 0))
                self.assertLess(result["sobra"], 0.05)
                self.assertEqual(data["contornos"]["aneis"], 2)

    def test_interior_points_only_in_cdt_interno(self):
        self.assertEqual(self.mesh("cdt", "anel")[1]["vertices_internos"], 0)
        self.assertGreater(self.mesh("cdt-interno", "anel")[1]["vertices_internos"], 0)

    def test_random_masks_give_valid_meshes(self):
        # Com coordenadas em meio pixel, o CDT recusava 3 destas 40 máscaras (anéis cruzados pelo
        # arredondamento do Clipper2); com 1/1024 px, nenhum problema nos três candidatos.
        work = self.temp / "fuzz"
        work.mkdir(exist_ok=True)
        result = pc.fuzz(self.exe, work, 40, 20261204, 60)
        for name in ("earcut", "cdt", "cdt-interno"):
            self.assertEqual(result["problemas"][name], {}, name)

    def test_empty_image_gives_an_empty_mesh_and_small_image_is_covered(self):
        for name in pc.CANDIDATES:
            with self.subTest(name):
                self.assertEqual(self.mesh(name, "vazio")[0]["indices"], [])
                self.assertEqual(self.mesh(name, "minusculo")[1]["cobertura"], 1.0)


if __name__ == "__main__":
    unittest.main()
