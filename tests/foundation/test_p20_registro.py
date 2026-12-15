"""P20: o registro de dependências não pode divergir da evidência nem da política de licenças."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import p20_registro as p  # noqa: E402


def registro() -> dict:
    return json.loads(p.REGISTRO.read_text(encoding="utf-8"))


def dep(reg: dict, ident: str) -> dict:
    return next(d for d in reg["dependencias"] if d["id"] == ident)


class Registro(unittest.TestCase):
    def test_registro_real_consistente_e_nao_pronto(self):
        r = p.conferir()
        self.assertEqual(r["erros"], [])
        self.assertFalse(r["pronto_para_g0"])
        self.assertEqual(r["etapas_abertas"], ["P15", "P16", "P17", "P18", "P19"])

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
        reg = registro(); reg["etapas"]["P15"]["estado"] = "concluida"
        self.assertTrue(any("P15" in e for e in self.erros(reg)))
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


if __name__ == "__main__":
    unittest.main()
