"""I03 (rascunho): celular local com pareamento, autenticação pelo gesto, consentimento e sem nuvem."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import i03_celular as m  # noqa: E402


def pareado():
    p = m.Pareamento(m.CASA)
    p.consentir(0.0)
    p.escolher("meowface-vts", m.CEL, 0.0)
    p.pacote(m.CEL, m._rosto(0.1), 0.1)
    for t, a in m._piscadas(0.2):
        p.pacote(m.CEL, a, t)
    return p


class Celular(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_ip_publico_tem_motivo_claro(self):
        placa, motivo = m.conferir_ip("8.8.8.8", m.CASA)
        self.assertIsNone(placa)
        self.assertIn("internet", motivo)

    def test_rede_de_convidados(self):
        _, motivo = m.conferir_ip("192.168.1.40", m.CASA)
        self.assertIn("mesmo Wi-Fi", motivo)

    def test_uma_piscada_nao_basta(self):
        p = m.Pareamento(m.CASA)
        p.consentir(0.0)
        p.escolher("meowface-vts", m.CEL, 0.0)
        p.pacote(m.CEL, m._rosto(0.1), 0.1)
        for t, a in m._piscadas(0.2, n=1):
            p.pacote(m.CEL, a, t)
        self.assertEqual(p.estado, "desafio")

    def test_pacote_malformado_do_celular_so_conta(self):
        p = pareado()
        self.assertIsNone(p.pacote(m.CEL, None, 5.0))
        self.assertEqual(p.contagem["ruins"], 1)
        self.assertEqual(p.estado, "pareado")

    def test_consentimento_de_texto_antigo_recusado(self):
        p = m.Pareamento(m.CASA)
        with self.assertRaises(ValueError):
            p.consentir(0.0, versao=m.VERSAO_CONSENTIMENTO - 1)

    def test_texto_do_consentimento_diz_o_essencial(self):
        t = m.TEXTO_CONSENTIMENTO
        for palavra in ("imagem", "internet", "IP", "apagar", "rede de confiança"):
            self.assertIn(palavra, t)

    def test_revogar_avisa_para_fechar_o_app(self):
        p = pareado()
        p.revogar(9.0)
        self.assertIn("feche o app", p.dica)

    def test_loopback_so_em_teste(self):
        self.assertIsNone(m.conferir_ip("127.0.0.2", m.CASA)[0])
        self.assertEqual(m.conferir_ip("127.0.0.2", m.CASA, permitir_loopback=True)[0], "127.0.0.2")


if __name__ == "__main__":
    unittest.main()
