"""Leitura do monitor virtual do MuMu e toques no Android, sem controlar o mouse."""

import ctypes as ct
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import threading
import time

import cv2
import numpy as np

from motor import Parada
from visao import ALTERAR, CANCELAR, CENTROS, POS_CADEADO, REDEFINIR, Ilegivel, Visao


PACOTE = "com.gear2.growslayer"
PONTOS = frozenset([ALTERAR, CANCELAR, REDEFINIR, *((POS_CADEADO, y) for y in CENTROS)])


def _executar(gerente: Path, *argumentos: str, prazo=5) -> str:
    try:
        processo = subprocess.run(
            [str(gerente), *argumentos], cwd=gerente.parent, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=prazo, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise Parada("O MuMu demorou para responder. Verifique o emulador.") from exc
    except OSError as exc:
        raise Parada("Não consegui executar o MuMuManager.") from exc
    if processo.returncode:
        raise Parada("O MuMu recusou o comando. Confira a instância do jogo.")
    return processo.stdout.decode("utf-8-sig", errors="replace").strip()


def _dados(gerente, *args):
    try:
        obj = json.loads(_executar(gerente, *args))
    except ValueError as exc:
        raise Parada("O MuMuManager devolveu uma resposta inválida.") from exc
    if not isinstance(obj, dict):
        raise Parada("Formato de resposta do MuMuManager desconhecido.")
    return obj


def _instalacoes():
    # Só usa os arquivos instalados pelo MuMu. Não carrega DLLs da pasta do script.
    base = Path(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", r"C:\Program Files"))
    for raiz in sorted((base / "Netease").glob("MuMu*")):
        for pasta in ("nx_main", "shell"):
            gerente = raiz / pasta / "MuMuManager.exe"
            if gerente.is_file():
                yield gerente
                break


@dataclass(frozen=True)
class Instancia:
    gerente: Path
    indice: int
    pid: int
    hwnd: int

    @property
    def raiz(self):
        return self.gerente.parent.parent

    def biblioteca(self):
        sufixo = "_32" if ct.sizeof(ct.c_void_p) == 4 else ""
        for sub in ("nx_main", "nx_device/12.0/shell", "nx_device/15.0/shell", "shell"):
            dll = self.raiz / sub / "sdk" / f"external_renderer_ipc{sufixo}.dll"
            if dll.is_file():
                return dll
        raise Parada("O componente de captura do MuMu não foi encontrado.")

    def jogo_ativo(self):
        info = _dados(self.gerente, "control", "-v", str(self.indice), "app", "info", "-i")
        return info.get("active") == PACOTE

    def verificar_processo(self):
        # HWND e PID continuam os mesmos quando a janela é coberta ou minimizada.
        pid = ct.c_ulong()
        ct.windll.user32.GetWindowThreadProcessId(ct.c_void_p(self.hwnd), ct.byref(pid))
        if pid.value != self.pid:
            raise Parada("A instância do MuMu fechou ou foi reiniciada.")

    def toque(self, tela: int, ponto: tuple[int, int], evento: str):
        if evento not in ("DOWN", "UP", "CANCEL"):
            raise ValueError("Evento de toque inválido.")
        self.verificar_processo()
        x, y = ponto
        # O Android usa a origem no canto superior esquerdo da tela identificada
        # por -d. Este caminho não depende da orientação da tela principal do MuMu.
        comando = f"input touchscreen -d {int(tela)} motionevent {evento} {int(x)} {int(y)}"
        saida = _executar(self.gerente, "sh", "-v", str(self.indice), "-c", comando, prazo=2)
        if saida:
            raise Parada(f"O Android não confirmou o toque ({evento}).")


def encontrar_instancia() -> Instancia:
    gerentes = list(_instalacoes())
    if not gerentes:
        raise Parada("MuMuManager não encontrado em Arquivos de Programas / Netease.")
    candidatas = []
    for gerente in gerentes:
        dados = _dados(gerente, "info", "-v", "all")
        maquinas = [dados] if "index" in dados else dados.values()
        for vm in maquinas:
            if not isinstance(vm, dict) or not vm.get("is_android_started"):
                continue
            try:
                instancia = Instancia(gerente, int(vm["index"]), int(vm["pid"]), int(vm["main_wnd"], 16))
            except (KeyError, ValueError, TypeError) as exc:
                raise Parada("Não consegui identificar a instância em execução.") from exc
            if instancia.jogo_ativo():
                candidatas.append(instancia)
    if len(candidatas) > 1:
        raise Parada("O Slayer Legend está ativo em mais de uma instância. Deixe o jogo ativo em uma só.")
    if not candidatas:
        raise Parada("Abra o Slayer Legend na aba ativa do MuMu. A janela pode ficar minimizada.")
    return candidatas[0]


class TelaAndroid:
    """A biblioteca do MuMu só fornece imagens e o identificador da tela."""

    def __init__(self, instancia: Instancia):
        self.handle = 0
        try:
            self.lib = ct.CDLL(str(instancia.biblioteca()))
            inteiro = ct.c_int
            self.lib.nemu_connect.argtypes = [ct.c_wchar_p, inteiro]
            self.lib.nemu_connect.restype = inteiro
            self.lib.nemu_disconnect.argtypes = [inteiro]
            self.lib.nemu_disconnect.restype = None
            self.lib.nemu_get_display_id.argtypes = [inteiro, ct.c_char_p, inteiro]
            self.lib.nemu_get_display_id.restype = inteiro
            self.lib.nemu_capture_display.argtypes = [
                inteiro, ct.c_uint, inteiro, ct.POINTER(inteiro), ct.POINTER(inteiro), ct.c_void_p]
            self.lib.nemu_capture_display.restype = inteiro
        except (OSError, AttributeError) as exc:
            raise Parada("O componente de captura desta versão do MuMu não está disponível.") from exc
        self.handle = self.lib.nemu_connect(str(instancia.raiz), instancia.indice)
        if not self.handle:
            raise Parada("O MuMu não abriu o canal de captura. Confira se o Android terminou de iniciar.")
        try:
            self.id = self._id_atual()
            if self.id < 0:
                raise Parada("O MuMu não identificou a tela do Android.")
            self.largura, self.altura = self._captura(0, None)
            if not (240 <= self.largura < self.altura <= 8192 and self.largura * self.altura <= 16_000_000):
                raise Parada("Abra o Slayer Legend em modo retrato no MuMu.")
            self.buffer = np.empty((self.altura, self.largura, 4), dtype=np.uint8)
        except BaseException:
            self.fechar()
            raise

    def _id_atual(self):
        return self.lib.nemu_get_display_id(self.handle, b"default", 0)

    def conferir(self):
        if not self.handle or self._id_atual() != self.id:
            raise Parada("A aba do Android mudou. Volte ao Slayer Legend e confira com F6.")

    def _captura(self, tamanho, pixels):
        largura, altura = ct.c_int(), ct.c_int()
        erro = self.lib.nemu_capture_display(
            self.handle, self.id, tamanho, ct.byref(largura), ct.byref(altura), pixels)
        if erro:
            raise Parada("O MuMu interrompeu a captura. Confira a tela do Android.")
        return largura.value, altura.value

    def capturar(self):
        self.conferir()
        tamanho = self._captura(self.buffer.nbytes, self.buffer.ctypes.data)
        if tamanho != (self.largura, self.altura):
            raise Parada("A resolução do Android mudou. Use F6 para conferir.")
        return cv2.cvtColor(cv2.flip(self.buffer, 0), cv2.COLOR_RGBA2BGR)

    def fechar(self):
        if self.handle:
            self.lib.nemu_disconnect(self.handle)
            self.handle = 0


class SegundoPlano:
    """Entrada do motor que nunca usa o cursor, foco ou teclado para jogar."""

    def __init__(self, visao: Visao, parar: threading.Event, somente_ler=False):
        self.parar = parar
        self.somente_ler = somente_ler
        self._trava = threading.RLock()
        self._destino = None
        self._pressionado = False
        self._fechado = False
        self.instancia = encontrar_instancia()
        self._verificar()
        self.tela = TelaAndroid(self.instancia)
        try:
            self.pos = visao.localizar(self.tela.capturar())
            if not self.instancia.jogo_ativo():
                raise Parada("O aplicativo ativo no Android mudou.")
            self.tela.conferir()
            self._verificar()
        except Ilegivel as exc:
            self.fechar()
            raise Parada("Abra as 7 linhas de promoção no MuMu e saia da economia de energia do jogo. "
                         "Depois use F6.") from exc
        except BaseException:
            self.fechar()
            raise

    def _verificar(self):
        if self._fechado or self.parar.is_set():
            raise Parada("Interrompido por você.")
        self.instancia.verificar_processo()

    def capturar(self):
        self._verificar()
        imagem = self.tela.capturar()
        self._verificar()
        return self.pos.recortar(imagem)

    def apontar(self, ponto):
        self._verificar()
        if self.somente_ler or ponto not in PONTOS or self._pressionado:
            raise Parada("Toque fora dos controles permitidos.")
        x, y = self.pos.ponto(*ponto)
        if not (0 < x < self.tela.largura and 0 < y < self.tela.altura):
            raise Parada("O controle está fora da tela do Android.")
        self._destino = (x, y)

    def pressionar(self):
        with self._trava:
            self._verificar()
            if self.somente_ler or not self._destino or self._pressionado:
                raise Parada("Toque sem destino validado.")
            self.tela.conferir()
            self._verificar()
            self._pressionado = True
            self.instancia.toque(self.tela.id, self._destino, "DOWN")

    def soltar(self):
        with self._trava:
            if not self._pressionado:
                return
            # Mesmo se a aba mudou ou F9 foi acionado, solta na tela de origem.
            try:
                self.instancia.toque(self.tela.id, self._destino, "UP")
            except Parada:
                self.parar.set()
                self.instancia.toque(self.tela.id, self._destino, "CANCEL")
                raise
            finally:
                self._pressionado = False
                self._destino = None

    def fechar(self):
        with self._trava:
            if self._fechado:
                return
            self._fechado = True
            try:
                self.soltar()
            finally:
                self.tela.fechar()

    @staticmethod
    def agora():
        return time.monotonic()

    def esperar(self, segundos):
        self.parar.wait(segundos)
        self._verificar()
