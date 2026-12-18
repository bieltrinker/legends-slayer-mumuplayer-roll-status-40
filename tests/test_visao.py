import unittest
from pathlib import Path

import cv2
import numpy as np

from simulador import Simulador
from visao import CENTROS, Ilegivel, Visao, carregar


class TestVisao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv2.setNumThreads(1)
        cls.v = Visao()

    def conferir_original(self, imagem):
        pos = self.v.localizar(imagem)
        l = self.v.ler(pos.recortar(imagem))
        self.assertEqual([a.valor for a in l.linhas], [40, 38, 40, 39, 39, 38, 39])
        self.assertEqual([a.dobro for a in l.linhas], [True, True, False, True, True, False, False])
        self.assertEqual(l.prontas, (0, 2))
        self.assertEqual(l.abertas, (1,))
        self.assertEqual(l.pagina, 1)
        self.assertTrue(l.pode_alterar)

    def test_tela_original(self):
        self.conferir_original(self.v.base)

    def test_tamanhos_e_posicoes(self):
        for tamanho in range(80, 221):
            escala = tamanho / 100
            with self.subTest(escala=escala):
                imagem = cv2.resize(self.v.base, None, fx=escala, fy=escala)
                imagem = cv2.copyMakeBorder(imagem, 45, 46, 60, 61, cv2.BORDER_CONSTANT,
                                           value=(90, 108, 77))
                self.conferir_original(imagem)

    def test_recusa_dois_paineis(self):
        with self.assertRaises(Ilegivel):
            self.v.localizar(np.concatenate([self.v.base, self.v.base], axis=1))

    def test_ouro_e_critico_nao_sao_atq(self):
        imagem = self.v.base.copy()
        for y in CENTROS[:-1]:
            imagem[y-10:y+12, 71:307] = self.v.aviso[y-10:y+12, 71:307]
        self.assertEqual(self.v.ler(imagem).prontas, ())

    def test_adicional_40_sem_sigla_atq(self):
        for x, y in [(126, 80), (141, 155)]:
            for a, b in ((114, 80), (128, 118), (150, 80), (146, 155), (170, 155)):
                imagem = self.v.base.copy()
                imagem[y-9:y+10, x:x+22] = self.v.aviso[b-9:b+10, a:a+22]
                self.assertNotIn(CENTROS.index(y), self.v.ler(imagem).prontas)

    def test_30_nao_e_40(self):
        for i, j in [(1, 0), (3, 0), (4, 0), (5, 2), (6, 2)]:
            imagem = self.v.base.copy()
            y, outro = CENTROS[i], CENTROS[j]
            x = 203 if j == 0 else 218
            imagem[y-7:y+8, x+8:x+15] = imagem[outro-7:outro+8, x+8:x+15]
            self.assertNotIn(i, self.v.ler(imagem).prontas)

    def test_aviso_requer_texto_botao_cancelar_e_mesmas_linhas(self):
        self.assertTrue(self.v.aviso_mitico(self.v.aviso))
        self.assertFalse(self.v.aviso_mitico(self.v.base))
        for y1, x1, y2, x2 in ((320, 90, 358, 280), (377, 137, 421, 232), (373, 8, 422, 55)):
            falso = self.v.aviso.copy()
            falso[y1:y2, x1:x2] = 0
            self.assertFalse(self.v.aviso_mitico(falso))
        s = Simulador(self.v)
        antes = s.imagem()
        s.aviso = True
        self.assertTrue(self.v.mesmo_fundo(antes, s.imagem()))
        s.valores[1] = 0
        self.assertFalse(self.v.mesmo_fundo(antes, s.imagem()))
        s.valores[1] = 1
        s.valores[6] = 2
        self.assertFalse(self.v.mesmo_fundo(antes, s.imagem()))

    def test_aviso_na_captura_do_mumu(self):
        arquivo = Path(__file__).with_name("aviso_esquiva.png")
        captura = carregar(arquivo)
        painel = self.v.localizar(captura).recortar(captura)
        leitura = self.v.ler(painel)
        self.assertEqual([l.valor for l in leitura.linhas], [40, None, 40, 39, 39, 38, 39])
        for tamanho in range(80, 221):
            escala = tamanho / 100
            with self.subTest(escala=escala):
                imagem = cv2.resize(painel, None, fx=escala, fy=escala)
                imagem = cv2.copyMakeBorder(imagem, 45, 45, 60, 60, cv2.BORDER_CONSTANT,
                                           value=(90, 108, 77))
                pos = self.v.localizar(imagem)
                l = self.v.ler(pos.recortar(imagem))
                self.assertTrue(l.aviso)
                self.assertEqual(l.abertas, (1,))
                self.assertEqual(l.prontas, (0, 2))

    def test_todos_os_cadeados_sob_aviso(self):
        s = Simulador(self.v)
        s.aviso = True
        for valor in (0, 2):
            s.valores = [valor] * 7
            for linha in range(7):
                s.abertas = {linha}
                l = self.v.ler(s.imagem())
                self.assertTrue(l.aviso)
                self.assertEqual(l.abertas, (linha,))
                self.assertEqual(len(l.prontas), 7)

    def test_todas_as_linhas_com_e_sem_dobro(self):
        s = Simulador(self.v)
        for valor in (0, 2):
            s.valores = [valor] * 7
            for abertas in [set(), set(range(7)), {0, 2, 5}, {6}]:
                s.abertas = abertas
                imagem = s.imagem()
                l = self.v.ler(self.v.localizar(imagem).recortar(imagem))
                self.assertEqual(len(l.prontas), 7)
                self.assertEqual(set(l.abertas), abertas)
                self.assertTrue(all(a.dobro == (valor == 0) for a in l.linhas))

    def test_sem_leitura_de_tela_incompleta(self):
        for y1, x1, y2, x2 in [(14, 20, 47, 215), (16, 266, 48, 354), (69, 310, 92, 333),
                               (110, 70, 130, 304), (185, 42, 202, 65), (350, 30, 390, 80)]:
            painel = self.v.base.copy()
            painel[y1:y2, x1:x2] = 0
            with self.assertRaises(Ilegivel):
                self.v.ler(painel)

    def test_troca_de_aba(self):
        imagem = self.v.base.copy()
        imagem[12:48, 260:358] = self.v.aviso[12:48, 260:358]
        self.assertEqual(self.v.ler(imagem).pagina, 3)

    def test_botao_ou_custo_coberto(self):
        for x1, x2 in [(109, 176), (181, 260), (221, 244), (156, 177)]:
            imagem = self.v.base.copy()
            imagem[350:395, x1:x2] = 25
            self.assertFalse(self.v.ler(imagem).pode_alterar)


if __name__ == "__main__":
    unittest.main()
