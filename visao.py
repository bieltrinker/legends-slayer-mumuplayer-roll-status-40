"""Leitura local do painel de promoção. Todas as coordenadas são da referência."""

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from metas import ATQ, OURO, MetaVisual


REFERENCIAS = Path(__file__).resolve().parent / "referencias"
CENTROS = (80, 118, 155, 192, 229, 266, 304)
POS_CADEADO = 321
ALTERAR = (143, 372)
REDEFINIR = (186, 398)
CANCELAR = (33, 395)
LARGURA, ALTURA = 369, 426


class Ilegivel(Exception):
    """A imagem atual não dá segurança suficiente para clicar."""


def carregar(caminho: Path) -> np.ndarray:
    imagem = cv2.imdecode(np.fromfile(caminho, dtype=np.uint8), cv2.IMREAD_COLOR)
    if imagem is None:
        raise ValueError(f"Não consegui abrir {caminho.name}.")
    return imagem


@dataclass(frozen=True)
class Posicao:
    x: float
    y: float
    escala: float

    def ponto(self, x: float, y: float) -> tuple[int, int]:
        return round(self.x + x * self.escala), round(self.y + y * self.escala)

    def retangulo(self) -> tuple[int, int, int, int]:
        return (*self.ponto(0, 0), *self.ponto(LARGURA, ALTURA))

    def recortar(self, imagem: np.ndarray) -> np.ndarray:
        x, y, direita, baixo = self.retangulo()
        if x >= 0 and y >= 0 and direita <= imagem.shape[1] and baixo <= imagem.shape[0]:
            return normalizar(imagem[y:baixo, x:direita])
        # Quando falta uma margem, amostre o centro de cada pixel como no resize.
        ajuste = (self.escala - 1) / 2
        matriz = np.float32([[self.escala, 0, self.x + ajuste], [0, self.escala, self.y + ajuste]])
        return cv2.warpAffine(imagem, matriz, (LARGURA, ALTURA),
                              flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def normalizar(imagem: np.ndarray) -> np.ndarray:
    if imagem.shape[:2] == (ALTURA, LARGURA):
        return imagem
    metodo = cv2.INTER_AREA if imagem.shape[1] > LARGURA else cv2.INTER_LINEAR
    return cv2.resize(imagem, (LARGURA, ALTURA), interpolation=metodo)


@dataclass(frozen=True)
class Linha:
    travada: bool
    valor: int | None
    dobro: bool
    texto: np.ndarray = field(compare=False, repr=False)
    meta_atingida: str | None
    amostra: np.ndarray | None = field(default=None, compare=False, repr=False)

    @property
    def pronta(self) -> bool:
        return self.meta_atingida is not None

    @property
    def descricao(self) -> str:
        if self.valor is None:
            return self.meta_atingida or "Outro atributo ou valor"
        return f"ATQ adicional {self.valor}%" + (" (x 2)" if self.dobro else "")

    def mesmo_texto(self, outra: "Linha") -> bool:
        if (self.valor != outra.valor or self.dobro != outra.dobro
                or self.meta_atingida != outra.meta_atingida):
            return False
        # O rodapé do aviso encobre apenas a margem inferior da última linha.
        h = min(len(self.texto), len(outra.texto))
        dif = cv2.absdiff(self.texto[:h], outra.texto[:h])
        return cv2.countNonZero(cv2.inRange(dif, 48, 255)) < 8


@dataclass(frozen=True)
class Leitura:
    pagina: int
    linhas: tuple[Linha, ...]
    pode_alterar: bool
    aviso: bool = False

    @property
    def abertas(self) -> tuple[int, ...]:
        return tuple(i for i, linha in enumerate(self.linhas) if not linha.travada)

    @property
    def prontas(self) -> tuple[int, ...]:
        return tuple(i for i, linha in enumerate(self.linhas) if linha.pronta)

    def mesma_tela(self, outra: "Leitura") -> bool:
        return (self.pagina == outra.pagina and self.abertas == outra.abertas and self.aviso == outra.aviso
                and self.pode_alterar == outra.pode_alterar
                and all(a.mesmo_texto(b) for a, b in zip(self.linhas, outra.linhas)))


def _correlacao(area: np.ndarray, modelo: np.ndarray) -> float:
    return cv2.minMaxLoc(cv2.matchTemplate(area, modelo, cv2.TM_CCOEFF_NORMED))[1]


def _cinza(imagem: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)


def _suavizar(imagem: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(imagem, (3, 3), 0.62)


def _ciano(imagem: np.ndarray) -> np.ndarray:
    b, g, r = cv2.split(imagem)
    return cv2.subtract(cv2.min(b, g), r)


def _candidatos(imagem: np.ndarray):
    # As sete faixas pretas têm o mesmo espaçamento, inclusive com cadeados
    # abertos. Os retângulos brancos mudam de largura conforme o bloqueio.
    mascara = cv2.inRange(imagem, (0, 0, 0), (21, 21, 21))
    stats = cv2.connectedComponentsWithStats(mascara, connectivity=4)[2][1:]
    faixas = []
    for x, y, w, h, area in stats.tolist():
        if w >= 216 and 8.8 < w / h < 14.8 and area > w * h * 0.48:
            faixas.append((x + w / 2, y + h / 2, w))
    for cx, cy, w in faixas:
        grupo = [(x, y, l) for x, y, l in faixas
                 if abs(x - cx) < 0.042 * w and abs(l - w) < 0.085 * w
                 and cy <= y < cy + 0.79 * w]
        if len(grupo) not in (6, 7):
            continue
        grupo.sort(key=lambda f: f[1])
        ys = np.array([y for _, y, _ in grupo])
        if len(ys) == 7 and ys[-1] - ys[-2] < w * 0.118:
            ys = ys[:-1]  # aviso de mítica sobre a borda inferior
        escala = float((ys[-1] - ys[0]) / (224 if len(ys) == 7 else 186.5))
        if not 0.78 <= escala <= 5 or abs(w / escala - 301) > 10:
            continue
        if np.max(np.abs(np.diff(ys) / escala - 37.3)) > 2.3:
            continue
        # Evita acumularem-se erros de um pixel em imagens redimensionadas.
        if abs(escala - 1) < 0.004:
            escala = 1.0
        esquerda = float(np.median([x for x, _, _ in grupo])) - 189 * escala
        centros = np.array([80, 118, 155, 192, 229.5, 266.5, 304])[:len(ys)]
        topo = float(np.median(ys - centros * escala))
        yield Posicao(esquerda, topo, escala)


class Visao:
    def __init__(self):
        # O ATQ padrão tem um leitor próprio que compara também 38%, 39% e 40%.
        self.meta: MetaVisual | None = None
        self.base = carregar(REFERENCIAS / "painel.png")
        alerta = carregar(REFERENCIAS / "mitica.png")
        # O segundo recorte começa 6 px à direita e 3 px abaixo do primeiro.
        self.aviso = cv2.copyMakeBorder(alerta, 3, 0, 6, 0, cv2.BORDER_CONSTANT)[:ALTURA, :LARGURA]
        self._padroes = {}
        for nome, origem, x1, y1, x2, y2 in (
            ("titulo", self.base, 29, 17, 207, 46),
            ("voltar", self.base, 32, 354, 76, 389),
            ("alterar", self.base, 111, 359, 183, 385),
            ("custo", self.base, 180, 359, 255, 385),
            ("x1", self.base, 158, 364, 174, 381),
            ("cinco", self.base, 222, 362, 240, 382),
            ("mensagem", self.aviso, 95, 322, 275, 357),
            ("redefinir", self.aviso, 142, 380, 229, 419),
            ("cancelar", self.aviso, 13, 376, 53, 419),
        ):
            modelo = _suavizar(_cinza(origem[y1:y2, x1:x2]))
            self._padroes[nome] = (x1, y1, x2, y2, modelo)
        self._cadeado = _suavizar(_cinza(self.base[69:91, 312:331]))
        self._icones = [_suavizar(self.base[y-10:y+11, 42:65]) for y in CENTROS]
        # Há duas posições horizontais do número. Com (x 2), o texto inteiro
        # desloca-se 15 px para a esquerda. Isolamos nome e dígitos para não
        # aceitar um 39% parecido, nem um 40% pertencente a outro atributo.
        self._nomes = []
        self._numeros = {38: [], 39: [], 40: []}
        ciano = _suavizar(_ciano(self.base))
        for i, (y, valor) in enumerate(zip(CENTROS, (40, 38, 40, 39, 39, 38, 39))):
            x = 126 if i in (0, 1, 3, 4) else 141
            self._nomes.append(ciano[y-6:y+8, x-1:x+75])
            self._numeros[valor].append(ciano[y-6:y+8, x+77:x+92])
        self._porcento = [ciano[74:88, 218:228], ciano[149:163, 233:243]]
        self._dobro = ciano[74:88, 230:259]

    def meta_ouro(self) -> MetaVisual:
        linhas = self.ler(self.aviso).linhas
        return MetaVisual.criar(OURO, [linhas[0].texto, linhas[5].texto])

    @property
    def nome_meta(self) -> str:
        return self.meta.nome if self.meta else ATQ

    def _confere(self, cinza: np.ndarray, nome: str, limiar: float, margem: int = 4) -> bool:
        x1, y1, x2, y2, padrao = self._padroes[nome]
        area = cinza[y1-margem:y2+margem, x1-margem:x2+margem]
        return _correlacao(area, padrao) >= limiar

    def localizar(self, imagem: np.ndarray) -> Posicao:
        encontrados = []
        for pos in _candidatos(imagem):
            painel = pos.recortar(imagem)
            cinza = _suavizar(_cinza(painel))
            if self._confere(cinza, "titulo", 0.58) and (
                    self._confere(cinza, "voltar", 0.72) or self.aviso_mitico(painel)):
                encontrados.append(pos)
        if not encontrados:
            raise Ilegivel("Abra as 7 linhas de promoção, feche avisos e deixe a janela visível. "
                           "Se necessário, aumente o tamanho do jogo.")
        if len(encontrados) > 1:
            raise Ilegivel("Há dois painéis visíveis. Deixe só um na janela.")
        return encontrados[0]

    @staticmethod
    def _pagina(cinza: np.ndarray) -> int:
        ativo = [i for i, x in enumerate((278, 302, 325), start=1)
                 if cv2.countNonZero(cv2.inRange(cinza[18:42, x-11:x+11], 118, 255)) > 90]
        if len(ativo) != 1:
            raise Ilegivel("Não consegui identificar a aba de promoção.")
        return ativo[0]

    def _travada(self, cinza: np.ndarray, i: int, parcial: bool) -> bool:
        y = CENTROS[i]
        fim = 310 if parcial else y+14
        simbolo = cinza[y-13:fim, 308:335]
        claro = cv2.countNonZero(cv2.inRange(simbolo, 100, 255))
        bordas = [cinza[y-18:y-10, 68:306]]
        if not parcial:
            bordas.append(cinza[y+10:y+19, 68:306])
        brancos = [np.mean(np.max(b, axis=0)) for b in bordas]
        if claro < 10 and max(brancos) < 62:
            return False
        icone = self._cadeado[:15] if parcial else self._cadeado
        if (60 if parcial else 85) < claro < 250 and min(brancos) > 92 and _correlacao(simbolo, icone) > 0.70:
            return True
        raise Ilegivel(f"Cadeado ou borda da linha {i+1} não está claro.")

    def _valor(self, faixa: np.ndarray, i: int) -> tuple[int | None, bool]:
        tinta = _ciano(faixa)
        if len(tinta) < 22:
            # Os glifos ficam acima do diálogo. Repõe só a margem vazia da máscara.
            tinta = cv2.copyMakeBorder(tinta, 0, 22-len(tinta), 0, 0, cv2.BORDER_CONSTANT)
        mascara = cv2.inRange(tinta, 85, 255)
        if cv2.countNonZero(mascara) < 180:
            return None, False
        x0, _, largura, _ = cv2.boundingRect(mascara)
        if not (92 <= largura <= 110 or 122 <= largura <= 140):
            return None, False
        dobro = largura >= 122
        x = x0 + round((largura - (131 if dobro else 101)) / 2)
        if abs(x + 71 - (126 if dobro else 141)) > 6:
            return None, False
        tinta = _suavizar(tinta)
        atq = max(_correlacao(tinta[:, x-3:x+25], m[:, 1:23]) for m in self._nomes)
        if atq < 0.56:
            return None, False
        nome = max(_correlacao(tinta[:, x-4:x+78], m) for m in self._nomes)
        if nome < 0.53:
            return None, False
        area = tinta[:, x+74:x+95]
        pontos = {n: max(_correlacao(area, m) for m in modelos)
                  for n, modelos in self._numeros.items()}
        concorrente = max(pontos[38], pontos[39])
        # "adicional" também aparece em outros atributos. Confere ATQ, 4 e 0
        # separadamente para um trecho bem parecido não compensar outro errado.
        quatro, tres = 0.0, 0.0
        if pontos[40] > 0.65:
            quatro = max(_correlacao(area[:, :14], m[:, :8]) for m in self._numeros[40])
            tres = max(_correlacao(area[:, :14], m[:, :8])
                       for n in (38, 39) for m in self._numeros[n])
            if tres > quatro + 0.085:
                pontos[40] = 0.0
        if pontos[40] >= 0.78 and pontos[40] > concorrente + 0.065:
            zero = max(_correlacao(area[:, 8:], m[:, 8:]) for m in self._numeros[40])
            outro_final = max(_correlacao(area[:, 8:], m[:, 8:])
                              for n in (38, 39) for m in self._numeros[n])
            porcento = max(_correlacao(tinta[:, x+89:x+105], m) for m in self._porcento)
            sufixo_ok = not dobro or _correlacao(tinta[:, x+101:x+136], self._dobro) > 0.56
            if (atq >= 0.70 and nome >= 0.68 and porcento > 0.62 and sufixo_ok
                    and quatro > max(0.73, tres + 0.04) and zero > max(0.80, outro_final - 0.01)):
                return 40, dobro
            raise Ilegivel(f"Possível ATQ 40% na linha {i+1}. Confira a imagem.")
        if pontos[40] > 0.65 and pontos[40] + 0.045 > concorrente:
            raise Ilegivel(f"Não consegui descartar 40% na linha {i+1}.")
        melhor = 38 if pontos[38] > pontos[39] else 39
        if atq >= 0.70 and nome >= 0.68 and concorrente >= 0.82 and abs(pontos[38] - pontos[39]) > 0.03:
            return melhor, dobro
        return None, False

    def ler(self, imagem: np.ndarray) -> Leitura:
        cinza = _suavizar(_cinza(imagem))
        aviso = False
        if not (self._confere(cinza, "titulo", 0.58) and self._confere(cinza, "voltar", 0.72)):
            if not self.aviso_mitico(imagem):
                raise Ilegivel("O painel mudou, foi coberto ou há um aviso desconhecido.")
            aviso = True
            # A camada escura do diálogo deixa 80,8% da luminosidade do jogo.
            imagem = cv2.convertScaleAbs(imagem, alpha=1/0.808)
            cinza = _suavizar(_cinza(imagem))
        pagina = self._pagina(cinza)
        linhas = []
        for i, y in enumerate(CENTROS):
            parcial = aviso and i == 6
            fim = 311 if parcial else y+14
            icone = _suavizar(imagem[y-13:fim, 40:69])
            referencia = self._icones[i][:15] if parcial else self._icones[i]
            if _correlacao(icone, referencia) < 0.46:
                raise Ilegivel(f"Ícone da linha {i+1} encoberto ou fora do lugar.")
            travada = self._travada(cinza, i, parcial)
            faixa = imagem[y-10:min(y+12, fim), 71:307]
            if parcial and np.median(faixa[-1]) > 32:
                faixa = faixa[:-1]  # borda do aviso suavizada pelo redimensionamento
            b, g, r = cv2.split(faixa)
            texto = cv2.max(cv2.max(b, g), r)
            pixels = cv2.inRange(texto, 82, 255)
            x, _, w, h = cv2.boundingRect(pixels)
            if (not 75 < cv2.countNonZero(pixels) < 1900 or not 32 < w < 236
                    or not 6 <= h <= 19 or abs(x + w / 2 - 120) > 10
                    or np.median(texto) > 34):
                raise Ilegivel(f"Texto da linha {i+1} encoberto ou em transição.")
            if self.meta is None:
                valor, dobro = self._valor(faixa, i)
                atingida = ATQ if valor == 40 else None
            else:
                valor, dobro = None, False
                confere = self.meta.conferir(texto)
                if confere is None:
                    raise Ilegivel(f"Possível meta na linha {i+1}. Confira o valor e o exemplo cadastrado.")
                atingida = self.meta.nome if confere else None
            # Para os outros atributos, a janela mostra a própria inscrição do jogo.
            amostra = None if valor is not None else faixa[:, max(0, x-1):x+w+1].copy()
            linhas.append(Linha(travada, valor, dobro, texto, atingida, amostra))
        disponivel = (not aviso and self._confere(cinza, "alterar", 0.69)
                      and self._confere(cinza, "custo", 0.68)
                      and self._confere(cinza, "x1", 0.72, 3)
                      and self._confere(cinza, "cinco", 0.74, 3)
                      and self._laranja(imagem[354:389, 111:262]))
        return Leitura(pagina, tuple(linhas), disponivel, aviso)

    @staticmethod
    def _laranja(area: np.ndarray) -> bool:
        return cv2.countNonZero(cv2.inRange(area, (0, 85, 172), (85, 198, 255))) > area.size / 3 * 0.35

    def aviso_mitico(self, imagem: np.ndarray) -> bool:
        if not self._laranja(imagem[384:414, 146:226]):
            return False
        cinza = _suavizar(_cinza(imagem))
        return (self._confere(cinza, "titulo", 0.58)
                and self._confere(cinza, "mensagem", 0.65)
                and self._confere(cinza, "redefinir", 0.74)
                and self._confere(cinza, "cancelar", 0.76))

    def mesmo_fundo(self, antes: np.ndarray, alerta: np.ndarray) -> bool:
        """A confirmação escurece o painel. Verifica a aba e as 7 faixas visíveis."""
        if not self.aviso_mitico(alerta):
            return False
        origem, atual = _cinza(antes), _cinza(alerta)
        if self._pagina(origem) != self._pagina(atual):
            return False
        for y in CENTROS:
            fatia = np.s_[y-10:min(y+11, 311), 68:336]
            # O aviso da referência aplica um filtro escuro de ~20%.
            a = origem[fatia].astype(np.float32)
            b = atual[fatia].astype(np.float32)
            fator = float(np.sum(a*b) / max(1, np.sum(a*a)))
            if not 0.56 <= fator <= 1.05 or np.count_nonzero(np.abs(b - fator*a) > 38) >= 8:
                return False
        return True
