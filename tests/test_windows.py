import sys
import threading
import unittest
from unittest.mock import patch

from motor import Parada
from visao import ALTERAR, Visao

if sys.platform == "win32":
    import win_jogo as win


@unittest.skipUnless(sys.platform == "win32", "Testes da camada do Windows")
class TestWindows(unittest.TestCase):
    def setUp(self):
        self.visao = Visao()
        self.parar = threading.Event()
        self.pos = (0, 0)
        self.foco = 100
        self.dona = 100
        self.area = (51, 100, 420, 526)
        self.nome = "MuMuNxDevice.exe"
        self.tecla = 0
        self.cliques = []

        def mover(x, y):
            self.pos = (x, y)
            return True

        def cursor(p):
            p._obj.x, p._obj.y = self.pos
            return True

        # Nenhum evento de mouse deste teste é enviado ao Windows.
        entrada = patch.multiple(win,
            _mouse=lambda evento, *args: self.cliques.append(evento),
            _mover=mover,
            _cursor=cursor,
            _foco=lambda: self.foco,
            _dona=lambda x, y: self.dona,
            limites=lambda hwnd: self.area,
            _tecla=lambda vk: -32768 if self.tecla == vk else 0,
            nome_executavel=lambda hwnd: self.nome,
            mumu_visivel=lambda: 100,
            capturar_area=lambda *args: self.visao.base.copy(),
        )
        entrada.start()
        self.addCleanup(entrada.stop)

    def test_fora_do_emulador_nao_inicia(self):
        self.nome = "visualizador.exe"
        with self.assertRaises(Parada):
            win.Janela(self.visao, self.parar)
        self.assertEqual(self.cliques, [])

    def test_modo_leitura_nao_controla_mouse(self):
        self.foco = 200
        janela = win.Janela(self.visao, self.parar, somente_ler=True)
        self.assertEqual(self.visao.ler(janela.capturar()).prontas, (0, 2))
        with self.assertRaises(Parada):
            janela.apontar(ALTERAR)
        with self.assertRaises(Parada):
            janela.pressionar()
        self.assertEqual(self.pos, (0, 0))
        self.assertEqual(self.cliques, [])

    def test_coordenadas_e_liberacao_unica(self):
        janela = win.Janela(self.visao, self.parar)
        janela.apontar(ALTERAR)
        self.assertEqual(self.pos, (194, 472))
        janela.pressionar()
        janela.soltar()
        janela.soltar()
        self.assertEqual(self.cliques, [2, 4])

    def test_recusa_clique_se_estado_mudou(self):
        for atributo, valor in (("foco", 200), ("area", (50, 100, 420, 526)),
                                ("dona", 200), ("tecla", 0x78), ("pos", (1, 2))):
            with self.subTest(atributo=atributo):
                janela = win.Janela(self.visao, self.parar)
                janela.apontar(ALTERAR)
                with patch.object(self, atributo, valor), self.assertRaises(Parada):
                    janela.pressionar()
        self.assertEqual(self.cliques, [])

    def test_cancelamento_entre_a_leitura_e_o_clique(self):
        janela = win.Janela(self.visao, self.parar)
        janela.apontar(ALTERAR)
        self.parar.set()
        with self.assertRaises(Parada):
            janela.pressionar()
        self.assertEqual(self.cliques, [])


if __name__ == "__main__":
    unittest.main()
