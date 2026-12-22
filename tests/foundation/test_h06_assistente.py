"""H06 (rascunho): assistente offline com fluxo guiado, relatório e cancelamento."""
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import h04_distorcao as h4  # noqa: E402
import h06_assistente as m  # noqa: E402


class Assistente(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_roda_com_a_rede_bloqueada(self):
        def sem_rede(*a, **k):
            raise AssertionError("o assistente tentou usar a rede")
        mod, tex = m.modelo_exemplo()
        with mock.patch.object(socket.socket, "connect", sem_rede), \
                mock.patch.object(socket, "create_connection", sem_rede), \
                mock.patch.object(socket, "getaddrinfo", sem_rede):
            rel = m.Assistente(mod, tex).rodar()
        self.assertEqual(rel["estado"], "concluido")

    def test_escolher_nenhum_parametro_nao_cria(self):
        mod, tex = m.modelo_exemplo()
        rel = m.Assistente(mod, tex, respostas={"parametros": []}).rodar()
        self.assertFalse([x for x in rel["mudou"] if "criado" in x])
        self.assertTrue(rel["etapas"][1]["previa"])

    def test_media_so_entra_se_a_pessoa_marcar(self):
        mod = h4.casos()["cubico_entre_chaves"][0]
        tex = [{"slot": 0, "encoding": "TGA", "bytes": 1, "width": 8, "height": 8}]
        sem = m.Assistente(mod, tex, respostas={"parametros": []}).rodar()
        self.assertFalse(sem["mudou"])
        self.assertTrue(any("Linear" in x for x in sem["para_a_pessoa"]))
        titulo = next(x for x in sem["para_a_pessoa"] if "Linear" in x).split(" (confiança")[0]
        com = m.Assistente(mod, tex, respostas={"parametros": [], "correcoes": [titulo]}).rodar()
        self.assertIn(titulo, com["mudou"])
        self.assertEqual(com["etapas"][-1]["depois"]["erros"], 0)

    def test_cancelar_logo_no_inicio(self):
        mod, tex = m.modelo_exemplo()
        a = m.Assistente(mod, tex, cancelar=lambda: True)
        rel = a.rodar()
        self.assertEqual(rel["estado"], "cancelado")
        self.assertEqual(rel["parou"]["etapa"], "estrutura")
        self.assertEqual(json.dumps(a.puppet, sort_keys=True), json.dumps(mod, sort_keys=True))

    def test_relatorio_tem_tempo_e_texto(self):
        mod, tex = m.modelo_exemplo()
        rel = m.Assistente(mod, tex).rodar()
        self.assertEqual([e["etapa"] for e in rel["etapas"]], m.ETAPAS)
        self.assertTrue(all("segundos" in e for e in rel["etapas"]))
        self.assertIn("desfazer", rel["texto"])

    def test_detector_de_import_de_rede(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.py"
            f.write_text("import json\nfrom urllib.request import urlopen\n", encoding="utf-8")
            self.assertEqual(m.imports_de_rede(f), ["urllib.request"])
            f.write_text("def baixar():\n    import urllib.request\n", encoding="utf-8")
            self.assertEqual(m.imports_de_rede(f), [])


if __name__ == "__main__":
    unittest.main()
