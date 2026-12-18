"""Teste em memória com os recortes do jogo. Não acessa tela, janelas ou mouse."""

import argparse
from collections import deque

import cv2

from motor import Motor, Opcoes, Parada
from visao import ALTERAR, CANCELAR, CENTROS, POS_CADEADO, REDEFINIR, Visao


class Simulador:
    def __init__(self, visao: Visao):
        self.visao = visao
        self.tempo = 0.0
        self.abertas = {1}
        self.valores = list(range(7))
        self.alvos = {0, 2}  # os dois exemplos de ATQ 40% na referência
        self.sorteios = [deque([7, 3 if i != 3 else 1, 0 if i in (1, 3, 4) else 2])
                         for i in range(7)]
        self.exigir_aviso = True
        self.aviso_apos = None
        self.aceitar_todos_fechados = True
        self.aviso = False
        self.ponto = None
        self.acionado = False
        self.inicio = 0.0
        self.pendente = None
        self.historico = []
        self.parar_em = None

    def usar_ouro(self):
        self.visao.meta = self.visao.meta_ouro()
        self.alvos = {7, 8}
        self.valores[0], self.valores[5] = 7, 8
        self.sorteios = [deque([7 if i % 2 else 8]) for i in range(7)]

    def imagem(self):
        tela = self.visao.base.copy()
        for i, y in enumerate(CENTROS):
            origem = 118 if i in self.abertas else 80
            if (i == 1) != (i in self.abertas):
                for a, b in ((-16, -11), (12, 17)):
                    tela[y+a:y+b, 35:344] = self.visao.base[origem+a:origem+b, 35:344]
                for a, b in ((35, 41), (306, 344)):
                    tela[y-11:y+12, a:b] = self.visao.base[origem-11:origem+12, a:b]
            valor = self.valores[i]
            if valor in (7, 8):  # Ouro de monstros 40% com e sem (x 2)
                o = CENTROS[0 if valor == 7 else 5]
                letras = cv2.convertScaleAbs(self.visao.aviso[o-10:o+12, 71:307], alpha=1/0.808)
            else:
                o = CENTROS[valor]
                letras = self.visao.base[o-10:o+12, 71:307]
            tela[y-10:y+12, 71:307] = letras
        if len(self.abertas) != 1:
            tela[349:394, 107:265] = (36, 40, 48)
        if self.aviso:
            tela = cv2.convertScaleAbs(tela, alpha=0.80)
            tela[312:] = self.visao.aviso[312:]
        return tela

    def capturar(self):
        return self.imagem()

    def apontar(self, ponto):
        self.ponto = ponto

    def pressionar(self):
        assert not self.acionado
        self.acionado = True
        self.inicio = self.tempo
        self.repetindo = False
        self.proxima = self.tempo + 0.28

    def _sortear(self):
        assert len(self.abertas) == 1
        i = next(iter(self.abertas))
        assert self.valores[i] not in self.alvos, "Tentativa de trocar uma meta atingida"
        self.historico.append(("rolou", i))
        if self.sorteios[i]:
            self.valores[i] = self.sorteios[i].popleft()

    def _aplicar(self, ponto):
        if self.aviso:
            if ponto == CANCELAR:
                self.aviso = False
                self.historico.append(("cancelou", next(iter(self.abertas))))
                return
            assert ponto == REDEFINIR
            self.aviso = False
            self.historico.append(("confirmou", next(iter(self.abertas))))
            self._sortear()
        elif ponto == ALTERAR:
            assert len(self.abertas) == 1
            i = next(iter(self.abertas))
            assert self.valores[i] not in self.alvos
            if self.exigir_aviso:
                self.aviso = True
            else:
                self._sortear()
                if self.aviso_apos == len(self.historico):
                    self.aviso = True
        else:
            assert ponto[0] == POS_CADEADO
            i = CENTROS.index(ponto[1])
            if i in self.abertas:
                if len(self.abertas) > 1 or self.aceitar_todos_fechados:
                    self.abertas.remove(i)
                    self.historico.append(("travou", i))
            else:
                assert self.valores[i] not in self.alvos
                self.abertas.add(i)
                self.historico.append(("abriu", i))

    def soltar(self):
        if self.acionado:
            self.acionado = False
            if not self.repetindo:
                self.pendente = (self.tempo + 0.080, self.ponto)

    def agora(self):
        return self.tempo

    def esperar(self, segundos):
        self.tempo += segundos
        if self.parar_em is not None and self.tempo >= self.parar_em:
            raise Parada("Parada simulada")
        if self.pendente and self.tempo >= self.pendente[0]:
            self._aplicar(self.pendente[1])
            self.pendente = None
        if self.acionado and self.ponto == ALTERAR and self.tempo >= self.proxima:
            self._aplicar(self.ponto)
            self.proxima = self.tempo + 0.11
            self.repetindo = True


def demonstrar(ouro=False):
    visao = Visao()
    jogo = Simulador(visao)
    if ouro:
        jogo.usar_ouro()
    motor = Motor(jogo, visao, Opcoes(), lambda evento: print(evento.mensagem))
    print(f"Simulação local de {visao.nome_meta}. Nenhum clique no Windows.")
    for i, linha in enumerate(motor.ler_estavel().leitura.linhas, 1):
        print(f"{i}  {linha.descricao}  {'travada' if linha.travada else 'aberta'}")
    fim = motor.executar()
    print(fim.mensagem, f"Foram simuladas {fim.tentativas} rolagens.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simule as sete linhas sem abrir o jogo.")
    parser.add_argument("--ouro", action="store_true", help="Usar a meta de Ouro de monstros 40%%.")
    demonstrar(parser.parse_args().ouro)
