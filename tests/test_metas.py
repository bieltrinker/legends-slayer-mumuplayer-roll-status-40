"""Metas por exemplo, persistência local e decisões de rolagem sem acesso ao jogo."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from metas import ATQ, OURO, MetaVisual, metas_locais, salvar_exemplo
from motor import Motor, Opcoes
from simulador import Simulador
from visao import Visao, carregar


class TestMetas(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.v = Visao()
        self.s = Simulador(self.v)

    def test_trocar_meta_muda_as_linhas_protegidas(self):
        atq = self.v.ler(self.v.base)
        self.assertEqual(self.v.nome_meta, ATQ)
        self.v.meta = self.v.meta_ouro()
        self.assertEqual(self.v.nome_meta, OURO)
        self.assertEqual(self.v.ler(self.v.aviso).prontas, (0, 5))
        self.assertEqual(self.v.ler(self.v.base).prontas, ())
        self.v.meta = None
        self.assertTrue(atq.mesma_tela(self.v.ler(self.v.base)))
        self.assertEqual(self.v.ler(self.v.aviso).prontas, ())

    def test_ouro_com_e_sem_dobro_em_tamanhos_diferentes(self):
        self.v.meta = self.v.meta_ouro()
        for tamanho in range(80, 221):
            escala = tamanho / 100
            with self.subTest(escala=escala):
                imagem = cv2.resize(self.v.aviso, None, fx=escala, fy=escala)
                painel = self.v.localizar(imagem).recortar(imagem)
                self.assertEqual(self.v.ler(painel).prontas, (0, 5))

    def test_ouro_em_qualquer_linha_inclusive_atras_do_aviso(self):
        self.s.usar_ouro()
        for valor in [7, 8]:
            self.s.valores = [valor] * 7
            for aviso in [False, True]:
                self.s.aviso = aviso
                leitura = self.v.ler(self.s.imagem())
                self.assertEqual(leitura.prontas, tuple(range(7)))
                self.assertTrue(all(l.amostra is not None for l in leitura.linhas))

    def test_ouro_ate_sete_sem_trocar_a_meta(self):
        self.s.usar_ouro()
        fim = Motor(self.s, self.v, Opcoes()).executar()
        self.assertEqual(fim.leitura.prontas, tuple(range(7)))
        self.assertEqual(fim.leitura.abertas, ())
        self.assertIn(OURO, fim.mensagem)
        self.assertEqual([i for nome, i in self.s.historico if nome == "rolou"], [1, 2, 3, 4, 6])

    def test_ouro_aberto_no_aviso_cancela_e_trava(self):
        self.s.usar_ouro()
        self.s.valores = [7] * 6 + [8]
        self.s.aviso = True
        self.s.abertas = {6}
        fim = Motor(self.s, self.v, Opcoes()).executar()
        self.assertEqual(fim.tentativas, 0)
        self.assertEqual(self.s.historico, [("cancelou", 6), ("travou", 6)])

    def test_atq_40_pode_ser_substituido_quando_a_meta_e_ouro(self):
        self.s.usar_ouro()
        self.s.abertas = {2}
        self.s.aviso = True
        fim = Motor(self.s, self.v, Opcoes(limite=1)).executar()
        self.assertEqual(fim.leitura.prontas, (0, 2, 5))
        self.assertEqual(self.s.historico, [("confirmou", 2), ("rolou", 2), ("travou", 2)])

    def test_um_digito_diferente_nao_conta(self):
        linhas = self.v.ler(self.v.aviso).linhas
        for indice in [1, 3, 4]:
            self.v.meta = MetaVisual.criar("Dano crítico", [linhas[indice].texto])
            self.assertEqual(self.v.ler(self.v.aviso).prontas, (indice,))
        linhas = self.v.ler(self.v.base).linhas
        self.v.meta = MetaVisual.criar("ATQ 39", [linhas[3].texto, linhas[6].texto])
        self.assertEqual(self.v.ler(self.v.base).prontas, (3, 4, 6))

    def test_esquiva_cadastrada_evitaria_redefinir(self):
        imagem = carregar(Path(__file__).with_name("aviso_esquiva.png"))
        painel = self.v.localizar(imagem).recortar(imagem)
        exemplo = self.v.ler(painel).linhas[1].texto
        self.v.meta = MetaVisual.criar("Esquiva 27", [exemplo])
        self.assertEqual(self.v.ler(painel).prontas, (1,))
        self.assertEqual(self.v.ler(self.v.base).prontas, ())

    def test_salvar_reabrir_e_acrescentar_variacao(self):
        with TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            nome = "Bônus de ouro 40%"
            linhas = self.v.ler(self.v.aviso).linhas
            self.assertEqual(metas_locais(raiz), {})
            salvar_exemplo(nome, linhas[0].texto, raiz)
            salvar_exemplo(nome, linhas[0].texto, raiz)
            self.v.meta = metas_locais(raiz)[nome]
            self.assertEqual(self.v.ler(self.v.aviso).prontas, (0,))
            salvar_exemplo(nome, linhas[5].texto, raiz)
            self.v.meta = metas_locais(raiz)[nome]
            self.assertEqual(self.v.ler(self.v.aviso).prontas, (0, 5))
            arquivos = list(raiz.rglob("*.png"))
            self.assertEqual(len(arquivos), 2)
            for arquivo in arquivos:
                self.assertEqual(carregar(arquivo).shape[:2], (22, 236))

    def test_nao_grava_fora_da_pasta_nem_sobrescreve_metas_iniciais(self):
        exemplo = self.v.ler(self.v.base).linhas[0].texto
        with TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            for nome in ("", ".", "..", "../vazar", "pasta/fora", r"pasta\fora", "x" * 33,
                         "A.", "teste*", OURO.upper(), ATQ.lower()):
                with self.subTest(nome=nome), self.assertRaises(ValueError):
                    salvar_exemplo(nome, exemplo, raiz)
            self.assertFalse(list(raiz.iterdir()))

    def test_rejeita_arquivo_invalido(self):
        with TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            alvo = raiz / "Dano"
            alvo.mkdir()
            for dados in (b"", b"invalido", cv2.imencode(".png", self.v.base)[1].tobytes()):
                (alvo / "exemplo.png").write_bytes(dados)
                with self.assertRaisesRegex(ValueError, "exemplo.png"):
                    metas_locais(raiz)
            with self.assertRaises(ValueError):
                salvar_exemplo("Dano", np.zeros((22, 236), np.uint8), raiz)
