"""Testes do modo em segundo plano. Nenhum comando sai para um emulador."""

import ctypes as ct
from pathlib import Path
import subprocess
import threading
import unittest
from unittest.mock import Mock, call, patch

import cv2
import numpy as np

import mumu
from motor import Motor, Opcoes, Parada
from simulador import Simulador
from visao import ALTERAR, CANCELAR, REDEFINIR, Visao


class TestSegundoPlano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv2.setNumThreads(1)
        cls.v = Visao()

    def setUp(self):
        self.s = Simulador(self.v)
        self.parar = threading.Event()
        self.vm = Mock(spec=mumu.Instancia)
        self.vm.jogo_ativo.return_value = True
        self.tela = Mock(id=4, largura=369, altura=426)
        self.tela.capturar.side_effect = self.s.imagem
        self.vm.toque.side_effect = self._evento
        for p in [patch("mumu.encontrar_instancia", return_value=self.vm),
                  patch("mumu.TelaAndroid", return_value=self.tela)]:
            p.start()
            self.addCleanup(p.stop)

    def _evento(self, display, ponto, evento):
        self.assertEqual(display, 4)
        if evento == "DOWN":
            self.s.apontar(ponto)
            self.s.pressionar()
        else:
            self.assertEqual(evento, "UP")
            self.assertEqual(ponto, self.s.ponto)
            self.s.soltar()

    def _abrir(self, leitura=False):
        io = mumu.SegundoPlano(self.v, self.parar, somente_ler=leitura)
        self.addCleanup(io.fechar)
        io.agora = self.s.agora
        io.esperar = self.s.esperar
        return io

    def test_ate_sete_com_redefinir(self):
        io = self._abrir()
        fim = Motor(io, self.v, Opcoes(limite=0)).executar()
        self.assertEqual(len(fim.leitura.prontas), 7)
        self.assertEqual(fim.leitura.abertas, ())
        self.assertIn(call(4, REDEFINIR, "DOWN"), self.vm.toque.call_args_list)
        self.assertEqual(fim.tentativas, 15)
        self.assertFalse(self.s.acionado)

    def test_segura_e_fecha_no_x_quando_e_40(self):
        self.s.valores = [0, 1, 0, 2, 0, 0, 2]
        self.s.exigir_aviso = False
        self.s.aviso_apos = 3
        io = self._abrir()
        fim = Motor(io, self.v, Opcoes(segurar=True)).executar()
        self.assertEqual(len(fim.leitura.prontas), 7)
        self.assertEqual(self.s.historico[-2:], [("cancelou", 1), ("travou", 1)])
        self.assertIn(call(4, CANCELAR, "DOWN"), self.vm.toque.call_args_list)
        self.assertNotIn(call(4, REDEFINIR, "DOWN"), self.vm.toque.call_args_list)

    def test_diagnostico_sem_toque(self):
        io = self._abrir(leitura=True)
        self.assertEqual(Motor(io, self.v, Opcoes()).ler_estavel().leitura.prontas, (0, 2))
        with self.assertRaises(Parada):
            io.apontar(ALTERAR)
        with self.assertRaises(Parada):
            io.pressionar()
        self.vm.toque.assert_not_called()

    def test_nao_aceita_coordenada_qualquer(self):
        io = self._abrir()
        with self.assertRaises(Parada):
            io.apontar((25, 50))
        with self.assertRaises(Parada):
            io.pressionar()
        self.vm.toque.assert_not_called()

    def test_f9_solta_uma_vez_mesmo_fechando(self):
        io = self._abrir()
        io.apontar(ALTERAR)
        io.pressionar()
        self.parar.set()
        io.soltar()
        io.fechar()
        io.fechar()
        self.vm.toque.assert_has_calls([call(4, ALTERAR, "DOWN"), call(4, ALTERAR, "UP")])
        self.assertEqual(self.vm.toque.call_count, 2)
        self.tela.fechar.assert_called_once()
        self.assertFalse(self.s.acionado)

    def test_mudanca_de_tela_durante_toque_envia_up_na_origem(self):
        io = self._abrir()
        io.apontar(ALTERAR)
        io.pressionar()
        self.tela.capturar.side_effect = Parada("Aba mudou")
        with self.assertRaises(Parada):
            io.capturar()
        io.fechar()
        self.vm.toque.assert_called_with(4, ALTERAR, "UP")

    def test_mudanca_de_tela_ou_cancelamento_antes_de_down(self):
        io = self._abrir()
        io.apontar(ALTERAR)
        self.tela.conferir.side_effect = Parada("Mudou")
        with self.assertRaises(Parada):
            io.pressionar()
        self.parar.set()
        with self.assertRaises(Parada):
            io.pressionar()
        self.vm.toque.assert_not_called()

    def test_toque_com_falha_sempre_solta(self):
        io = self._abrir()
        self.vm.toque.side_effect = [Parada("Falha no DOWN"), None]
        with self.assertRaisesRegex(Parada, "DOWN"):
            Motor(io, self.v, Opcoes()).executar()
        self.assertEqual(self.vm.toque.call_args_list, [
            call(4, ALTERAR, "DOWN"), call(4, ALTERAR, "UP")])

    def test_cancel_se_up_falhar(self):
        io = self._abrir()
        self.vm.toque.side_effect = [None, Parada("Falha no UP"), None]
        with self.assertRaisesRegex(Parada, "UP"):
            Motor(io, self.v, Opcoes()).executar()
        self.vm.toque.assert_called_with(4, ALTERAR, "CANCEL")
        self.assertTrue(self.parar.is_set())

    def test_tela_errada_desconecta_sem_toques(self):
        self.tela.capturar.side_effect = lambda: np.zeros_like(self.v.base)
        with self.assertRaises(Parada):
            self._abrir()
        self.vm.toque.assert_not_called()
        self.tela.fechar.assert_called_once()

    def test_troca_de_app_no_inicio(self):
        self.vm.jogo_ativo.return_value = False
        with self.assertRaisesRegex(Parada, "aplicativo"):
            self._abrir()
        self.tela.fechar.assert_called_once()


class TestGerente(unittest.TestCase):
    gerente = Path("Netease/nx_main/MuMuManager.exe")
    instancias = {
        "0": {"index": "0", "is_android_started": False},
        "2": {"index": "2", "pid": 99, "main_wnd": "000000ff", "is_android_started": True},
    }

    def test_descobre_indice_e_jogo_em_execucao(self):
        with patch("mumu._instalacoes", return_value=[self.gerente]), \
                patch("mumu._dados", side_effect=[self.instancias, {"active": mumu.PACOTE}]):
            self.assertEqual(mumu.encontrar_instancia(), mumu.Instancia(self.gerente, 2, 99, 255))

    def test_recusa_escolher_entre_dois_jogos(self):
        outra = {"1": dict(self.instancias["2"], index="1", pid=70)}
        dados = [self.instancias | outra, {"active": mumu.PACOTE}, {"active": mumu.PACOTE}]
        with patch("mumu._instalacoes", return_value=[self.gerente]), \
                patch("mumu._dados", side_effect=dados), self.assertRaisesRegex(Parada, "mais de uma"):
            mumu.encontrar_instancia()

    def test_ignora_outro_app(self):
        with patch("mumu._instalacoes", return_value=[self.gerente]), \
                patch("mumu._dados", side_effect=[self.instancias, {"active": "outro"}]), \
                self.assertRaises(Parada):
            mumu.encontrar_instancia()

    def test_coordenadas_android_sem_inversao_ou_mouse(self):
        vm = mumu.Instancia(self.gerente, 2, 99, 255)
        with patch.object(mumu.Instancia, "verificar_processo"), \
                patch("mumu.subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"", b"")) as executar:
            vm.toque(5, (774, 1018), "DOWN")
            vm.toque(5, (774, 1018), "UP")
        for chamada, evento in zip(executar.call_args_list, ("DOWN", "UP")):
            self.assertEqual(chamada.args[0], [str(self.gerente), "sh", "-v", "2", "-c",
                                               f"input touchscreen -d 5 motionevent {evento} 774 1018"])
            self.assertFalse(chamada.kwargs.get("shell"))

    def test_timeout_do_mumu(self):
        with patch("mumu.subprocess.run", side_effect=subprocess.TimeoutExpired("sh", 2)), \
                self.assertRaises(Parada):
            mumu._executar(self.gerente, "version")


class TestImagemAndroid(unittest.TestCase):
    def _tela(self):
        vm = Mock(raiz=Path("MuMu"), indice=1)
        sdk = Mock()
        sdk.nemu_connect.return_value = 42
        sdk.nemu_get_display_id.return_value = 7
        buf = np.zeros((500, 320, 4), dtype=np.uint8)
        buf[0, 0] = [32, 12, 120, 255]
        buf[-1, 3] = [10, 20, 30, 255]

        def ler(handle, display, tamanho, largura, altura, ptr):
            self.assertEqual((handle, display), (42, 7))
            largura._obj.value = 320
            altura._obj.value = 500
            if tamanho:
                self.assertEqual(buf.nbytes, tamanho)
                ct.memmove(ptr, buf.ctypes.data, tamanho)
            return 0
        sdk.nemu_capture_display.side_effect = ler
        with patch("mumu.ct.CDLL", return_value=sdk):
            tela = mumu.TelaAndroid(vm)
        self.addCleanup(tela.fechar)
        return tela, sdk

    def test_linha_inferior_e_canais_rgba(self):
        tela, sdk = self._tela()
        img = tela.capturar()
        self.assertEqual(img.shape, (500, 320, 3))
        self.assertEqual(img[0, 3].tolist(), [30, 20, 10])
        self.assertEqual(img[-1, 0].tolist(), [120, 12, 32])
        tela.fechar()
        tela.fechar()
        sdk.nemu_disconnect.assert_called_once_with(42)

    def test_troca_de_display_recusa_captura(self):
        tela, sdk = self._tela()
        sdk.nemu_get_display_id.return_value = 8
        with self.assertRaises(Parada):
            tela.capturar()

    def test_resolucao_mudou(self):
        tela, _ = self._tela()
        with patch.object(tela, "_captura", return_value=(500, 320)), self.assertRaises(Parada):
            tela.capturar()


if __name__ == "__main__":
    unittest.main()
