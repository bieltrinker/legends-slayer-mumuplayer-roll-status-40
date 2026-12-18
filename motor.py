"""Lógica de rolagem. A interface de entrada pode ser o Windows ou um simulador."""

from dataclasses import dataclass
from typing import Callable, Protocol

import numpy as np

from visao import ALTERAR, CANCELAR, CENTROS, POS_CADEADO, REDEFINIR, Ilegivel, Leitura, Visao


class Parada(Exception):
    """Interrupção pedida ou condição de segurança."""


class SemResposta(Parada):
    """O jogo não mostrou a mudança esperada."""


class Entrada(Protocol):
    def capturar(self) -> np.ndarray: ...
    def apontar(self, ponto: tuple[int, int]) -> None: ...
    def pressionar(self) -> None: ...
    def soltar(self) -> None: ...
    def agora(self) -> float: ...
    def esperar(self, segundos: float) -> None: ...


@dataclass(frozen=True)
class Opcoes:
    limite: int = 500
    segurar: bool = False
    confirmar_mitica: bool = True
    intervalo_ms: int = 300

    def __post_init__(self):
        if not 0 <= self.limite <= 1_000_000:
            raise ValueError("Use um limite entre 0 e 1.000.000.")
        if not 180 <= self.intervalo_ms <= 5000:
            raise ValueError("Use um intervalo de 180 a 5000 ms.")


@dataclass(frozen=True)
class Quadro:
    leitura: Leitura
    imagem: np.ndarray


@dataclass(frozen=True)
class Progresso:
    mensagem: str
    leitura: Leitura
    tentativas: int
    linha: int | None = None


class Motor:
    def __init__(self, entrada: Entrada, visao: Visao, opcoes: Opcoes,
                 informar: Callable[[Progresso], None] = lambda evento: None):
        self.io = entrada
        self.visao = visao
        self.opcoes = opcoes
        self.informar = informar
        self.tentativas = 0

    def _avisar(self, q: Quadro, mensagem: str, i: int | None = None):
        self.informar(Progresso(mensagem, q.leitura, self.tentativas, i))

    def _limite_atingido(self, extras: int = 0) -> bool:
        return self.opcoes.limite > 0 and self.tentativas + extras >= self.opcoes.limite

    def _quadro(self) -> Quadro:
        imagem = self.io.capturar()
        return Quadro(self.visao.ler(imagem), imagem)

    def ler_estavel(self, prazo: float = 1.3) -> Quadro:
        ate = self.io.agora() + prazo
        anterior = None
        inicio = 0.0
        motivo = "A imagem não estabilizou."
        while self.io.agora() < ate:
            try:
                atual = self._quadro()
                if anterior and anterior.leitura.mesma_tela(atual.leitura):
                    if self.io.agora() - inicio >= 0.09:
                        return atual
                else:
                    anterior = atual
                    inicio = self.io.agora()
            except Ilegivel as exc:
                anterior = None
                motivo = str(exc)
            self.io.esperar(0.032)
        raise Parada(motivo)

    @staticmethod
    def _validar_mudanca(antes: Leitura, depois: Leitura, rolando: int | None = None):
        if antes.pagina != depois.pagina:
            raise Parada("A aba de promoção mudou.")
        for i, (a, b) in enumerate(zip(antes.linhas, depois.linhas)):
            if i != rolando and not a.mesmo_texto(b):
                raise Parada(f"O texto da linha {i+1} mudou fora da rolagem esperada.")
        if rolando is not None and depois.abertas != (rolando,):
            raise Parada("Um cadeado mudou durante a rolagem.")

    def _preparar(self, anterior: Quadro, ponto: tuple[int, int]) -> Quadro:
        self.io.apontar(ponto)
        self.io.esperar(0.026)
        atual = self._quadro()
        if not atual.leitura.mesma_tela(anterior.leitura):
            raise Parada("O painel mudou antes do clique. Confira os valores.")
        return atual

    def _toque(self):
        try:
            self.io.pressionar()
            self.io.esperar(0.052)
        finally:
            self.io.soltar()

    def _cadeado(self, q: Quadro, i: int) -> Quadro:
        fechar = not q.leitura.linhas[i].travada
        if not fechar and q.leitura.linhas[i].pronta:
            raise Parada("Uma linha que atingiu a meta seria destravada.")
        verbo = "Travando" if fechar else "Abrindo"
        self._avisar(q, f"{verbo} a linha {i+1}…", i)
        self._preparar(q, (POS_CADEADO, CENTROS[i]))
        self._toque()
        esperadas = set(q.leitura.abertas) ^ {i}
        prazo = self.io.agora() + 2.1
        while self.io.agora() < prazo:
            self.io.esperar(0.055)
            try:
                nova = self._quadro()
            except Ilegivel:
                continue
            if nova.leitura.abertas == q.leitura.abertas:
                continue
            if set(nova.leitura.abertas) != esperadas:
                raise Parada(f"Mudou outro cadeado ao clicar na linha {i+1}.")
            final = self.ler_estavel()
            self._validar_mudanca(q.leitura, final.leitura)
            if set(final.leitura.abertas) != esperadas:
                raise Parada(f"O cadeado da linha {i+1} não ficou no estado esperado.")
            return final
        # Só trata como clique ignorado se todo o painel continuar idêntico.
        final = self.ler_estavel()
        if not q.leitura.mesma_tela(final.leitura):
            raise Parada(f"Não consegui confirmar o cadeado da linha {i+1}.")
        raise SemResposta(f"O cadeado da linha {i+1} não respondeu.")

    def _responder(self, aviso: Quadro, i: int, cancelar: bool = False):
        if not self.opcoes.confirmar_mitica:
            raise Parada("O jogo pediu a confirmação de mítica. O aviso ficou aberto.")
        if not aviso.leitura.aviso or aviso.leitura.abertas != (i,):
            raise Parada("O aviso exige uma única linha aberta.")
        if not cancelar and aviso.leitura.linhas[i].pronta:
            raise Parada("Meta atingida. Não confirmei a troca.")
        acao = "Fechando" if cancelar else "Confirmando"
        self._avisar(aviso, f"{acao} o aviso de mítica da linha {i+1}…", i)
        self.io.apontar(CANCELAR if cancelar else REDEFINIR)
        # Com o botão segurado, o jogo pode ter sorteado dezenas de valores.
        # A decisão depende do texto atual sob o aviso, lido novamente antes do clique.
        for pausa in (0.085, 0.055):
            self.io.esperar(pausa)
            atual = self._quadro()
            if (not atual.leitura.mesma_tela(aviso.leitura)
                    or not self.visao.mesmo_fundo(aviso.imagem, atual.imagem)):
                raise Parada("O aviso ou a linha mudou antes do clique. Não confirmei.")
        self._toque()

    def _fechar_aviso(self, aviso: Quadro, i: int) -> Quadro:
        self._responder(aviso, i, cancelar=True)
        ate = self.io.agora() + 2.5
        while self.io.agora() < ate:
            self.io.esperar(0.045)
            try:
                if self._quadro().leitura.aviso:
                    continue
            except Ilegivel:
                continue
            normal = self.ler_estavel()
            self._validar_mudanca(aviso.leitura, normal.leitura)
            if normal.leitura.aviso or normal.leitura.abertas != (i,):
                raise Parada("O painel não voltou ao estado esperado depois de fechar o aviso.")
            return normal
        raise SemResposta("O aviso de mítica não fechou.")

    def _segurar(self, q: Quadro, i: int) -> tuple[bool, bool]:
        """Solta ao ler a meta, encontrar um aviso ou perder a leitura do painel."""
        anterior = q.leitura.linhas[i]
        mudancas = 0
        viu_meta = False
        inicio = self.io.agora()
        ultima_mudanca = inicio
        proximo_informe = inicio + 0.35
        try:
            self.io.pressionar()
            while self.io.agora() - inicio < 6.0:
                self.io.esperar(0.005)
                try:
                    nova = self._quadro()
                except Ilegivel:
                    break
                self._validar_mudanca(q.leitura, nova.leitura, i)
                linha = nova.leitura.linhas[i]
                if not anterior.mesmo_texto(linha):
                    anterior = linha
                    ultima_mudanca = self.io.agora()
                    mudancas += 1
                if linha.pronta:
                    viu_meta = True
                    break
                if nova.leitura.aviso:
                    break
                if self._limite_atingido(mudancas):
                    break
                if self.io.agora() - ultima_mudanca > 1.35:
                    break
                if self.io.agora() >= proximo_informe:
                    self.informar(Progresso(f"Buscando {self.visao.nome_meta} na linha {i+1}…  F9 para.",
                                            nova.leitura, self.tentativas + mudancas, i))
                    proximo_informe = self.io.agora() + 0.35
        finally:
            self.io.soltar()
        self.tentativas += max(1, mudancas)
        return mudancas > 0, viu_meta

    def _rolar(self, q: Quadro, i: int) -> Quadro:
        if q.leitura.abertas != (i,) or q.leitura.linhas[i].pronta:
            raise Parada("A rolagem exige uma única linha aberta que ainda não atingiu a meta.")
        if not q.leitura.aviso and not q.leitura.pode_alterar:
            raise Parada("Não reconheci o botão Alterar x1 com custo de 5 cubos.")
        self._avisar(q, f"Buscando {self.visao.nome_meta} na linha {i+1}…", i)
        mudou = viu_meta = False
        confirmado = q.leitura.aviso
        if confirmado:
            antes = q
            self._responder(antes, i)
            self.tentativas += 1
        else:
            antes = self._preparar(q, ALTERAR)
            if self.opcoes.segurar:
                mudou, viu_meta = self._segurar(antes, i)
            else:
                self._toque()
                self.tentativas += 1
        inicio = self.io.agora()
        prazo = inicio + max(3.0, self.opcoes.intervalo_ms / 1000 + 2)
        motivo = "O resultado não mudou. Verifique o jogo antes de retomar."
        while self.io.agora() < prazo:
            self.io.esperar(0.034)
            try:
                atual = self._quadro()
                leitura = atual.leitura
            except Ilegivel as exc:
                motivo = str(exc)
                continue
            self._validar_mudanca(antes.leitura, leitura, i)
            if leitura.aviso:
                if confirmado:
                    continue
                if leitura.linhas[i].pronta:
                    return self._fechar_aviso(atual, i)
                if viu_meta:
                    raise Parada("O valor mudou depois de uma possível meta. Não confirmei.")
                nova_rolagem = mudou or not antes.leitura.linhas[i].mesmo_texto(leitura.linhas[i])
                if nova_rolagem and not self.opcoes.segurar:
                    raise Parada("O resultado mudou antes da confirmação. Não confirmei.")
                if nova_rolagem and self._limite_atingido():
                    return self._fechar_aviso(atual, i)
                self._responder(atual, i)
                if nova_rolagem:
                    self.tentativas += 1
                antes = atual
                confirmado = True
                mudou = False
                inicio = self.io.agora()
                prazo = inicio + max(3.0, self.opcoes.intervalo_ms / 1000 + 2)
                motivo = "A confirmação não produziu um novo resultado visível."
                continue
            viu_meta |= leitura.linhas[i].pronta
            mudou |= not antes.leitura.linhas[i].mesmo_texto(leitura.linhas[i])
            if not mudou or self.io.agora() - inicio < self.opcoes.intervalo_ms / 1000:
                continue
            final = self.ler_estavel()
            self._validar_mudanca(antes.leitura, final.leitura, i)
            if viu_meta and not final.leitura.linhas[i].pronta:
                raise Parada("A meta parece ter passado antes de soltar. Use o modo de um toque.")
            return final
        raise SemResposta(motivo)

    def executar(self) -> Progresso:
        try:
            q = self.ler_estavel()
            while True:
                prontas = q.leitura.prontas
                abertas = q.leitura.abertas
                if q.leitura.aviso:
                    if len(abertas) != 1:
                        raise Parada("Feche o aviso. Há mais ou menos de uma linha aberta.")
                    i = abertas[0]
                    if i in prontas or self._limite_atingido():
                        q = self._fechar_aviso(q, i)
                    else:
                        q = self._rolar(q, i)
                    continue
                pendentes = [i for i in range(7) if i not in prontas]
                proteger = [i for i in abertas if i in prontas]
                if proteger:
                    try:
                        q = self._cadeado(q, proteger[0])
                    except SemResposta:
                        # Algumas versões impedem fechar o último cadeado.
                        if len(abertas) != 1:
                            raise
                        if not pendentes:
                            return Progresso(f"7/7 com {self.visao.nome_meta}. O último cadeado (linha {abertas[0]+1}) "
                                             "ficou aberto. Não role mais.", q.leitura, self.tentativas)
                        if self._limite_atingido():
                            raise
                        q = self._cadeado(q, pendentes[0])
                    continue
                if not pendentes:
                    return Progresso(f"7/7 com {self.visao.nome_meta}. Todos os cadeados fechados.",
                                     q.leitura, self.tentativas)
                if self._limite_atingido():
                    return Progresso("Limite atingido. Confira as linhas antes de iniciar de novo.",
                                     q.leitura, self.tentativas)
                if len(abertas) > 1:
                    q = self._cadeado(q, abertas[-1])
                elif not abertas:
                    q = self._cadeado(q, pendentes[0])
                else:
                    q = self._rolar(q, abertas[0])
        finally:
            self.io.soltar()
