"""Painel de controle do assistente de promoção para Windows."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import cv2

from metas import ATQ, OURO, metas_locais, salvar_exemplo
from motor import Motor, Opcoes, Parada, Progresso
from mumu import SegundoPlano
from visao import Ilegivel, Visao
from win_jogo import Atalhos, Janela, ativar_pelo_assistente, instancia_unica, mumu_visivel


FUNDO = "#10151d"
PAINEL = "#1a2330"
ALTERNADO = "#171f2b"
TEXTO = "#f1f5f9"
CINZA = "#a5b4c8"
VERDE = "#69e6b0"
CIANO = "#63dcff"
LARANJA = "#ffcb81"
VERMELHO = "#ff9b9b"
LOG = logging.getLogger("atq")


class Assistente:
    def __init__(self, raiz: tk.Tk, visao: Visao, atalhos=True):
        self.raiz = raiz
        self.visao = visao
        self.raiz.title("Promoção  •  Slayer Legend")
        self.raiz.configure(bg=FUNDO)
        self.raiz.resizable(False, False)
        self.fila = queue.SimpleQueue()
        self.parar = threading.Event()
        self.entrada = None
        self.ocupado = False
        self.fechando = False
        self.tarefa = None
        self.teclas = None
        self.sem_atalho = []
        self.metas = {ATQ: None, OURO: visao.meta_ouro(), **metas_locais()}
        self.leitura_exemplo = None
        self.mouse_livre = tk.BooleanVar(value=True)
        self.segurar = tk.BooleanVar(value=True)
        self.confirmar = tk.BooleanVar(value=True)
        self.limite = tk.StringVar(value="500")
        self.intervalo = tk.StringVar(value="300")
        self._montar()
        self.raiz.update_idletasks()
        self.hwnd = self.raiz.winfo_id()
        self.raiz.geometry("+24+34")
        self.raiz.protocol("WM_DELETE_WINDOW", self._fechar)
        self.raiz.after(40, self._eventos)
        if atalhos:
            self.teclas = Atalhos(self._atalho)
            self.teclas.start()
            self.raiz.after(160, lambda: self._iniciar(True, False))

    @staticmethod
    def _texto(pai, texto, tamanho=14, cor=TEXTO, forte=False, **opcoes):
        return tk.Label(pai, text=texto, font=("Segoe UI", -tamanho, "bold" if forte else "normal"),
                        bg=pai["bg"], fg=cor, bd=0, padx=0, pady=0, anchor="w", **opcoes)

    @staticmethod
    def _botao(pai, texto, cor, fundo, comando):
        return tk.Button(pai, text=texto, command=comando, cursor="hand2", bg=fundo,
                         fg=cor, activebackground="#ccf4fb", activeforeground="#10151d",
                         disabledforeground="#7c8a9e", font=("Segoe UI", -14, "bold"),
                         relief="flat", bd=0, pady=9, highlightthickness=0)

    def _montar(self):
        corpo = tk.Frame(self.raiz, bg=FUNDO, padx=19, pady=16)
        corpo.pack(fill="both", expand=True)
        cab = tk.Frame(corpo, bg=FUNDO)
        cab.pack(fill="x")
        self.total = self._texto(cab, "— / 7", 18, VERDE, True)
        self.total.pack(side="right", padx=(10, 0))
        self._texto(cab, "Meta", 14, CIANO, True).pack(side="left", padx=(0, 9))
        self.seletor = tk.Menubutton(cab, text=f"{self.visao.nome_meta}  ▾", anchor="w",
                                     bg="#223044", fg=TEXTO, activebackground="#2a3749",
                                     activeforeground=CIANO, disabledforeground=CINZA,
                                     font=("Segoe UI", -18, "bold"), cursor="hand2", bd=0, padx=9, pady=5)
        self.seletor.pack(side="left", fill="x", expand=True)
        self.menu = tk.Menu(self.seletor, tearoff=False, font=("Segoe UI", -15))
        self.seletor.configure(menu=self.menu)
        self._atualizar_metas()
        info = tk.Frame(corpo, bg=FUNDO)
        info.pack(fill="x", pady=(4, 8))
        self.contador = self._texto(info, "Vale com ou sem (x 2)", 13, CINZA)
        self.contador.pack(side="left")
        self.cadastrar = self._botao(info, "+ Cadastrar meta", CIANO, FUNDO, self._cadastrar)
        self.cadastrar.configure(pady=1, font=("Segoe UI", -13, "bold"))
        self.cadastrar.pack(side="right")

        self.linhas = []
        for i in range(7):
            fila = tk.Frame(corpo, bg=PAINEL if i % 2 == 0 else ALTERNADO, padx=11, pady=5)
            fila.pack(fill="x")
            numero = self._texto(fila, str(i+1), 14, CINZA, True, width=3)
            numero.pack(side="left")
            rotulo = self._texto(fila, "Aguardando leitura", 14, CINZA)
            rotulo.pack(side="left")
            estado = self._texto(fila, "—", 13, CINZA, True)
            estado.pack(side="right")
            self.linhas.append((numero, rotulo, estado))

        opcoes = tk.Frame(corpo, bg=FUNDO)
        opcoes.pack(fill="x", pady=(13, 3))
        self.campos = [self.seletor, self.cadastrar]
        for texto, var in (("Limite (0 = até 7/7)", self.limite), ("Pausa (ms)", self.intervalo)):
            self._texto(opcoes, texto, 13, CINZA).pack(side="left", padx=(0, 6))
            campo = tk.Entry(opcoes, textvariable=var, width=7, fg=TEXTO, bg=PAINEL,
                             insertbackground=CIANO, relief="flat", justify="center",
                             disabledbackground=PAINEL, disabledforeground=CINZA,
                             font=("Segoe UI", -14, "bold"))
            campo.pack(side="left", ipady=4, padx=(0, 14))
            self.campos.append(campo)
        for texto, variavel in (("Mouse livre · MuMu em segundo plano", self.mouse_livre),
                                ("Segurar o botão em vez de dar um toque por vez", self.segurar),
                                ("Confirmar “Redefinir” no aviso de mítica", self.confirmar)):
            campo = tk.Checkbutton(corpo, text=texto, variable=variavel, bg=FUNDO, fg=TEXTO,
                                   selectcolor=PAINEL, activebackground=FUNDO, activeforeground=CIANO,
                                   cursor="hand2", font=("Segoe UI", -14), bd=0, highlightthickness=0,
                                   command=self._configurar, disabledforeground=CINZA)
            if variavel is self.mouse_livre:
                campo.configure(fg=CIANO, font=("Segoe UI", -14, "bold"))
            campo.pack(anchor="w", pady=3)
            self.campos.append(campo)
        self.aviso = self._texto(corpo, "", 13, LARANJA, wraplength=386, justify="left", height=2)
        self.aviso.pack(fill="x", pady=(3, 6))
        self._aviso()
        estado = tk.Frame(corpo, bg=PAINEL, padx=10, pady=6)
        estado.pack(fill="x", pady=(2, 12))
        self.status = self._texto(estado, "Abra a promoção no MuMu. F6 lê, F8 inicia e F9 para. "
                                  "Você pode minimizar o emulador.", 14, CIANO,
                                  height=3, justify="left", wraplength=360)
        self.status.pack(fill="x")
        controles = tk.Frame(corpo, bg=FUNDO, width=386, height=41)
        controles.pack(fill="x")
        controles.pack_propagate(False)
        self.ler = self._botao(controles, "Ler  F6", TEXTO, "#2a3749",
                               lambda: self._iniciar(True, not self.mouse_livre.get() and not mumu_visivel()))
        self.iniciar = self._botao(controles, "Iniciar  F8", FUNDO, VERDE, lambda: self._iniciar(False, True))
        self.cancelar = self._botao(controles, "Parar  F9", VERMELHO, "#412932", self._interromper)
        self.ler.pack(side="left", expand=True, fill="both")
        self.iniciar.pack(side="left", expand=True, fill="both", padx=8)
        self.cancelar.pack(side="left", expand=True, fill="both")

    def _aviso(self):
        texto = ("Segurar pode passar da meta. Limite estimado. " if self.segurar.get() else "")
        if self.visao.meta is None:
            texto += "Valores fora da meta podem ser destravados e trocados."
        else:
            texto += "Até ATQ 40% travado pode ser trocado com esta meta."
        self.aviso.configure(text=texto)

    def _atualizar_metas(self):
        self.menu.delete(0, "end")
        for nome in self.metas:
            self.menu.add_command(label=nome, command=lambda n=nome: self._selecionar_meta(n))

    def _selecionar_meta(self, nome):
        if self.ocupado or self.fechando:
            return
        self.visao.meta = self.metas[nome]
        self.seletor.configure(text=f"{nome}  ▾")
        self.total.configure(text="— / 7")
        dica = "Vale com ou sem (x 2)" if nome in (ATQ, OURO) else "Só os exemplos cadastrados"
        self.contador.configure(text=dica)
        for numero, rotulo, estado in self.linhas:
            numero.configure(fg=CINZA)
            rotulo.configure(image="", text="Aguardando leitura", fg=CINZA)
            rotulo.amostra = None
            estado.configure(text="—", fg=CINZA)
        self._aviso()
        self._iniciar(True, not self.mouse_livre.get() and not mumu_visivel())

    def _cadastrar(self):
        if self.ocupado or self.fechando:
            return
        if self.leitura_exemplo is None:
            self.status.configure(text="Use F6 com o atributo desejado visível. Depois clique em Cadastrar meta.",
                                  fg=LARANJA)
            return
        linhas = self.leitura_exemplo.linhas
        self._bloquear(True)
        janela = tk.Toplevel(self.raiz, bg=FUNDO, padx=16, pady=14)
        janela.title("Cadastrar meta")
        janela.resizable(False, False)
        janela.transient(self.raiz)
        self._texto(janela, "Escolha a linha da última leitura", 17, TEXTO, True).pack(anchor="w", pady=(0, 8))
        indice = tk.IntVar(value=-1)
        for i, linha in enumerate(linhas):
            fila = tk.Frame(janela, bg=PAINEL if i % 2 == 0 else ALTERNADO, padx=6)
            fila.pack(fill="x")
            escolha = tk.Radiobutton(fila, text=str(i+1), variable=indice, value=i, cursor="hand2",
                                     bg=fila["bg"], fg=TEXTO, activebackground=PAINEL, activeforeground=CIANO,
                                     selectcolor=FUNDO, font=("Segoe UI", -14, "bold"), pady=4)
            escolha.pack(side="left", padx=(0, 9))
            rotulo = self._texto(fila, "", 14, TEXTO, cursor="hand2")
            self._mostrar_atributo(rotulo, linha)
            rotulo.pack(side="left", fill="x", expand=True)
            rotulo.bind("<Button-1>", lambda _, n=i: indice.set(n))
        self._texto(janela, "Nome da meta", 14, TEXTO, True).pack(anchor="w", pady=(12, 4))
        locais = [nome for nome in self.metas if nome not in (ATQ, OURO)]
        nome = ttk.Combobox(janela, values=locais, font=("Segoe UI", -15))
        nome.pack(fill="x")
        self._texto(janela, "Use o mesmo nome para adicionar outra variação, como (x 2). "
                    "Cada exemplo salvo passa a valer como meta.", 13, LARANJA, wraplength=346,
                    justify="left").pack(anchor="w", pady=9)

        salvo = None

        def salvar():
            nonlocal salvo
            if indice.get() < 0:
                messagebox.showwarning("Escolha uma linha", "Marque a linha com o valor desejado.", parent=janela)
                return
            destino = nome.get().strip()
            destino = next((n for n in locais if n.casefold() == destino.casefold()), destino)
            try:
                salvar_exemplo(destino, linhas[indice.get()].texto)
                self.metas.update(metas_locais())
                self._atualizar_metas()
            except (ValueError, OSError, cv2.error) as exc:
                messagebox.showerror("Não consegui cadastrar a meta", str(exc), parent=janela)
                return
            salvo = destino
            janela.destroy()

        self._botao(janela, "Salvar exemplo e reler", FUNDO, VERDE, salvar).pack(fill="x")
        janela.bind("<Escape>", lambda _: janela.destroy())
        janela.grab_set()
        self.raiz.wait_window(janela)
        if not self.fechando:
            self._bloquear(False)
            if salvo:
                self._selecionar_meta(salvo)

    def _configurar(self):
        self._aviso()
        if self.mouse_livre.get():
            texto = "Mouse livre. Deixe o Slayer Legend na aba ativa do MuMu. Pode minimizar a janela. F9 para."
        else:
            texto = "O modo manual usa o cursor. Deixe o jogo visível e em foco. Mover o mouse ou usar F9 interrompe."
        self.status.configure(text=texto, fg=CIANO if self.mouse_livre.get() else LARANJA)

    def _atalho(self, tecla):
        if tecla == "F9":
            self._interromper()
            self.fila.put(("parar", None))
        else:
            self.fila.put(("tecla", tecla))

    def _interromper(self):
        self.parar.set()
        entrada = self.entrada
        if entrada is not None:
            try:
                entrada.soltar()
            except Parada as exc:
                self.fila.put(("erro", str(exc)))

    def _fechar(self):
        self.fechando = True
        self._interromper()
        if self.teclas:
            self.teclas.encerrar.set()
        if self.tarefa and self.tarefa.is_alive():
            self.raiz.after(30, self._fechar)
            return
        self.raiz.destroy()

    @staticmethod
    def _mostrar_atributo(rotulo, linha):
        if linha.amostra is None or not linha.amostra.size:
            rotulo.configure(image="", text=linha.descricao, fg=VERDE if linha.pronta else TEXTO)
            rotulo.amostra = None
            return
        # Mostra a inscrição sem tentar adivinhar qual é o atributo por OCR.
        amostra = linha.amostra
        x, y, w, h = cv2.boundingRect(cv2.inRange(amostra.max(axis=2), 72, 255))
        if not w or not h:
            rotulo.configure(image="", text=linha.descricao, fg=TEXTO)
            rotulo.amostra = None
            return
        escala = min(1.45, 246/w, 17/h)
        letras = cv2.resize(amostra[y:y+h, x:x+w], (round(w*escala), round(h*escala)),
                            interpolation=cv2.INTER_CUBIC)
        rgba = cv2.cvtColor(letras, cv2.COLOR_BGR2BGRA)
        rgba[:, :, 3] = cv2.convertScaleAbs(cv2.subtract(letras.max(axis=2), 22), alpha=2)
        foto = tk.PhotoImage(master=rotulo, data=cv2.imencode(".png", rgba)[1].tobytes())
        rotulo.configure(text="", image=foto)
        rotulo.amostra = foto

    def _exibir(self, evento: Progresso):
        leitura = evento.leitura
        self.total.configure(text=f"{len(leitura.prontas)} / 7")
        aproxima = "≈ " if self.segurar.get() else ""
        self.contador.configure(text=f"Aba {leitura.pagina}   •   {aproxima}{evento.tentativas} tentativas")
        for i, l in enumerate(leitura.linhas):
            numero, rotulo, estado = self.linhas[i]
            numero.configure(fg=VERDE if l.pronta else CIANO if evento.linha == i else CINZA)
            self._mostrar_atributo(rotulo, l)
            cadeado = "Travada" if l.travada else "Aberta"
            estado.configure(text=f"✓ {cadeado}" if l.pronta else cadeado,
                             fg=VERDE if l.pronta else CINZA if l.travada else LARANJA)
        self.status.configure(text=evento.mensagem, fg=VERDE if len(leitura.prontas) == 7 else CIANO)

    def _bloquear(self, rodando):
        self.ocupado = rodando
        for campo in [*self.campos, self.ler, self.iniciar]:
            campo.configure(state="disabled" if rodando else "normal")
        self.iniciar.configure(bg=PAINEL if rodando else VERDE)

    def _iniciar(self, ler, contagem):
        if self.ocupado or self.fechando:
            return
        try:
            opcoes = Opcoes() if ler else Opcoes(
                limite=int(self.limite.get()), segurar=self.segurar.get(),
                confirmar_mitica=self.confirmar.get(), intervalo_ms=int(self.intervalo.get()))
        except ValueError:
            self.status.configure(text="Limite de 0 a 1.000.000 e pausa de 180 a 5000 ms. Use números inteiros.",
                                  fg=VERMELHO)
            return
        self.parar.clear()
        self.leitura_exemplo = None
        self._bloquear(True)
        self.status.configure(text="Localizando o painel…", fg=CIANO)
        self.tarefa = threading.Thread(target=self._trabalho, args=(ler, contagem, opcoes, self.mouse_livre.get()),
                                       daemon=True)
        self.tarefa.start()

    def _trabalho(self, ler, contagem, opcoes, mouse_livre):
        def informar(evento):
            self.fila.put(("progresso", evento))
        motor = None
        try:
            if contagem:
                for segundos in (3, 2, 1):
                    instrucao = "Mouse livre. F9 cancela." if mouse_livre else "Ative o MuMu."
                    self.fila.put(("aviso", f"{instrucao} {'Leitura' if ler else 'Início'} em {segundos} s…"))
                    if self.parar.wait(1):
                        raise Parada("Interrompido por você.")
            if self.parar.is_set():
                raise Parada("Interrompido por você.")
            if mouse_livre:
                self.entrada = SegundoPlano(self.visao, self.parar, somente_ler=ler)
            else:
                if not ler and ativar_pelo_assistente(self.hwnd) and self.parar.wait(0.28):
                    raise Parada("Interrompido por você.")
                self.entrada = Janela(self.visao, self.parar, somente_ler=ler)
            motor = Motor(self.entrada, self.visao, opcoes, informar)
            if ler:
                q = motor.ler_estavel()
                msg = "Leitura concluída sem cliques. Confira as linhas. F8 inicia com o MuMu em foco."
                if mouse_livre:
                    msg = "Leitura sem cliques. Confira as marcas ✓ e os cadeados. Com o mouse livre, pode minimizar o MuMu."
                if q.leitura.aviso:
                    msg = "Aviso de mítica aberto. A confirmação automática usa X na meta e Redefinir nos outros valores."
                elif len(q.leitura.abertas) == 1 and not q.leitura.pode_alterar:
                    msg = "Linhas lidas. Não reconheci o botão Alterar x1 com custo de 5 cubos."
                fim = Progresso(msg, q.leitura, 0)
                self.fila.put(("exemplo", q.leitura))
            else:
                fim = motor.executar()
            informar(fim)
            LOG.info("%s | %s | %d tentativas | %d/7", "MuMu" if mouse_livre else "Cursor",
                     fim.mensagem, fim.tentativas, len(fim.leitura.prontas))
        except (Parada, Ilegivel) as exc:
            n = motor.tentativas if motor else 0
            LOG.info("Parada após %d tentativas. %s", n, exc)
            self.fila.put(("erro", str(exc)))
            if motor and not ler:
                self.fila.put(("tentativas", n))
        except Exception:
            LOG.exception("Falha inesperada")
            self.fila.put(("erro", "Falha inesperada. Consulte o arquivo assistente.log."))
        finally:
            try:
                if self.entrada:
                    self.entrada.fechar()
            except Exception:
                LOG.exception("Não foi possível encerrar a entrada")
                self.fila.put(("erro", "Confira se o toque foi solto no jogo antes de continuar."))
            finally:
                self.entrada = None
                self.fila.put(("fim", None))

    def _eventos(self):
        while not self.fila.empty():
            tipo, dado = self.fila.get()
            if tipo == "tecla":
                if dado in ("F6", "F8"):
                    self._iniciar(dado == "F6", False)
                elif dado.startswith("indisponivel"):
                    self.sem_atalho.append("F" + dado.removeprefix("indisponivel"))
                    teclas = ", ".join(self.sem_atalho)
                    self.status.configure(text=f"Atalho em uso por outro programa ({teclas}). "
                                          "Use os botões abaixo.", fg=LARANJA)
            elif tipo == "progresso":
                self._exibir(dado)
            elif tipo == "exemplo":
                self.leitura_exemplo = dado
            elif tipo == "parar":
                self._interromper()
            elif tipo == "tentativas":
                self.contador.configure(text=f"Parado   •   {'≈ ' if self.segurar.get() else ''}{dado} tentativas")
            elif tipo in ("erro", "aviso"):
                self.status.configure(text=dado, fg=VERMELHO if tipo == "erro" else CIANO)
            elif tipo == "fim":
                self.tarefa = None
                self._bloquear(False)
        if not self.fechando:
            self.raiz.after(40, self._eventos)


def main():
    cv2.setNumThreads(1)
    raiz = tk.Tk()
    try:
        if not instancia_unica():
            raiz.withdraw()
            messagebox.showinfo("Slayer Legend", "O assistente já está aberto. Confira a barra de tarefas.")
            return
        LOG.setLevel(logging.INFO)
        log = RotatingFileHandler(Path(__file__).with_name("assistente.log"), maxBytes=128_000,
                                  backupCount=1, encoding="utf-8", delay=True)
        log.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
        LOG.addHandler(log)
        Assistente(raiz, Visao())
        raiz.mainloop()
    except Exception as exc:
        messagebox.showerror("Slayer Legend", f"Não consegui iniciar o assistente.\n\n{exc}")


if __name__ == "__main__":
    main()
