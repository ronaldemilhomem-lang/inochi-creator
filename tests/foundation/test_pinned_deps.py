"""BASE.lock pins, dub.selections.json consistency and fetch verification (A04)."""
import contextlib
import copy
import io
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import pinned_deps


def git(directory, *args):
    return subprocess.run(["git", "-C", str(directory), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


class LockTests(unittest.TestCase):
    def setUp(self):
        self.lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))

    def write(self, lock):
        handle = tempfile.NamedTemporaryFile("w", suffix=".lock", delete=False, encoding="utf-8")
        with handle:
            json.dump(lock, handle)
        self.addCleanup(Path(handle.name).unlink)
        return Path(handle.name)

    def test_repository_lock_is_valid_and_not_approved(self):
        lock = pinned_deps.load_lock(ROOT / "BASE.lock")
        self.assertIsNone(lock["approved_combination"])
        self.assertFalse(lock["dub"]["registry_used"])
        linked = [d for d in lock["dub_dependencies"] if d["role"] == "linked_windows"]
        self.assertEqual(len(linked), 23)
        pending = [d["name"] for d in lock["dub_dependencies"] if not d.get("commit")]
        for name in pending:
            self.assertIn(f"A04: {name} fixado por commit/tree conferido pelo CI", lock["approval_requires"])

    def test_committed_selections_match_lock(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pinned_deps.main(["selections", "--check"]), 0)

    def test_selections_exclude_build_tools_and_use_relative_paths(self):
        lock = pinned_deps.load_lock(ROOT / "BASE.lock")
        document = json.loads(pinned_deps.selections_document(
            lock["dub_dependencies"], ROOT / ".deps", ROOT / "dub.selections.json"))
        self.assertNotIn("gitver", document["versions"])
        self.assertEqual(document["versions"]["inochi2d"], {"path": ".deps/inochi2d"})

    def test_rejects_duplicate_bad_sha_http_and_silent_unpinned(self):
        cases = []
        duplicate = copy.deepcopy(self.lock)
        duplicate["dub_dependencies"].append(copy.deepcopy(duplicate["dub_dependencies"][0]))
        cases.append(duplicate)
        bad_sha = copy.deepcopy(self.lock)
        bad_sha["dub_dependencies"][0]["commit"] = "1234"
        cases.append(bad_sha)
        http = copy.deepcopy(self.lock)
        http["dub_dependencies"][0]["repository"] = "http://example.invalid/x"
        cases.append(http)
        silent = copy.deepcopy(self.lock)
        silent["dub_dependencies"][0]["commit"] = None
        silent["dub_dependencies"][0].pop("pin_status", None)
        cases.append(silent)
        for lock in cases:
            with self.assertRaises(pinned_deps.LockError):
                pinned_deps.load_lock(self.write(lock))

    def test_alternative_must_be_registered(self):
        lock = pinned_deps.load_lock(ROOT / "BASE.lock")
        swapped = pinned_deps.apply_alternatives(lock, ["i2d-imgui=0.8.0"])
        imgui = next(d for d in swapped if d["name"] == "i2d-imgui")
        self.assertEqual(imgui["commit"], "d943c318ab8f1a915d5387deb005a8961e2b1d2c")
        self.assertNotIn("decision", imgui)
        with self.assertRaises(pinned_deps.LockError):
            pinned_deps.apply_alternatives(lock, ["i2d-imgui=9.9.9"])


class FetchTests(unittest.TestCase):
    """Uses local repositories; file transport is allowed only inside these tests."""

    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(pinned_deps.remove_tree, self.temp)
        self.upstream = self.temp / "upstream"
        self.upstream.mkdir()
        git(self.upstream, "init", "-q")
        git(self.upstream, "config", "core.autocrlf", "false")
        (self.upstream / "LICENSE").write_bytes(b"fixture license\n")
        (self.upstream / "dub.sdl").write_bytes(b'name "fixture"\n')
        git(self.upstream, "add", "-A")
        git(self.upstream, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "v1")
        git(self.upstream, "tag", "v1.0.0")
        self.commit = git(self.upstream, "rev-parse", "HEAD")
        self.tree = git(self.upstream, "rev-parse", "HEAD^{tree}")
        self.dep = {"name": "fixture", "version": "1.0.0", "repository": self.upstream.as_uri(),
                    "tag": "v1.0.0", "commit": self.commit, "tree": self.tree, "role": "linked_windows",
                    "license_files": [{"file": "LICENSE", "sha256": pinned_deps.sha256(self.upstream / "LICENSE")}]}
        patcher = patch.object(pinned_deps, "GIT_SAFE", ["-c", "protocol.file.allow=always",
                                                         "-c", "core.autocrlf=false", "-c", "core.eol=lf"])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_fetch_verifies_then_reuses(self):
        dest = self.temp / "deps" / "fixture"
        first = pinned_deps.fetch_one(self.dep, dest, allow_unpinned=False)
        self.assertEqual((first["action"], first["status"]), ("fetched", "verified"))
        self.assertEqual(first["describe"], "v1.0.0")
        second = pinned_deps.fetch_one(self.dep, dest, allow_unpinned=False)
        self.assertEqual(second["action"], "reused")

    def test_tampered_tree_and_license_are_rejected(self):
        for key, value in (("tree", "0" * 40), ("license_files", [{"file": "LICENSE", "sha256": "0" * 64}])):
            dep = dict(self.dep, **{key: value})
            with self.assertRaises(pinned_deps.LockError):
                pinned_deps.fetch_one(dep, self.temp / key, allow_unpinned=False)

    def test_moved_tag_is_rejected(self):
        (self.upstream / "dub.sdl").write_bytes(b'name "fixture2"\n')
        git(self.upstream, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "v2")
        git(self.upstream, "tag", "-f", "v1.0.0")
        with self.assertRaises(pinned_deps.LockError):
            pinned_deps.fetch_one(self.dep, self.temp / "moved", allow_unpinned=False)

    def test_missing_license_record_reports_found_files(self):
        dep = dict(self.dep, license_files=[])
        entry = pinned_deps.fetch_one(dep, self.temp / "found", allow_unpinned=False)
        self.assertEqual([f["file"] for f in entry["license_files_found"]], ["LICENSE"])

    def test_clean_restores_pristine_checkout_and_removes_outputs(self):
        dest = self.temp / "deps" / "fixture"
        pinned_deps.fetch_one(self.dep, dest, allow_unpinned=False)
        (dest / "generated.o").write_bytes(b"x")
        (dest / "dub.sdl").write_bytes(b"tampered\n")
        source = self.temp / "src"
        (source / "out").mkdir(parents=True)
        dub_home = self.temp / "dub-home"
        dub_home.mkdir()
        cleaned = pinned_deps.clean_outputs([self.dep], self.temp / "deps", source, dub_home)
        self.assertEqual(cleaned, ["fixture"])
        self.assertFalse((dest / "generated.o").exists())
        self.assertEqual((dest / "dub.sdl").read_bytes(), b'name "fixture"\n')
        self.assertFalse((source / "out").exists())
        self.assertFalse(dub_home.exists())
        self.assertEqual(pinned_deps.fetch_one(self.dep, dest, allow_unpinned=False)["action"], "reused")

    def test_only_fetches_subset_without_writing_selections(self):
        other = dict(self.dep, name="other", repository="https://invalid.invalid/never")
        lock = {"dub_dependencies": [self.dep, other]}
        selections = self.temp / "dub.selections.json"
        report = self.temp / "report.json"
        base = ["fetch", "--deps-dir", str(self.temp / "deps"), "--selections", str(selections),
                "--report", str(report)]
        with patch.object(pinned_deps, "load_lock", return_value=lock), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pinned_deps.main(base + ["--only", "fixture"]), 0)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["result"], "verified_subset")
            self.assertEqual([p["name"] for p in data["packages"]], ["fixture"])
            self.assertFalse(selections.exists(), "seleção parcial não pode ser gravada")
            for extra in (["--only", "missing"], ["--only", "fixture", "--skip", "other"]):
                self.assertEqual(pinned_deps.main(base + extra), 1, extra)

    def test_unpinned_requires_explicit_flag(self):
        dep = dict(self.dep, commit=None, tree=None, pin_status="tag_only_pending_ci")
        with self.assertRaises(pinned_deps.LockError):
            pinned_deps.fetch_one(dep, self.temp / "a", allow_unpinned=False)
        entry = pinned_deps.fetch_one(dep, self.temp / "b", allow_unpinned=True)
        self.assertEqual(entry["status"], "unpinned_resolved_from_tag")
        self.assertEqual(entry["actual_commit"], self.commit)

    def test_unexpected_submodule_set_is_rejected(self):
        child = self.temp / "child"
        child.mkdir()
        git(child, "init", "-q")
        (child / "f").write_bytes(b"x")
        git(child, "add", "-A")
        git(child, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c")
        git(self.upstream, "-c", "protocol.file.allow=always", "submodule", "add", "-q", child.as_uri(), "deps/child")
        git(self.upstream, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "sub")
        git(self.upstream, "tag", "-f", "v1.0.0")
        dep = dict(self.dep, commit=git(self.upstream, "rev-parse", "HEAD"),
                   tree=git(self.upstream, "rev-parse", "HEAD^{tree}"),
                   submodules=[{"path": "deps/other", "commit": "0" * 40, "tree": "0" * 40}])
        with self.assertRaises(pinned_deps.LockError):
            pinned_deps.fetch_one(dep, self.temp / "subs", allow_unpinned=False)
        dep["submodules"] = [{"path": "deps/child", "commit": git(child, "rev-parse", "HEAD"),
                              "tree": git(child, "rev-parse", "HEAD^{tree}")}]
        entry = pinned_deps.fetch_one(dep, self.temp / "subs-ok", allow_unpinned=False)
        self.assertEqual(entry["submodules"][0]["status"], "verified")


    def patched_dep(self, text=b'name "fixture-patched"\n'):
        root = self.temp / "repo"
        (root / "patches").mkdir(parents=True, exist_ok=True)
        patch_file = root / "patches" / "fix.patch"
        patch_file.write_bytes(b"Fixture patch (ADR-007 mechanism).\n\n"
                               b"diff --git a/dub.sdl b/dub.sdl\n--- a/dub.sdl\n+++ b/dub.sdl\n"
                               b"@@ -1 +1 @@\n-name \"fixture\"\n+" + text)
        return root, dict(self.dep, patches=[{"file": "patches/fix.patch",
                                              "sha256": pinned_deps.sha256(patch_file)}])

    def test_declared_patches_are_applied_verified_and_reapplied(self):
        root, dep = self.patched_dep()
        dest = self.temp / "deps" / "fixture"
        first = pinned_deps.fetch_one(dep, dest, allow_unpinned=False, root=root)
        self.assertEqual((first["action"], first["status"]), ("fetched", "verified"))
        self.assertEqual(first["patches"], [{"file": "patches/fix.patch", "sha256": dep["patches"][0]["sha256"]}])
        self.assertEqual((dest / "dub.sdl").read_bytes(), b'name "fixture-patched"\n')
        self.assertTrue(pinned_deps.checkout_matches(dest, dep, root))
        self.assertFalse(pinned_deps.checkout_matches(dest, self.dep, root), "sem patches declarados, o checkout diverge")
        second = pinned_deps.fetch_one(dep, dest, allow_unpinned=False, root=root)
        self.assertEqual(second["action"], "reused")
        self.assertEqual(second["patched_tree"], first["patched_tree"])
        (dest / "dub.sdl").write_bytes(b"tampered\n")
        self.assertFalse(pinned_deps.checkout_matches(dest, dep, root))
        third = pinned_deps.fetch_one(dep, dest, allow_unpinned=False, root=root)
        self.assertEqual(third["action"], "fetched")
        self.assertTrue(pinned_deps.checkout_matches(dest, dep, root))
        pinned_deps.clean_outputs([dep], self.temp / "deps", self.temp / "src", None)
        self.assertEqual((dest / "dub.sdl").read_bytes(), b'name "fixture"\n')
        fourth = pinned_deps.fetch_one(dep, dest, allow_unpinned=False, root=root)
        self.assertEqual(fourth["action"], "reused")
        self.assertTrue(pinned_deps.checkout_matches(dest, dep, root))

    def test_patches_work_with_relative_deps_dir(self):
        # CI A04: fetch --deps-dir "./.deps" (caminho relativo).
        root, dep = self.patched_dep()
        previous = os.getcwd()
        os.chdir(self.temp)
        self.addCleanup(os.chdir, previous)
        entry = pinned_deps.fetch_one(dep, Path(".deps") / "fixture", allow_unpinned=False, root=root)
        self.assertEqual(len(entry["patches"]), 1)
        self.assertTrue(pinned_deps.checkout_matches(Path(".deps") / "fixture", dep, root))

    def test_patch_with_wrong_hash_or_missing_file_is_rejected(self):
        root, dep = self.patched_dep()
        for change in ({"sha256": "0" * 64}, {"file": "patches/missing.patch"}, {"file": "../outside.patch"}):
            bad = dict(dep, patches=[dict(dep["patches"][0], **change)])
            with self.subTest(change), self.assertRaises(pinned_deps.LockError):
                pinned_deps.fetch_one(bad, self.temp / "bad", allow_unpinned=False, root=root)

    def test_lock_validates_patches(self):
        root, dep = self.patched_dep()
        dep["repository"] = "https://example.invalid/fixture"
        lock = root / "BASE.lock"
        lock.write_text(json.dumps({"dub_dependencies": [dep]}), encoding="utf-8")
        self.assertEqual(pinned_deps.load_lock(lock)["dub_dependencies"][0]["patches"], dep["patches"])
        for bad in (dict(dep, commit=None, tree=None, pin_status="tag_only_pending_ci"),
                    dict(dep, patches=[{"file": "patches/fix.patch", "sha256": "1" * 64}])):
            lock.write_text(json.dumps({"dub_dependencies": [bad]}), encoding="utf-8")
            with self.assertRaises(pinned_deps.LockError):
                pinned_deps.load_lock(lock)


class RepositoryPatchTests(unittest.TestCase):
    def test_sdk_patches_cover_the_three_q02_s1_findings(self):
        lock = pinned_deps.load_lock(ROOT / "BASE.lock")
        sdk = next(d for d in lock["dub_dependencies"] if d["name"] == "inochi2d")
        self.assertEqual([p["finding"] for p in sdk["patches"]], ["Q02-SER-MODO", "Q02-SER-LIMITES", "Q02-SER-TIPO"])
        self.assertTrue((ROOT / sdk["patch_decision"]).is_file())
        for item, path in zip(sdk["patches"], pinned_deps.patch_paths(sdk)):
            text = path.read_text(encoding="utf-8")
            self.assertIn(item["finding"], text)
            self.assertIn(sdk["commit"], text.splitlines()[0])

if __name__ == "__main__":
    unittest.main()
