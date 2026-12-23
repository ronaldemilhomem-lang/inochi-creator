"""P20: o registro de dependências não pode divergir da evidência nem da política de licenças."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p20_mapas as maps  # noqa: E402
import p20_preservar as backup  # noqa: E402
import p20_registro as p  # noqa: E402


def registro() -> dict:
    return json.loads(p.REGISTRO.read_text(encoding="utf-8"))


def dep(reg: dict, ident: str) -> dict:
    return next(d for d in reg["dependencias"] if d["id"] == ident)


class RastreioP19(unittest.TestCase):
    def setUp(self):
        self.pacote = p.resolver(ROOT, "docs/p19/fontes.json")

    def conferir(self):
        resolver = p.resolver

        def ler(raiz, ref):
            return self.pacote if ref == "docs/p19/fontes.json" else resolver(raiz, ref)

        with patch.object(p, "resolver", side_effect=ler):
            return p.conferir()["erros"]

    def test_pacote_ausente_ou_invalido(self):
        for pacote in (None, {}, dict(self.pacote, stage="P11"), dict(self.pacote, pip=None)):
            self.pacote = pacote
            self.assertTrue(any("P19:" in e for e in self.conferir()))

    def test_versao_do_mediapipe(self):
        for pins in ([], ["mediapipe==0.1"], ["mediapipe==1.3.0", "MediaPipe>=1.0"]):
            self.pacote["pip"] = pins
            self.assertTrue(any("MediaPipe" in e for e in self.conferir()))

    def test_modelos_ausentes_ou_extras(self):
        modelos = self.pacote["modelos"]
        modelos["pose_full.task"] = modelos["pose_lite.task"]
        self.assertTrue(any("conjunto de modelos" in e for e in self.conferir()))
        del modelos["pose_full.task"], modelos["hand.task"]
        self.assertTrue(any("conjunto de modelos" in e for e in self.conferir()))

    def test_troca_de_url_ou_hash_entre_modelos(self):
        modelos = self.pacote["modelos"]
        for nome, outro in zip(modelos, list(modelos)[1:] + list(modelos)[:1]):
            for campo in ("url", "sha256"):
                with self.subTest(nome=nome, campo=campo), patch.dict(
                        modelos[nome], {campo: modelos[outro][campo]}):
                    self.assertTrue(any(nome in e for e in self.conferir()))


class Registro(unittest.TestCase):
    def test_registro_real_consistente_e_nao_pronto(self):
        r = p.conferir()
        self.assertEqual(r["erros"], [])
        self.assertFalse(r["pronto_para_g0"])
        self.assertEqual(r["etapas_abertas"], ["P16", "P17", "P18", "P19"])

    def erros(self, reg: dict) -> list[str]:
        return p.conferir(registro=reg)["erros"]

    def test_commit_diferente_da_evidencia(self):
        reg = registro(); dep(reg, "cdt")["commit"] = "0" * 40
        self.assertTrue(any("diferente da fonte" in e for e in self.erros(reg)))

    def test_constante_do_py(self):
        reg = registro(); dep(reg, "spout2")["commit"] = "1" * 40
        self.assertTrue(any("spout2" in e for e in self.erros(reg)))

    def test_licenca_fora_da_politica_e_so_de_teste(self):
        reg = registro(); dep(reg, "cgltf")["spdx"] = "GPL-3.0"
        self.assertTrue(any("cgltf" in e for e in self.erros(reg)))
        reg = registro(); d = dep(reg, "cgltf"); d["spdx"] = "CC-BY-4.0"; d["fonte"] = "docs/p20/registro.json#gate_g0"
        self.assertTrue(any("só de teste" in e for e in self.erros(reg)))

    def test_adotada_sem_plano_b_ou_etapa(self):
        reg = registro(); dep(reg, "clipper2")["plano_b"] = ""
        self.assertTrue(any("sem plano_b" in e for e in self.erros(reg)))
        reg = registro(); dep(reg, "clipper2")["entra_em"] = "Z99"
        self.assertTrue(any("entra_em" in e for e in self.erros(reg)))

    def test_sha256_de_modelo(self):
        reg = registro(); dep(reg, "mediapipe-face")["sha256"]["face_landmarker.task"] = "a" * 64
        self.assertTrue(any("SHA-256" in e for e in self.erros(reg)))

    def test_rejeitada_sem_motivo(self):
        reg = registro(); del dep(reg, "earcut")["motivo"]
        self.assertTrue(any("sem motivo" in e for e in self.erros(reg)))

    def test_estado_da_etapa_tem_de_bater_com_o_plano(self):
        reg = registro(); reg["etapas"]["P19"]["estado"] = "concluida"
        self.assertTrue(any("P19" in e for e in self.erros(reg)))
        reg = registro(); reg["etapas"]["P17"]["estado"] = "aguardando_teste_do_dono"
        self.assertTrue(any("Codex" in e for e in self.erros(reg)))
        reg = registro(); del reg["etapas"]["P09"]
        self.assertTrue(any("P09" in e for e in self.erros(reg)))

    def test_g0_nao_aprova_com_etapa_aberta(self):
        reg = registro(); reg["gate_g0"] = {"estado": "aprovado", "aprovado_por": "dono", "data": "2026-12-15"}
        self.assertTrue(any("G0" in e for e in self.erros(reg)))

    def test_ids_repetidos(self):
        reg = registro(); reg["dependencias"].append(copy.deepcopy(dep(reg, "cdt")))
        self.assertTrue(any("repetidos" in e for e in self.erros(reg)))


class Candidatas(unittest.TestCase):
    def erros(self, reg: dict) -> list[str]:
        return p.conferir(registro=reg)["erros"]

    def test_candidatas_das_etapas_do_codex(self):
        r = p.conferir()
        self.assertEqual(sorted(r["candidatas"]), ["ag-psd", "ffmpeg"])
        self.assertTrue(all(dep(registro(), c)["etapa"] in p.CODEX for c in r["candidatas"]))

    def test_sha_que_some_do_workflow_reprova(self):
        reg = registro(); dep(reg, "ffmpeg")["sha256"]["ffmpeg-7.1.5.tar.xz"] = "a" * 64
        self.assertTrue(any("ffmpeg" in e and "não aparece" in e for e in self.erros(reg)))
        reg = registro(); dep(reg, "rhubarb")["versao"] = "1.13.0"
        self.assertTrue(any("rhubarb" in e for e in self.erros(reg)))

    def test_hashes_rhubarb_trocados_entre_plataformas(self):
        reg = registro()
        hashes = dep(reg, "rhubarb")["sha256"]
        a, b = hashes
        hashes[a], hashes[b] = hashes[b], hashes[a]
        self.assertTrue(any("associado" in e for e in self.erros(reg)))

    def test_arquivo_ausente_ou_hash_de_outro_download(self):
        for nome in ("rhubarb", "espeak-ng", "ffmpeg"):
            with self.subTest(nome=nome):
                reg = registro()
                hashes = dep(reg, nome)["sha256"]
                arquivo = next(iter(hashes))
                del hashes[arquivo]
                self.assertTrue(self.erros(reg))
                outro = "ffmpeg" if nome != "ffmpeg" else "espeak-ng"
                hashes[arquivo] = next(iter(dep(reg, outro)["sha256"].values()))
                self.assertTrue(self.erros(reg))

    def test_versao_de_outro_pacote_nao_basta(self):
        for nome in ("photoshopapi", "ag-psd"):
            reg = registro()
            dep(reg, nome)["versao"] = "2.3.5"
            self.assertTrue(self.erros(reg))

    def test_p16_sem_votacao_pendente(self):
        r = p.conferir()
        self.assertNotIn("rhubarb", r["bloqueios_g0"])
        self.assertNotIn("rhubarb", r["no_produto"])
        self.assertIn("P16", r["etapas_abertas"])

    def test_patch_apenas_no_piloto(self):
        reg = registro()
        d = dep(reg, "psd-d-patch-p17")
        self.assertEqual(d["decisao"], "so_teste")
        d["distribuicao"] = "codigo_compilado_junto"
        self.assertTrue(any("reservado" in e for e in self.erros(reg)))

    def test_psd_d_modificado_no_lock(self):
        d = dep(registro(), "psd-d-patch-p17")
        lock = p.resolver(ROOT, "BASE.lock")
        # O resolvedor genérico trata o lock como texto.
        lock = json.loads(lock["texto"])
        item = next(x for x in lock["dub_dependencies"] if x["name"] == "psd-d")
        prova = p.resolver(ROOT, "docs/p20/psd.json")
        item["patches"] = [{"file": p.p20_psd.PATCH}]
        self.assertTrue(p.p20_psd.validar(d, lock, prova))

    def test_resultado_zip_incompleto(self):
        d = dep(registro(), "psd-d-patch-p17")
        lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))
        for campo in ("exact", "rejected"):
            prova = p.resolver(ROOT, "docs/p20/psd.json")
            prova["zip"][campo].pop()
            self.assertTrue(p.p20_psd.validar(d, lock, prova))

    def test_importador_fora_da_revisao(self):
        import tempfile
        d = dep(registro(), "psd-d-patch-p17")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            for nome in p.p20_psd.ARQUIVOS:
                arq = raiz / nome
                arq.parent.mkdir(parents=True, exist_ok=True)
                arq.write_bytes((ROOT / nome).read_bytes() if nome == "BASE.lock" else b"alterado")
            erros = p.p20_psd.conferir(ROOT, d, raiz)
            self.assertTrue(any("source/creator/io/psd.d" in e for e in erros))

    def test_exportador_privado_fixado(self):
        for campo, valor in (("runtime_piloto", "node@latest"), ("distribuicao", "node_global"),
                             ("lock_piloto_sha256", "0" * 64)):
            with self.subTest(campo=campo):
                reg = registro()
                dep(reg, "ag-psd")[campo] = valor
                self.assertTrue(any("ag-psd:" in e for e in self.erros(reg)))

    def test_exportador_nao_libera_g0(self):
        r = p.conferir()
        self.assertIn("ag-psd", r["bloqueios_g0"])
        self.assertNotIn("ag-psd", r["no_produto"])

    def test_patch_e_recalculado(self):
        reg = registro(); dep(reg, "psd-d-patch-p17")["sha256"]["patches/psd-d/0001-zip-mascara-alfa.patch"] = "b" * 64
        self.assertTrue(any("diferente do arquivo" in e for e in self.erros(reg)))

    def test_lgpl_exige_avaliacao_escrita(self):
        reg = registro(); dep(reg, "ffmpeg")["avaliacao"] = ""
        self.assertTrue(any("LGPL exige avaliação" in e for e in self.erros(reg)))
        reg = registro(); dep(reg, "ag-psd")["spdx"] = "CC-BY-4.0"
        self.assertTrue(any("ag-psd" in e and "fora da política" in e for e in self.erros(reg)))

    def test_candidata_sem_plano_b_ou_em_etapa_fechada(self):
        reg = registro(); dep(reg, "ag-psd")["plano_b"] = ""
        self.assertTrue(any("ag-psd: sem plano_b" in e for e in self.erros(reg)))
        reg = registro(); reg["etapas"]["P17"]["estado"] = "concluida"
        self.assertTrue(any("candidata em etapa concluída" in e for e in self.erros(reg)))

    def test_g0_nao_aprova_com_candidata(self):
        reg = registro()
        for e in reg["etapas"].values():
            e["estado"] = "concluida"
        reg["gate_g0"] = {"estado": "aprovado", "aprovado_por": "dono", "data": "2026-12-16"}
        self.assertTrue(any("G0 aprovado com candidatas" in e for e in self.erros(reg)))


class MapasFFmpeg(unittest.TestCase):
    def test_separa_busca_de_biblioteca_e_selecao_de_objeto(self):
        text = ("Archive member included to satisfy reference by file (symbol)\n"
                "libavutil/libavutil.a(version.o)\n"
                "C:/gcc/libgcc.a(foo.o)\nDiscarded input sections\n"
                "C:/gcc/libatomic.a(bar.o)\nLOAD C:/gcc/libatomic.a\n")
        self.assertEqual(maps.analyze(text), {"libgcc.a": ["foo.o"], "libatomic.a": []})
        for bad in ("", text.replace("version.o", "outro.o"), text.replace("LOAD", "X")):
            with self.assertRaises(ValueError):
                maps.analyze(bad)

    def test_exige_mudanca_na_biblioteca_e_nos_dois_programas(self):
        before = {n: "a" * 64 for n in ("libavutil/libavutil.a", "ffmpeg.exe", "ffprobe.exe")}
        after = {n: "b" * 64 for n in before}
        maps.check_changes(before, after)
        for name in before:
            with self.assertRaises(ValueError):
                maps.check_changes(before, {**after, name: before[name]})
        with self.assertRaises(ValueError):
            maps.check_changes(before, {})


class PreservacaoFFmpeg(unittest.TestCase):
    def test_manifesto_rejeita_colisoes_e_caminhos(self):
        entry = "a" * 64 + " *config.h"
        self.assertEqual(backup.manifest(entry), {"config.h": "a" * 64})
        for bad in [entry + "\n" + entry.replace("config.h", "CONFIG.H"),
                    entry.replace("config.h", "../config.h"), entry[1:]]:
            with self.assertRaises(ValueError):
                backup.manifest(bad)

    def test_rejeita_zip_diferente_antes_da_leitura(self):
        with self.assertRaisesRegex(ValueError, "ZIP diferente"):
            backup.verify(Path(__file__))

    def test_compara_quatro_binarios_sem_executar(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            inv = {"programas": {}, "dependencias": {}}
            for group, keys in [("programas", ["ffmpeg", "ffprobe"]),
                                ("dependencias", backup.ff.RUNTIME)]:
                for name in keys:
                    file = folder / (name + ".exe" if group == "programas" else name)
                    file.write_bytes(name.encode())
                    inv[group][name] = {"sha256": backup.ff.digest(file)}
            backup.check_binaries(folder, inv)
            for file in folder.iterdir():
                data = file.read_bytes()
                file.write_bytes(b"alterado")
                with self.assertRaises(ValueError):
                    backup.check_binaries(folder, inv)
                file.write_bytes(data)


class PerfilFFmpeg(unittest.TestCase):
    def test_perfil_efetivo_da_receita(self):
        f = p.p20_ffmpeg
        log = "".join(f"{key}:\n{value}\n\n" for key, value in f.PROFILE.items())
        self.assertEqual(f.components(log)["Enabled protocols"], ["file", "pipe"])
        for bad in [log.replace("file pipe", "file pipe http"), log.replace(" h263 ", " "),
                    log.replace("Enabled indevs:", "Ausente:"), log + log]:
            with self.assertRaises(ValueError):
                f.components(bad)

    def test_bibliotecas_na_ligacao_de_cada_programa(self):
        import tempfile
        f = p.p20_ffmpeg
        log = "".join(f"{key}:\n{value}\n\n" for key, value in f.PROFILE.items())
        libs = " ".join(f"-Llib{x} -l{x}" for x in f.PROFILE["Libraries"].split())
        log += f"gcc -o ffmpeg_g.exe {libs}\ngcc -o ffprobe_g.exe {libs}\n"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = f.audit_build(log, out)
            self.assertEqual(len(result["ligacao"]["ffprobe"]), 7)
            for bad in [log.replace("-lavutil", "", 1), log.replace("-Llibavutil", "", 1),
                        log.replace("-lavutil", "-lavutil -lextra", 1),
                        log.replace("ffprobe_g.exe", "outro.exe"), log + "gcc -o ffmpeg_g.exe a.a"]:
                with self.assertRaises(ValueError):
                    f.audit_build(bad, out)


    def test_importacoes_diretas_e_transitivas(self):
        f = p.p20_ffmpeg
        base = "DLL Name: KERNEL32.dll"
        full = base + "\nDLL Name: libz-1.dll\nDLL Name: libwinpthread-1.dll"
        self.assertEqual(len(f.imports(full, program=True)), 3)
        self.assertEqual(f.imports(base), ["kernel32.dll"])
        sync = "api-ms-win-core-synch-l1-2-0.dll"
        self.assertEqual(f.imports("DLL Name: " + sync), [sync])
        for text, program in [(base, True), ("", False), (full + "\nDLL Name: extra.dll", False)]:
            with self.assertRaises(ValueError):
                f.imports(text, program)

    def test_origem_integridade_e_avisos_das_dlls(self):
        import tempfile
        f = p.p20_ffmpeg
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "Mídia local"
            dest.mkdir()
            rows = []
            for dll, (pkg, filename) in f.RUNTIME.items():
                notice = root / f"{pkg}-{filename}.txt"
                notice.write_bytes(b"aviso")
                (root / dll).write_bytes(dll.encode())
                rows.append(f"{dll}\tmingw-w64-ucrt-x86_64-{pkg} 1-1\t"
                            f"{f.digest(root / dll)}\t{f.digest(notice)}")
            self.assertEqual(set(f.stage_runtime(rows, root, dest, root)), set(f.RUNTIME))
            for bad in [rows[:1], rows + rows, [rows[0].replace("ucrt", "outro"), rows[1]]]:
                with self.assertRaises(ValueError):
                    f.stage_runtime(bad, root, dest, root)
            for file in (notice, root / dll):
                old = file.read_bytes()
                file.write_bytes(b"alterado")
                with self.assertRaises(ValueError):
                    f.stage_runtime(rows, root, dest, root)
                file.write_bytes(old)


    def test_perfil_da_compilacao(self):
        flags = {"CONFIG_GPL": 0, "CONFIG_NONFREE": 0, "CONFIG_VERSION3": 0,
                 "CONFIG_ZLIB": 1, "HAVE_X86ASM": 1, "CONFIG_GIF_PARSER": 1}

        def conferir(dados):
            p.p20_ffmpeg.verify_config("\n".join(f"#define {k} {v}" for k, v in dados.items()))

        conferir(flags)
        for nome in flags:
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                conferir(dict(flags, **{nome: 1 - flags[nome]}))
            with self.subTest(ausente=nome), self.assertRaises(ValueError):
                conferir({k: v for k, v in flags.items() if k != nome})

    def test_receita_modificada(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / "build_ffmpeg.sh"
            arquivo.write_text("--enable-gpl", encoding="utf-8")
            with self.assertRaises(ValueError):
                p.p20_ffmpeg.check_recipe(arquivo)

    def test_piloto_nao_e_dll_e_nao_aprova_distribuicao(self):
        r = p.conferir()
        self.assertIn("ffmpeg", r["bloqueios_g0"])
        self.assertNotIn("ffmpeg", r["no_produto"])
        for campo, valor in (("distribuicao", "dll"), ("receita_sha256", "0" * 64),
                             ("revisao_p18", "0" * 40), ("spdx", "MIT")):
            reg = registro()
            dep(reg, "ffmpeg")[campo] = valor
            self.assertTrue(any("ffmpeg: perfil" in e for e in p.conferir(registro=reg)["erros"]))


class AvisosPSD(unittest.TestCase):
    def test_avisos_ausentes_alterados_ou_extras(self):
        import tempfile
        from p20_export import notices
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            hashes = {"a.txt": notices.sha(b"original")}
            with self.assertRaises(ValueError):
                notices.verify(pasta, hashes)
            (pasta / "a.txt").write_bytes(b"original")
            notices.verify(pasta, hashes)
            (pasta / "a.txt").write_bytes(b"alterado")
            with self.assertRaises(ValueError):
                notices.verify(pasta, hashes)
            (pasta / "a.txt").write_bytes(b"original")
            (pasta / "b.txt").touch()
            with self.assertRaises(ValueError):
                notices.verify(pasta, hashes)

    def test_node_incompleto(self):
        import tempfile
        from p20_export import notices
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            aviso = pasta / "LICENSE"
            aviso.write_text("MIT", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Node"):
                notices.collect(pasta, aviso, {})

    def test_licencas_e_versoes_do_lock(self):
        from p20_export import notices
        itens = p.resolver(ROOT, "tools/p20_export/package-lock.json")["packages"]
        self.assertEqual({k: (v["version"], v["license"]) for k, v in itens.items() if k},
                         {"node_modules/" + n: info for n, info in notices.EXPECTED.items()})
        self.assertEqual(notices.EXPECTED["pako"][1], "(MIT AND Zlib)")


class ExportadorWindows(unittest.TestCase):
    def ensaio(self, respostas, falhar=False):
        from p20_export import offline_windows as offline
        with patch("builtins.print"), patch.object(offline, "os") as sistema, \
                patch.object(offline.socket, "gethostbyname", return_value="192.0.2.1"), \
                patch.object(offline, "probe", side_effect=respostas), \
                patch.object(offline, "firewall") as regra:
            sistema.name = "nt"
            sistema.environ = {"P20_RUNNER": "github-hosted"}
            self.regra = regra
            self.executou = False
            with offline.blocked("node.exe"):
                self.executou = True
                if falhar:
                    raise ValueError("falha no exportador")

    def conferir_limpeza(self):
        inicio, fim = self.regra.call_args_list
        self.assertEqual(inicio.args[:2], fim.args[:2])
        self.assertEqual((inicio.args[2], fim.args[2]), (True, False))

    def test_controles_de_rede(self):
        self.ensaio(["connected", "EACCES", "EPERM", "connected"])
        self.assertTrue(self.executou)
        self.conferir_limpeza()

    def test_sem_controle_inicial_nao_altera_firewall(self):
        with self.assertRaises(RuntimeError):
            self.ensaio(["timeout"])
        self.regra.assert_not_called()
        self.assertFalse(self.executou)

    def test_timeout_nao_comprova_bloqueio(self):
        with self.assertRaises(RuntimeError):
            self.ensaio(["connected", "timeout"])
        self.assertFalse(self.executou)
        self.conferir_limpeza()

    def test_falha_de_exportacao_remove_regra(self):
        with self.assertRaises(ValueError):
            self.ensaio(["connected", "EACCES"], falhar=True)
        self.conferir_limpeza()

    def test_bloqueio_precisa_durar_ate_o_fim(self):
        with self.assertRaises(RuntimeError):
            self.ensaio(["connected", "EACCES", "connected"])
        self.conferir_limpeza()


class PoseFull(unittest.TestCase):
    def setUp(self):
        self.rel = p.resolver(ROOT, "docs/p20/pose-full.json")
        self.hashes = [self.rel[k]["sha256"] for k in ("1", "latest")]

    def test_membro_alterado_apesar_do_resumo(self):
        for pacote in ("1", "latest"):
            for nome in self.rel[pacote]["membros"]:
                with patch.dict(self.rel[pacote]["membros"], {nome: "0" * 64}):
                    self.assertFalse(p.pose_equivalente(self.rel, *self.hashes))

    def test_sem_evidencia_ou_pacotes_invertidos(self):
        for rel in (None, {}, dict(self.rel, iguais=False)):
            self.assertFalse(p.pose_equivalente(rel, *self.hashes))
        self.assertFalse(p.pose_equivalente(self.rel, *reversed(self.hashes)))

    def test_membros_ausentes_ou_extras_nos_dois_pacotes(self):
        for pacote in ("1", "latest"):
            self.rel[pacote]["membros"]["extra"] = "c" * 64
        self.assertFalse(p.pose_equivalente(self.rel, *self.hashes))
        for pacote in ("1", "latest"):
            self.rel[pacote]["membros"].clear()
        self.assertFalse(p.pose_equivalente(self.rel, *self.hashes))

    def test_container_diferente_com_modelos_iguais(self):
        import io
        import hashlib
        import zipfile
        import p20_pose
        registros = []
        for comentario in (b"um", b"dois"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.comment = comentario
                for nome in sorted(p20_pose.MEMBROS):
                    z.writestr(nome, nome.encode())
            dados = buf.getvalue()
            with self.assertRaises(ValueError):
                p20_pose.resumir(dados, "0" * 64)
            registros.append(p20_pose.resumir(dados, hashlib.sha256(dados).hexdigest()))
        self.assertNotEqual(registros[0]["sha256"], registros[1]["sha256"])
        self.assertEqual(registros[0]["membros"], registros[1]["membros"])


class PortaoG0(unittest.TestCase):
    def conferir(self, reg=None):
        return p.conferir(registro=reg or registro())

    def fixture_fechada(self):
        # Só uma fixture; não muda o plano ou as decisões reais.
        reg = registro()
        plano = p.plano(p.ROOT)
        for e in plano["P20"]["depende_de"].split(";"):
            plano[e]["status"] = "concluido"
        for info in reg["etapas"].values():
            info["estado"] = "concluida"
        for d in reg["dependencias"]:
            if d["decisao"] == "candidata":
                d["decisao"] = "alternativa"
                d["motivo"] = "fixture de fechamento, não decisão real"
            if d.get("portao_pendencia") == "antes_g0":
                d.pop("pendencia")
                d.pop("portao_pendencia")
        return reg, plano

    def test_rascunho_real_bloqueado_e_cpu_preservada(self):
        r = self.conferir()
        self.assertEqual(r["erros"], [])
        self.assertEqual(len(r["bloqueios_g0"]), 2)
        self.assertEqual(r["pendencias_posteriores"]["spout2"]["etapa"], "I06")
        self.assertFalse(r["pronto_para_g0"])
        self.assertEqual(r["sbom_base"]["dub_conferidas"], 38)

    def test_fonte_mediapipe_obrigatoria(self):
        self.assertEqual(self.conferir()["pendencias_posteriores"]["mediapipe"]["etapa"], "I01")
        for campo, valor in (("repositorio", "https://example.org"), ("commit", "a" * 40),
                             ("alvo_bazel", "//mediapipe/tasks/c:libmediapipe.dll")):
            reg = registro()
            dep(reg, "mediapipe")[campo] = valor
            self.assertTrue(any("mediapipe: origem" in e for e in self.conferir(reg)["erros"]))

    def test_inventario_mediapipe_incompleto(self):
        m = p.p20_mediapipe
        d = dep(registro(), "mediapipe")
        manifesto = p.resolver(ROOT, "docs/p20/mediapipe.json")
        del manifesto["sha256"][m.CORE + "logging/tasks_dummy_logger.h"]
        self.assertTrue(m.validar(d, manifesto))

    def test_fonte_mediapipe_alterada_ou_ausente(self):
        import tempfile
        import hashlib
        m = p.p20_mediapipe
        dados = {"sha256": {n: hashlib.sha256(b"ok\n").hexdigest() for n in m.ARQUIVOS}}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            for nome in m.ARQUIVOS:
                (raiz / nome).parent.mkdir(parents=True, exist_ok=True)
                (raiz / nome).write_bytes(b"ok\r\n")
            self.assertEqual(m.conferir_arquivos(raiz, dados), [])
            (raiz / m.ARQUIVOS[-1]).write_bytes(b"alterado")
            (raiz / m.ARQUIVOS[-2]).unlink()
            self.assertEqual(len(m.conferir_arquivos(raiz, dados)), 2)

    def test_pendencia_bloqueia_mesmo_com_predecessoras_fechadas(self):
        reg, plano = self.fixture_fechada()
        d = dep(reg, "mediapipe")
        d.pop("etapa_resolucao")
        d["pendencia"], d["portao_pendencia"] = "fonte ainda não fixada", "antes_g0"
        with patch.object(p, "plano", return_value=plano):
            r = self.conferir(reg)
            self.assertEqual(r["erros"], [])
            self.assertFalse(r["pronto_para_g0"])
            reg["gate_g0"] = {"estado": "aprovado", "data": "2026-12-16", "aprovado_por": "fixture"}
            self.assertTrue(any("pendências anteriores" in e for e in self.conferir(reg)["erros"]))

    def test_posterior_nao_cria_dependencia_circular(self):
        reg, plano = self.fixture_fechada()
        with patch.object(p, "plano", return_value=plano):
            r = self.conferir(reg)
            self.assertTrue(r["pronto_para_g0"])
            self.assertEqual(r["erros"], [])
            dep(reg, "spout2")["etapa_resolucao"] = "P19"
            self.assertTrue(any("depende da P20" in e for e in self.conferir(reg)["erros"]))

    def test_auditoria_de_rosto_e_pose(self):
        r = self.conferir()
        self.assertEqual(r["pendencias_posteriores"]["mediapipe-face"]["etapa"], "J05")
        self.assertEqual(r["pendencias_posteriores"]["mediapipe-pose-maos"]["etapa"], "J05")

    def test_ficha_facial_incompleta_ou_trocada(self):
        for campo, valor in (("spdx", "MIT"), ("url", "https://example.org"), ("sha256_publicado", "a" * 64)):
            with self.subTest(campo=campo):
                reg = registro()
                dep(reg, "mediapipe-face")["fichas_modelos"]["face_landmarker.task"][campo] = valor
                self.assertTrue(any("face_landmarker.task" in e for e in self.conferir(reg)["erros"]))

    def test_pose_full_divergente_nao_pode_ser_adiada(self):
        reg = registro()
        d = dep(reg, "mediapipe-pose-maos")
        d["fichas_modelos"]["pose_full.task"]["sha256_publicado"] = "c" * 64
        self.assertTrue(any("pose_full.task" in e for e in self.conferir(reg)["erros"]))

    def test_pose_full_nao_encobre_falha_em_maos_ou_lite(self):
        for nome in ("hand.task", "pose_lite.task"):
            reg = registro()
            dep(reg, "mediapipe-pose-maos")["fichas_modelos"][nome]["sha256_publicado"] = "b" * 64
            self.assertTrue(any(nome in e for e in self.conferir(reg)["erros"]))

    def test_a06_ainda_aberta_impede_g0(self):
        reg, plano = self.fixture_fechada()
        plano["A06"]["status"] = "em_andamento"
        with patch.object(p, "plano", return_value=plano):
            self.assertEqual(self.conferir(reg)["etapas_abertas"], ["A06"])
            self.assertFalse(self.conferir(reg)["pronto_para_g0"])

    def test_omissao_de_item_e_classificacao_invalida(self):
        reg = registro()
        reg["dependencias"].remove(dep(reg, "rhubarb"))
        self.assertTrue(any("mínimas ausentes" in e for e in self.conferir(reg)["erros"]))
        reg = registro()
        del dep(reg, "mediapipe")["portao_pendencia"]
        self.assertTrue(any("sem classificação" in e for e in self.conferir(reg)["erros"]))

    def test_metadados_do_gate(self):
        reg, plano = self.fixture_fechada()
        with patch.object(p, "plano", return_value=plano):
            reg["gate_g0"] = {"estado": "aprovado", "data": "2026-02-30", "aprovado_por": " "}
            self.assertTrue(any("data ISO" in e for e in self.conferir(reg)["erros"]))
            self.assertTrue(any("sem quem" in e for e in self.conferir(reg)["erros"]))
            reg["gate_g0"] = {"estado": "talvez"}
            self.assertTrue(any("estado inválido" in e for e in self.conferir(reg)["erros"]))

    def test_gpu_nao_substitui_validacao_cpu(self):
        reg = registro()
        dep(reg, "spout2")["validacao_cpu"]["modo_cpu"] = False
        self.assertTrue(any("validação CPU incompatível" in e for e in self.conferir(reg)["erros"]))
        reg = registro()
        dep(reg, "spout2")["validacao_cpu"]["quadros"] = 123
        self.assertTrue(any("validação CPU incompatível" in e for e in self.conferir(reg)["erros"]))

    def inventario_base(self):
        return [json.loads((ROOT / nome).read_text(encoding="utf-8")) for nome in
                ("BASE.lock", "docs/licencas/sbom-windows-x64.spdx.json", "docs/licencas/inventario.json")]

    def test_base_windows_e_pendencias_de_distribuicao(self):
        r = p.conferir()["sbom_base"]
        self.assertEqual(r["licencas_conferidas"], 71)
        self.assertEqual(r["hashes_windows_conferidos"], 3)
        self.assertEqual(r["bloqueados_na_base"], ["imagem-banner", "marca-inochi2d"])
        self.assertEqual(r["decisoes_na_base"], ["runtime:msvc"])

    def test_licenca_concluida_trocada(self):
        lock, sbom, inv = self.inventario_base()
        for ref in ("SPDXRef-dub-psd-d", "SPDXRef-fonte-noto-sans"):
            with self.subTest(ref=ref):
                item = next(x for x in sbom["packages"] if x["SPDXID"] == ref)
                item["licenseConcluded"] = "INVALID"
                self.assertTrue(any("licença concluída" in x for x in p.conferir_inventario(lock, sbom, inv)[0]))
                sbom = self.inventario_base()[1]

    def test_sha_windows_trocado_ausente_ou_duplicado(self):
        for modo in ("trocado", "ausente", "duplicado"):
            with self.subTest(modo=modo):
                lock, sbom, inv = self.inventario_base()
                item = next(x for x in sbom["packages"] if x["name"] == "SDL2.dll")
                hashes = item["checksums"]
                if modo == "trocado":
                    hashes[0]["checksumValue"] = "0" * 64
                elif modo == "ausente":
                    hashes.clear()
                else:
                    hashes.append(hashes[0])
                erros, resumo = p.conferir_inventario(lock, sbom, inv)
                self.assertTrue(any("SDL2.dll" in e for e in erros))
                self.assertEqual(resumo["hashes_windows_conferidos"], 2)

    def test_status_bloqueado_nao_pode_ser_ocultado(self):
        lock, sbom, inv = self.inventario_base()
        item = next(x for x in sbom["packages"] if x["SPDXID"] == "SPDXRef-imagem-banner")
        item["comment"] = "status=aprovado; distribuido=sim"
        erros, resumo = p.conferir_inventario(lock, sbom, inv)
        self.assertTrue(any("imagem-banner" in x for x in erros))
        self.assertIn("imagem-banner", resumo["bloqueados_na_base"])

    def test_componente_repetido_e_pacote_sem_origem(self):
        lock, sbom, inv = self.inventario_base()
        inv["componentes"].append(inv["componentes"][0])
        sbom["packages"].append({"SPDXID": "SPDXRef-desconhecido"})
        erros, _ = p.conferir_inventario(lock, sbom, inv)
        self.assertTrue(any("repetido" in e for e in erros))
        self.assertTrue(any("desconhecido" in e for e in erros))

    def test_sbom_perde_item_ou_versao(self):
        lock = json.loads((p.ROOT / "BASE.lock").read_text(encoding="utf-8"))
        sbom = json.loads((p.ROOT / "docs/licencas/sbom-windows-x64.spdx.json").read_text(encoding="utf-8"))
        base_id = "SPDXRef-dub-psd-d"
        sbom["packages"] = [d for d in sbom["packages"] if d["SPDXID"] != base_id]
        erros, info = p.conferir_sbom_base(lock, sbom)
        self.assertTrue(any("psd-d ausente" in e for e in erros))
        self.assertEqual(info["dub_conferidas"], 37)
        item = next(d for d in sbom["packages"] if d["SPDXID"] == "SPDXRef-dub-inmath")
        item["versionInfo"] = "0.0.0"
        self.assertTrue(any("inmath" in e for e in p.conferir_sbom_base(lock, sbom)[0]))

    def test_id_ausente_e_fonte_trocada(self):
        reg = registro()
        del dep(reg, "cdt")["id"]
        self.assertTrue(any("sem id" in e for e in self.conferir(reg)["erros"]))
        reg = registro()
        dep(reg, "base-dub-diretas")["fonte"] = "BASE.lock"
        self.assertTrue(any("origem incorreto" in e for e in self.conferir(reg)["erros"]))

    def test_diretas_divergem_do_lock(self):
        import csv
        with (p.ROOT / "docs/dependencias-diretas.csv").open(encoding="utf-8") as f:
            diretas = list(csv.DictReader(f))
        diretas[0]["commit"] = "0" * 40
        self.assertTrue(any("commit diferente" in e for e in
                            p.conferir_base_dub(p.ROOT, diretas, set(p.politica(p.ROOT)["aprovadas"]))))


if __name__ == "__main__":
    unittest.main()
