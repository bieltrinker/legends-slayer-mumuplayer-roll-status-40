"""Metas por exemplo visual. Cada PNG local guarda só a faixa de texto de uma linha."""

from dataclasses import dataclass
import hashlib
from pathlib import Path

import cv2
import numpy as np


ATQ = "ATQ adicional 40%"
OURO = "Ouro de monstros 40%"
PASTA = Path(__file__).resolve().parent / "minhas-metas"


def _preparar(texto: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    # A última linha pode ter a margem inferior coberta pelo aviso de mítica.
    if texto.ndim != 2 or texto.shape[1] != 236 or not 16 <= len(texto) <= 22:
        raise ValueError("O exemplo precisa ser uma linha salva pelo assistente.")
    borda = cv2.copyMakeBorder(texto, 4, 26 - len(texto), 6, 6, cv2.BORDER_CONSTANT, value=11)
    x, y, w, h = cv2.boundingRect(cv2.inRange(borda, 82, 255))
    if not (32 < w < 236 and 6 <= h <= 19 and abs(x + w / 2 - 126) <= 10):
        raise ValueError("Não encontrei um atributo legível no exemplo.")
    return cv2.GaussianBlur(borda, (5, 5), 0.8), (x, y - 1, w, h + 2)


def _pico(pontos: np.ndarray, i: int) -> float:
    """Refina o alinhamento das letras entre dois pixels após ajustar a escala."""
    if i == 0 or i == len(pontos) - 1:
        return float(i)
    curva = 2 * pontos[i] - pontos[i - 1] - pontos[i + 1]
    return i + float((pontos[i + 1] - pontos[i - 1]) / max(2 * curva, 1e-6))


@dataclass(frozen=True)
class MetaVisual:
    nome: str
    modelos: tuple[np.ndarray, ...]

    @classmethod
    def criar(cls, nome: str, exemplos):
        modelos = []
        for texto in exemplos:
            faixa, (x, y, w, h) = _preparar(texto)
            modelos.append(faixa[y:y+h, x:x+w].copy())
        if not modelos:
            raise ValueError("Escolha pelo menos uma linha para a meta.")
        return cls(nome, tuple(modelos))

    def conferir(self, texto: np.ndarray) -> bool | None:
        """True para um exemplo reconhecido, None quando é preciso parar e conferir."""
        faixa, (x, _, largura, _) = _preparar(texto)
        duvida = False
        for modelo in self.modelos:
            h, w = modelo.shape
            if abs(w - largura) > 3:
                continue
            area = faixa[:, x-4:x+w+4]
            pontos = cv2.matchTemplate(area, modelo, cv2.TM_CCOEFF_NORMED)
            _, nota, _, (dx, dy) = cv2.minMaxLoc(pontos)
            if nota < 0.85:
                continue
            centro = (_pico(pontos[dy], dx) + (w-1)/2, _pico(pontos[:, dx], dy) + (h-1)/2)
            alinhada = cv2.getRectSubPix(area, (w, h), centro)
            # Um único dígito diferente pode passar na correlação da frase toda.
            # Confira também a região de 4 x 4 pixels com a maior diferença.
            erro = alinhada.astype(np.float32) - modelo
            pior = cv2.blur(erro * erro, (4, 4)).max()
            if nota >= 0.90 and pior <= 47**2:
                return True
            if pior <= 58**2:
                duvida = True
        return None if duvida else False


def _validar_nome(nome: str):
    if (not 1 <= len(nome) <= 32 or not nome[0].isalnum() or nome != nome.strip()
            or any(not (c.isalnum() or c in " -_+()%.,") for c in nome) or nome.endswith(".")):
        raise ValueError("Use até 32 caracteres, começando por uma letra ou número, como Esquiva 27.")
    if nome.casefold() in (ATQ.casefold(), OURO.casefold()):
        raise ValueError("Essa meta já vem com o programa. Escolha outro nome.")


def salvar_exemplo(nome: str, texto: np.ndarray, pasta: Path = PASTA):
    _validar_nome(nome)
    _preparar(texto)
    destino = pasta / nome
    destino.mkdir(parents=True, exist_ok=True)
    chave = hashlib.sha256(texto.tobytes()).hexdigest()[:16]
    arquivo = destino / f"{chave}.png"
    if not arquivo.exists():
        arquivo.write_bytes(cv2.imencode(".png", texto)[1].tobytes())


def metas_locais(pasta: Path = PASTA) -> dict[str, MetaVisual]:
    metas = {}
    for diretorio in sorted(pasta.glob("*/")):
        arquivos = sorted(diretorio.glob("*.png"))
        if not arquivos:
            continue
        _validar_nome(diretorio.name)
        exemplos = []
        for arquivo in arquivos:
            try:
                imagem = cv2.imdecode(np.fromfile(arquivo, np.uint8), cv2.IMREAD_GRAYSCALE)
                if imagem is None:
                    raise ValueError
                _preparar(imagem)
            except (cv2.error, ValueError, OSError) as exc:
                raise ValueError(f"Exemplo inválido. Verifique {arquivo.relative_to(pasta.parent)}.") from exc
            exemplos.append(imagem)
        metas[diretorio.name] = MetaVisual.criar(diretorio.name, exemplos)
    return metas
