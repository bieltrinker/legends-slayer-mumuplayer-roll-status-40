"""Verifica a seleção do modo sem criar janelas, mover o mouse ou tocar no jogo."""

import queue
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from motor import Opcoes, Parada
from simulador import Simulador
from visao import Visao

if sys.platform == "win32":
    import assistente


@unittest.skipUnless(sys.platform == "win32", "Interface do Windows")
class TestAssistente(unittest.TestCase):
    def setUp(self):
        self.app = assistente.Assistente.__new__(assistente.Assistente)
        self.app.fila = queue.SimpleQueue()
        self.app.visao = Visao()
        self.app.entrada = None
        self.app.parar = threading.Event()
        self.app.hwnd = 766
        self.s = Simulador(self.app.visao)
        self.s.fechar = Mock()
        self.s.sorteios[1].appendleft(0)
        self.segundo = self._substituir("SegundoPlano", return_value=self.s)
        self.cursor = self._substituir("Janela", return_value=self.s)
        self.ativar = self._substituir("ativar_pelo_assistente", return_value=False)

    def _substituir(self, nome, **args):
        p = patch.object(assistente, nome, **args)
        self.addCleanup(p.stop)
        return p.start()

    def test_sem_foco_e_sem_cursor(self):
        self.app._trabalho(False, False, Opcoes(limite=1), True)
        self.ativar.assert_not_called()
        self.cursor.assert_not_called()
        self.segundo.assert_called_once_with(self.app.visao, self.app.parar, somente_ler=False)
        self.s.fechar.assert_called_once()
        self.assertEqual(self.s.historico, [("confirmou", 1), ("rolou", 1), ("travou", 1)])
        self.assertIsNone(self.app.entrada)

    def test_f6_usa_o_mesmo_canal_sem_toque(self):
        self.app._trabalho(True, False, Opcoes(), True)
        self.segundo.assert_called_once_with(self.app.visao, self.app.parar, somente_ler=True)
        self.cursor.assert_not_called()
        self.ativar.assert_not_called()
        self.assertEqual(self.s.historico, [])
        self.s.fechar.assert_called_once()
        tipo, leitura = self.app.fila.get_nowait()
        self.assertEqual(tipo, "exemplo")
        self.assertEqual(leitura.prontas, (0, 2))

    def test_seletor_troca_meta_e_apenas_rele(self):
        self.app.metas = {assistente.ATQ: None, assistente.OURO: self.app.visao.meta_ouro()}
        self.app.ocupado = self.app.fechando = False
        self.app.seletor = Mock()
        self.app.contador = Mock()
        self.app.total = Mock()
        self.app.linhas = [(Mock(), Mock(), Mock()) for _ in range(7)]
        self.app.mouse_livre = Mock()
        self.app.mouse_livre.get.return_value = True
        self.app._iniciar = Mock()
        self.app._aviso = Mock()
        self.app._selecionar_meta(assistente.OURO)
        self.assertEqual(self.app.visao.nome_meta, assistente.OURO)
        self.app._iniciar.assert_called_once_with(True, False)
        self.app.ocupado = True
        self.app._selecionar_meta(assistente.ATQ)
        self.assertEqual(self.app.visao.nome_meta, assistente.OURO)
        self.assertEqual(self.app._iniciar.call_count, 1)

    def test_ouro_usa_mesmos_controles_em_segundo_plano(self):
        self.s.usar_ouro()
        self.app._trabalho(False, False, Opcoes(limite=1, segurar=True), True)
        self.cursor.assert_not_called()
        self.ativar.assert_not_called()
        self.assertEqual(self.s.historico, [("confirmou", 1), ("rolou", 1), ("travou", 1)])
        self.assertIsNone(self.app.entrada)

    def test_sem_fallback_para_mouse(self):
        self.segundo.side_effect = Parada("MuMu fechado")
        self.app._trabalho(False, False, Opcoes(), True)
        self.cursor.assert_not_called()
        self.ativar.assert_not_called()
        self.assertEqual(self.app.fila.get_nowait(), ("erro", "MuMu fechado"))

    def test_cursor_so_quando_escolhido(self):
        self.app._trabalho(False, False, Opcoes(limite=1), False)
        self.segundo.assert_not_called()
        self.cursor.assert_called_once_with(self.app.visao, self.app.parar, somente_ler=False)
        self.ativar.assert_called_once_with(self.app.hwnd)

    def test_f9_na_contagem_cancela_antes_de_conectar(self):
        self.app._atalho("F9")
        self.app._trabalho(False, True, Opcoes(), True)
        self.segundo.assert_not_called()
        self.cursor.assert_not_called()
        self.ativar.assert_not_called()
