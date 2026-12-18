"""Janela, captura de pixels e mouse de primeiro plano no Windows."""

import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path
import threading
import time

import cv2
import numpy as np

from motor import Parada
from visao import Posicao, Visao, normalizar


user = ct.WinDLL("user32", use_last_error=True)
gdi = ct.WinDLL("gdi32", use_last_error=True)
kernel = ct.WinDLL("kernel32", use_last_error=True)


def _funcao(lib, nome, retorno, *args):
    fn = getattr(lib, nome)
    fn.restype = retorno
    fn.argtypes = args
    return fn


try:
    _funcao(user, "SetProcessDpiAwarenessContext", w.BOOL, w.HANDLE)(-4)
except AttributeError:
    user.SetProcessDPIAware()


class _Cabecalho(ct.Structure):
    _fields_ = [
        ("tamanho", w.DWORD), ("largura", w.LONG), ("altura", w.LONG),
        ("planos", w.WORD), ("bits", w.WORD), ("compressao", w.DWORD),
        ("bytes", w.DWORD), ("dpi_x", w.LONG), ("dpi_y", w.LONG),
        ("cores", w.DWORD), ("importantes", w.DWORD),
    ]


_foco = _funcao(user, "GetForegroundWindow", w.HWND)
_ativar = _funcao(user, "SetForegroundWindow", w.BOOL, w.HWND)
_encontrar = _funcao(user, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
_minimizada = _funcao(user, "IsIconic", w.BOOL, w.HWND)
_visivel = _funcao(user, "IsWindowVisible", w.BOOL, w.HWND)
_mutex = _funcao(kernel, "CreateMutexW", w.HANDLE, w.LPVOID, w.BOOL, w.LPCWSTR)
_retangulo = _funcao(user, "GetWindowRect", w.BOOL, w.HWND, ct.POINTER(w.RECT))
_pid = _funcao(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, ct.POINTER(w.DWORD))
_abrir = _funcao(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
_nome = _funcao(kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD))
_fechar = _funcao(kernel, "CloseHandle", w.BOOL, w.HANDLE)
_janela = _funcao(user, "WindowFromPoint", w.HWND, w.POINT)
_raiz = _funcao(user, "GetAncestor", w.HWND, w.HWND, w.UINT)
_tecla = _funcao(user, "GetAsyncKeyState", ct.c_short, ct.c_int)
_mover = _funcao(user, "SetCursorPos", w.BOOL, ct.c_int, ct.c_int)
_cursor = _funcao(user, "GetCursorPos", w.BOOL, ct.POINTER(w.POINT))
_mouse = _funcao(user, "mouse_event", None, w.DWORD, w.DWORD, w.DWORD, w.DWORD, ct.c_size_t)
_dc_tela = _funcao(user, "GetDC", w.HDC, w.HWND)
_liberar_dc = _funcao(user, "ReleaseDC", ct.c_int, w.HWND, w.HDC)
_criar_dc = _funcao(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
_apagar_dc = _funcao(gdi, "DeleteDC", w.BOOL, w.HDC)
_bitmap = _funcao(gdi, "CreateDIBSection", w.HBITMAP, w.HDC, ct.POINTER(_Cabecalho),
                  w.UINT, ct.POINTER(ct.c_void_p), w.HANDLE, w.DWORD)
_selecionar = _funcao(gdi, "SelectObject", w.HANDLE, w.HDC, w.HANDLE)
_apagar_objeto = _funcao(gdi, "DeleteObject", w.BOOL, w.HANDLE)
_copiar = _funcao(gdi, "BitBlt", w.BOOL, w.HDC, ct.c_int, ct.c_int, ct.c_int, ct.c_int,
                  w.HDC, ct.c_int, ct.c_int, w.DWORD)
_imprimir = _funcao(user, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
_registrar = _funcao(user, "RegisterHotKey", w.BOOL, w.HWND, ct.c_int, w.UINT, w.UINT)
_remover = _funcao(user, "UnregisterHotKey", w.BOOL, w.HWND, ct.c_int)
_espiar = _funcao(user, "PeekMessageW", w.BOOL, ct.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)

EMULADORES = {
    "mumunxdevice.exe", "mumuneo.exe", "mumuplayer.exe", "nemuplayer.exe",
    "hd-player.exe", "dnplayer.exe", "ldplayer.exe", "nox.exe", "scrcpy.exe",
    "crosvm.exe", "googleplaygames.exe", "androidemulatoren.exe", "qemu-system-x86_64.exe",
}


def instancia_unica():
    # O Windows libera o identificador quando o processo termina.
    ct.set_last_error(0)
    handle = _mutex(None, False, r"Local\SlayerATQ40Assistente")
    if not handle:
        raise ct.WinError(ct.get_last_error())
    if ct.get_last_error() == 183:
        _fechar(handle)
        return False
    return True


def nome_executavel(hwnd: int) -> str:
    pid = w.DWORD()
    _pid(hwnd, ct.byref(pid))
    processo = _abrir(0x1000, False, pid.value)  # somente o nome do executável
    if not processo:
        raise Parada("Não consegui identificar a janela ativa.")
    try:
        texto = ct.create_unicode_buffer(2048)
        tamanho = w.DWORD(len(texto))
        if not _nome(processo, 0, texto, ct.byref(tamanho)):
            raise Parada("Não consegui identificar a janela ativa.")
        return Path(texto.value).name
    finally:
        _fechar(processo)


def limites(hwnd: int) -> tuple[int, int, int, int]:
    r = w.RECT()
    if not _retangulo(hwnd, ct.byref(r)):
        raise Parada("A janela do jogo não está disponível.")
    return r.left, r.top, r.right, r.bottom


def capturar_area(area: tuple[int, int, int, int], janela=None) -> np.ndarray:
    """Usa PrintWindow para diagnóstico do MuMu e pixels visíveis para qualquer clique."""
    x, y, direita, baixo = area
    largura, altura = direita - x, baixo - y
    if largura <= 0 or altura <= 0 or largura * altura > 50_000_000:
        raise Parada("Área de captura inválida. Verifique a janela do jogo.")
    tela = _dc_tela(None)
    memoria = imagem = antigo = None
    try:
        memoria = _criar_dc(tela)
        cab = _Cabecalho(ct.sizeof(_Cabecalho), largura, -altura, 1, 32)
        ptr = ct.c_void_p()
        imagem = _bitmap(tela, ct.byref(cab), 0, ct.byref(ptr), None, 0)
        if not (tela and memoria and imagem and ptr):
            raise Parada("O Windows não conseguiu preparar a captura.")
        antigo = _selecionar(memoria, imagem)
        if not antigo:
            raise Parada("Falha ao selecionar a área de captura.")
        ok = (_imprimir(janela, memoria, 2) if janela else
              _copiar(memoria, 0, 0, largura, altura, tela, x, y, 0x40CC0020))
        if not ok:
            raise Parada("Falha ao ler os pixels da janela.")
        gdi.GdiFlush()
        dados = (ct.c_ubyte * (largura * altura * 4)).from_address(ptr.value)
        return cv2.cvtColor(np.ctypeslib.as_array(dados).reshape(altura, largura, 4), cv2.COLOR_BGRA2BGR)
    finally:
        if antigo:
            _selecionar(memoria, antigo)
        if imagem:
            _apagar_objeto(imagem)
        if memoria:
            _apagar_dc(memoria)
        if tela:
            _liberar_dc(None, tela)


def _dona(x: int, y: int):
    return _raiz(_janela(w.POINT(x, y)), 2)


def mumu_visivel():
    hwnd = _encontrar(None, "Android Device")
    if not hwnd or _minimizada(hwnd) or not _visivel(hwnd):
        return None
    try:
        if nome_executavel(hwnd).lower() == "mumunxdevice.exe":
            return hwnd
    except Parada:
        return None
    return None


def ativar_pelo_assistente(hwnd_assistente):
    """Transfere o foco só se o usuário iniciou pelo próprio assistente."""
    if _foco() != _raiz(hwnd_assistente, 2):
        return False
    jogo = mumu_visivel()
    return bool(jogo and _ativar(jogo))


class Janela:
    def __init__(self, visao: Visao, parar: threading.Event, somente_ler: bool = False):
        self.parar = parar
        self.somente_ler = somente_ler
        self.diagnostico_mumu = mumu_visivel() if somente_ler else None
        self.hwnd = self.diagnostico_mumu or _foco()
        self.nome = nome_executavel(self.hwnd)
        if self.nome.lower() not in EMULADORES:
            raise Parada(f"Ative o MuMu com o painel aberto. A janela atual é {self.nome}.")
        self.limites = limites(self.hwnd)
        x, y, _, _ = self.limites
        self._destino = None
        self._pressionado = False
        self._trava = threading.RLock()
        self._verificar()
        loc = visao.localizar(capturar_area(self.limites, self.diagnostico_mumu))
        self.local = loc
        self.pos = Posicao(x + loc.x, y + loc.y, loc.escala)
        if not self.diagnostico_mumu:
            for xy in [(32, 19), (338, 19), (32, 385), (338, 385)]:
                if _dona(*self.pos.ponto(*xy)) != self.hwnd:
                    raise Parada("Deixe o painel visível e sem janelas por cima.")
        self._verificar()

    def _verificar(self):
        if self.parar.is_set() or _tecla(0x78) < 0:
            raise Parada("Interrompido por você.")
        if (not self.somente_ler and _foco() != self.hwnd) or limites(self.hwnd) != self.limites:
            raise Parada("O jogo perdeu o foco ou a janela mudou de posição.")
        if self._destino:
            x, y = self._destino
            p = w.POINT()
            if not _cursor(ct.byref(p)) or max(abs(p.x - x), abs(p.y - y)) > 3:
                raise Parada("O mouse foi movido.")
            if _dona(p.x, p.y) != self.hwnd:
                raise Parada("Outra janela está sobre o ponto do clique.")
        if not self.somente_ler and not self._pressionado and _tecla(1) < 0:
            raise Parada("Solte o botão esquerdo antes de iniciar.")

    def capturar(self):
        self._verificar()
        if self.diagnostico_mumu:
            return self.local.recortar(capturar_area(self.limites, self.diagnostico_mumu))
        return normalizar(capturar_area(self.pos.retangulo()))

    def apontar(self, ponto):
        self._verificar()
        if self.somente_ler:
            raise Parada("O diagnóstico não permite mover o mouse.")
        x, y = self.pos.ponto(*ponto)
        if _dona(x, y) != self.hwnd or not _mover(x, y):
            raise Parada("O ponto de clique não pertence ao jogo.")
        self._destino = (x, y)
        self._verificar()

    def pressionar(self):
        with self._trava:
            self._verificar()
            if self.somente_ler or not self._destino or self._pressionado:
                raise Parada("Clique sem ponto de destino validado.")
            self._pressionado = True
            _mouse(0x0002, 0, 0, 0, 0)

    def soltar(self):
        with self._trava:
            if self._pressionado:
                _mouse(0x0004, 0, 0, 0, 0)
                self._pressionado = False

    def fechar(self):
        self.soltar()

    @staticmethod
    def agora():
        return time.monotonic()

    def esperar(self, segundos):
        ate = self.agora() + segundos
        while True:
            self._verificar()
            falta = ate - self.agora()
            if falta <= 0:
                return
            self.parar.wait(min(falta, 0.012))


class Atalhos(threading.Thread):
    """Mantém as teclas fora do loop gráfico para poder parar mesmo durante a leitura."""

    def __init__(self, acao):
        super().__init__(daemon=True)
        self.acao = acao
        self.encerrar = threading.Event()

    def run(self):
        teclas = {6: 0x75, 8: 0x77, 9: 0x78}
        registradas = [n for n, tecla in teclas.items() if _registrar(None, n, 0x4000, tecla)]
        try:
            for n in teclas:
                if n not in registradas:
                    self.acao(f"indisponivel{n}")
            evento = w.MSG()
            f9_pressionado = False
            while not self.encerrar.wait(0.012):
                if 9 not in registradas:
                    pressionado = _tecla(0x78) < 0
                    if pressionado and not f9_pressionado:
                        self.acao("F9")
                    f9_pressionado = pressionado
                while _espiar(ct.byref(evento), None, 0x0312, 0x0312, 1):
                    self.acao(f"F{evento.wParam}")
        finally:
            for n in registradas:
                _remover(None, n)
