import unittest
from pathlib import Path
from unittest.mock import patch

import cv2

from motor import Motor, Opcoes, Parada, SemResposta
from simulador import Simulador
from visao import ALTERAR, Ilegivel, Visao, carregar


class TestMotor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv2.setNumThreads(1)
        cls.v = Visao()

    def setUp(self):
        self.s = Simulador(self.v)

    def rodar(self, **opcoes):
        motor = Motor(self.s, self.v, Opcoes(**opcoes))
        try:
            return motor.executar()
        finally:
            self.assertFalse(self.s.acionado)

    def test_todas_com_aviso_mitico(self):
        fim = self.rodar(limite=0)
        self.assertEqual(len(fim.leitura.prontas), 7)
        self.assertEqual(fim.leitura.abertas, ())
        self.assertEqual(fim.tentativas, 15)
        for acao in ("rolou", "confirmou"):
            self.assertEqual([i for nome, i in self.s.historico if nome == acao],
                             [i for i in (1, 3, 4, 5, 6) for _ in range(3)])
        self.assertFalse(self.s.aviso)

    def test_ja_terminou_sem_clique(self):
        self.s.valores = [2] * 7
        self.s.abertas.clear()
        self.assertEqual(self.rodar().tentativas, 0)
        self.assertFalse(self.s.historico)

    def test_varias_abertas_incluindo_meta(self):
        self.s.abertas = {0, 1, 2, 4, 6}
        self.s.exigir_aviso = False
        self.s.sorteios[1].appendleft(0)
        fim = self.rodar(limite=1)
        self.assertEqual(fim.leitura.prontas, (0, 1, 2))
        self.assertEqual(self.s.abertas, set())
        self.assertEqual(self.s.historico[-2:], [("rolou", 1), ("travou", 1)])

    def test_inicia_com_tudo_travado(self):
        self.s.abertas.clear()
        fim = self.rodar(limite=1)
        self.assertEqual(self.s.historico[0], ("abriu", 1))
        self.assertEqual(fim.tentativas, 1)

    def test_jogo_nao_permite_travar_todas(self):
        self.s.aceitar_todos_fechados = False
        self.s.valores = [2, 0, 2, 6, 2, 0, 0]
        self.s.sorteios[3].appendleft(0)
        fim = self.rodar()
        self.assertEqual(len(fim.leitura.prontas), 7)
        self.assertEqual(fim.leitura.abertas, (3,))
        self.assertIn("ficou aberto", fim.mensagem)
        self.assertEqual(self.s.historico[:2], [("abriu", 3), ("travou", 1)])

    def test_cadeado_sem_resposta(self):
        self.s.abertas = {1, 3}
        with patch.object(self.s, "_aplicar") as aplicar, self.assertRaises(SemResposta):
            self.rodar()
        self.assertEqual(aplicar.call_count, 1)
        self.assertNotEqual(aplicar.call_args.args[0], ALTERAR)

    def test_segurar_solta_quando_atinge_meta(self):
        self.s.exigir_aviso = False
        self.s.valores = [0, 1, 2, 2, 0, 2, 2]
        fim = self.rodar(segurar=True)
        self.assertEqual(len(fim.leitura.prontas), 7)
        self.assertEqual(fim.tentativas, 3)
        self.assertEqual(self.s.historico[-1], ("travou", 1))

    def test_segurar_solta_para_confirmar_mitica(self):
        self.s.sorteios[1].appendleft(2)
        fim = self.rodar(limite=1, segurar=True)
        self.assertEqual(fim.tentativas, 1)
        self.assertEqual(self.s.historico, [("confirmou", 1), ("rolou", 1), ("travou", 1)])

    def test_parar_enquanto_segura(self):
        self.s.parar_em = 0.25
        with self.assertRaisesRegex(Parada, "simulada"):
            self.rodar(segurar=True)
        self.assertEqual(self.s.ponto, ALTERAR)
        self.assertFalse(self.s.historico)

    def test_sem_consentimento_para_mitica(self):
        with self.assertRaisesRegex(Parada, "mítica"):
            self.rodar(confirmar_mitica=False)
        self.assertTrue(self.s.aviso)
        self.assertFalse(self.s.historico)

    def test_retomar_com_aviso_ja_aberto(self):
        self.s.aviso = True
        fim = self.rodar(limite=1)
        self.assertEqual(fim.tentativas, 1)
        self.assertEqual(self.s.historico, [("confirmou", 1), ("rolou", 1)])

    def test_redefinir_esquiva_da_captura(self):
        arquivo = Path(__file__).with_name("aviso_esquiva.png")
        captura = carregar(arquivo)
        aviso = self.v.localizar(captura).recortar(captura)
        self.s.aviso = True
        def capturar():
            return aviso.copy() if self.s.aviso else self.s.imagem()
        with patch.object(self.s, "capturar", capturar):
            fim = self.rodar(segurar=True, limite=1)
        self.assertEqual(fim.tentativas, 1)
        self.assertEqual(self.s.historico, [("confirmou", 1), ("rolou", 1)])
        self.assertEqual(fim.leitura.prontas, (0, 2))

    def test_aviso_depois_de_varios_resultados_segurando(self):
        self.s.exigir_aviso = False
        self.s.aviso_apos = 2
        fim = self.rodar(segurar=True, limite=3)
        self.assertEqual(self.s.historico, [("rolou", 1), ("rolou", 1),
                                           ("confirmou", 1), ("rolou", 1), ("travou", 1)])
        self.assertEqual(fim.tentativas, 3)

    def test_aviso_depois_de_40_segurando(self):
        self.s.valores = [0, 1, 2, 2, 0, 2, 2]
        self.s.exigir_aviso = False
        self.s.aviso_apos = 3
        fim = self.rodar(segurar=True)
        self.assertEqual(len(fim.leitura.prontas), 7)
        self.assertEqual(self.s.historico[-2:], [("cancelou", 1), ("travou", 1)])
        self.assertNotIn(("confirmou", 1), self.s.historico)

    def test_retomar_com_40_na_ultima_linha_atras_do_aviso(self):
        self.s.valores = [2, 2, 2, 2, 2, 2, 0]
        self.s.abertas = {6}
        self.s.aviso = True
        fim = self.rodar()
        self.assertEqual(fim.tentativas, 0)
        self.assertEqual(self.s.historico, [("cancelou", 6), ("travou", 6)])

    def test_aviso_com_duas_linhas_abertas(self):
        self.s.abertas = {1, 3}
        self.s.aviso = True
        with self.assertRaises(Parada):
            self.rodar()
        self.assertFalse(self.s.historico)

    def test_mudou_atras_da_confirmacao(self):
        def capturar():
            if self.s.aviso and self.s.ponto != ALTERAR:
                self.s.valores[1] = 0
            return self.s.imagem()
        with patch.object(self.s, "capturar", capturar), self.assertRaisesRegex(Parada, "Não confirmei"):
            self.rodar()
        self.assertTrue(self.s.aviso)
        self.assertFalse(self.s.historico)

    def test_resultado_igual_nao_repete_clique_as_cegas(self):
        self.s.exigir_aviso = False
        self.s.sorteios[1].clear()
        with self.assertRaises(SemResposta):
            self.rodar(limite=100)
        self.assertEqual(self.s.historico, [("rolou", 1)])

    def test_apos_troca_de_aba_ou_cadeado_para(self):
        self.s.exigir_aviso = False
        def capturar():
            imagem = self.s.imagem()
            if self.s.historico:
                imagem[12:48, 260:358] = self.v.aviso[12:48, 260:358]
            return imagem
        with patch.object(self.s, "capturar", capturar), self.assertRaisesRegex(Parada, "aba"):
            self.rodar()
        self.assertEqual(self.s.historico, [("rolou", 1)])

    def test_muda_cadeado_antes_do_clique(self):
        def apontar(ponto):
            self.s.ponto = ponto
            self.s.abertas.add(3)
        with patch.object(self.s, "apontar", apontar), self.assertRaises((Parada, Ilegivel)):
            self.rodar()
        self.assertFalse(self.s.historico)
        self.assertIsNone(self.s.pendente)

    def test_botao_incorreto(self):
        imagem = self.s.imagem()
        imagem[350:395, 109:260] = 25
        with patch.object(self.s, "capturar", return_value=imagem), self.assertRaisesRegex(Parada, "Alterar"):
            self.rodar()
        self.assertIsNone(self.s.ponto)

    def test_opcoes_invalidas(self):
        for config in (dict(limite=1_000_001), dict(limite=-1), dict(intervalo_ms=1), dict(intervalo_ms=5001)):
            with self.assertRaises(ValueError):
                Opcoes(**config)


if __name__ == "__main__":
    unittest.main()
