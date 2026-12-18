# Slayer Legend no MuMuPlayer

Assistente para rolar as sete linhas de **Habilidade adicional de promoção de Matador** no Windows. Ele busca uma meta por vez, confere os cadeados e tenta proteger cada resultado antes de seguir para a próxima linha. Com **Mouse livre**, dá para usar o PC enquanto o MuMu roda em segundo plano.

**[Baixar o projeto em ZIP](https://github.com/bieltrinker/legends-slayer-mumuplayer-roll-status-40/archive/refs/heads/gabriel.zip)** · [Instalação](#como-rodar) · [Trocar de atributo](#como-trocar-de-atributo) · [Testar sem o jogo](#como-testar-sem-o-jogo)

> [!WARNING]
> **F8 pode gastar cubos e substituir valores já travados.** O assistente protege o que reconhece como a meta selecionada. Ao trocar a meta para Ouro, por exemplo, até um ATQ adicional 40% travado pode ser substituído. Confira as sete linhas com **F6** antes de iniciar.

## Como rodar

1. Use Windows de 64 bits e instale o [Python para Windows](https://www.python.org/downloads/windows/) com **Tcl/Tk** e **pip**. A versão testada foi Python 3.12 de 64 bits. Deixe o comando `py` ou `python` disponível.
2. [Baixe o ZIP](https://github.com/bieltrinker/legends-slayer-mumuplayer-roll-status-40/archive/refs/heads/gabriel.zip), clique em **Extrair tudo** e abra a pasta extraída. Mantenha os scripts e a pasta `referencias` juntos.
3. Dê dois cliques em **Instalar.bat**. Ele cria o ambiente `.venv`, baixa NumPy e OpenCV e verifica a leitura da imagem de referência. Aguarde a mensagem de conclusão.
4. No **MuMuPlayer**, abra o **Slayer Legend em português**, em modo retrato. Deixe o jogo ativo em uma única instância, saia da economia de energia e abra a aba de promoção com as sete linhas.
5. Abra **Iniciar.bat**. Ele faz uma leitura inicial sem tocar no jogo. Nas próximas vezes, basta abrir esse arquivo.

### Primeira rolagem

Escolha a **Meta** no topo e pressione **F6**. Cada **✓** marca uma linha que atingiu a meta. Na imagem abaixo, as linhas 1 e 3 contam, e apenas a 2 está aberta.

<img src="docs/assistente.png" alt="Assistente com a meta ATQ adicional 40% e duas linhas reconhecidas em sete" width="424">

Para experimentar, desmarque **Segurar**, coloque **1** em **Limite** e clique em **Iniciar**. O botão dá três segundos para cancelar. O atalho **F8** inicia imediatamente. Para parar, use **F9** ou **Parar**. Um toque já enviado pode terminar.

| Atalho global | O que faz |
| --- | --- |
| **F6** | Lê a aba atual sem clicar e atualiza a lista de exemplos para cadastro. |
| **F8** | Inicia a rolagem com o limite escolhido, inclusive se outro programa estiver em foco no modo Mouse livre. |
| **F9** | Interrompe a execução e solta o toque. |

Os atalhos ficam ativos enquanto o assistente estiver aberto. Se outra aplicação já usar uma tecla, utilize o botão correspondente.

## Como trocar de atributo

Clique no nome da meta no topo da janela. Já vêm disponíveis **ATQ adicional 40%** e **Ouro de monstros 40%**. As duas aceitam a versão simples e a versão **(x 2)**. Ao escolher outra meta, o programa refaz a leitura sem rolar. Ao reabrir, a seleção volta para ATQ.

### Cadastrar uma meta própria

Você precisa de um exemplo visível do atributo **com o valor desejado**. Pode usar uma linha travada e até uma aba diferente daquela em que pretende rolar.

1. Abra a aba que contém o exemplo. Com o assistente parado, pressione **F6**.
2. Clique em **+ Cadastrar meta** e marque a linha correta. Na imagem, a linha 5 mostra **Dano de CRÍT 69% (x 2)**.
3. Digite um nome, como `Dano de CRÍT 69%`, e clique em **Salvar exemplo e reler**.
4. Se também quiser aceitar a versão sem **(x 2)**, repita com essa outra linha e selecione **o mesmo nome** na lista. Cada exemplo adicionado vale como resultado aceito.
5. Volte à aba que deseja alterar. Pressione **F6** e confira se o **✓** aparece nos valores certos e fica ausente nos parecidos. Só então use **F8**.

<img src="docs/cadastro.png" alt="Cadastro de uma nova meta a partir da quinta linha com Dano de CRÍT 69% (x 2)" width="367">

**O nome identifica a meta no menu. O reconhecimento usa a imagem da linha.** Escrever 70% no nome de um exemplo de 69% continuará aceitando 69%. Nas metas personalizadas, cadastre separadamente cada variação que quiser preservar. Se houver uma marca errada ou faltar uma marca esperada, pare e revise os exemplos antes de gastar cubos.

O cadastro guarda apenas a faixa de texto em `minhas-metas/<nome da meta>/`. Para remover uma meta, feche o assistente e mova a pasta dela para fora de `minhas-metas`. Para transferir suas metas para uma instalação nova, copie essa pasta. O Git ignora esses exemplos e o arquivo local `assistente.log`.

## Como funcionam as rolagens

- **Cadeados** · O assistente trabalha na aba ativa. Ele tenta deixar apenas uma linha pendente aberta, confere o botão **Alterar x1** com custo de **5 cubos** e trava o resultado reconhecido. Se o jogo impedir o fechamento do último cadeado, ele avisa ao terminar.
- **Limite** · O padrão é 500 tentativas por execução. Em 500 trocas a 5 cubos cada, o gasto é de 2.500 cubos. **0** remove o limite até 7/7 ou uma interrupção. Ao iniciar de novo, o contador recomeça.
- **Segurar** · Vem marcado. Mantém o toque por períodos de até seis segundos. O jogo pode passar pela meta antes que a tela seja lida, e a contagem é estimada. Desmarque para usar um toque por vez. A pausa, em milissegundos, controla a espera antes da conferência final.
- **Confirmar “Redefinir”** · Vem marcado. Diante do aviso de mítica, o programa relê a única linha aberta. Se atingiu a meta, fecha pelo **X** e tenta travar. Para outro resultado, usa **Redefinir**. Desmarque para parar com o aviso aberto e decidir manualmente.
- **Mouse livre** · Vem marcado. Usa os componentes instalados pelo MuMuPlayer. Você pode minimizar a janela ou trabalhar em outro programa. Mantenha o Slayer Legend ativo dentro do emulador. Mover o mouse nesse modo não para a execução. Use **F9**.
- **Controle pelo cursor** · Se desmarcar **Mouse livre**, deixe o emulador visível e em primeiro plano. Mover o mouse ou trocar o foco interrompe a execução. O assistente nunca assume o cursor automaticamente.

## Se algo der errado

| Sintoma | Como resolver |
| --- | --- |
| A janela não abre | Extraia o ZIP inteiro, confira o Python com Tcl/Tk e rode `Instalar.bat` novamente. Para ver o erro, use o comando de execução no PowerShell abaixo. |
| O MuMuManager não foi encontrado | A busca automática procura `MuMuManager.exe` em `Arquivos de Programas\Netease\MuMu*`, nas subpastas `nx_main` ou `shell`. Para outras instalações, use o modo com cursor ou adapte `_instalacoes` em `mumu.py`. |
| O painel fica ilegível ao minimizar | Se o emulador suspender o Android, deixe a janela restaurada atrás dos outros programas. Saia da economia de energia do jogo e use F6. |
| Leitura incorreta ou linha encoberta | Confira idioma, aba, tamanho da janela e sobreposições. Refaça a leitura. Se trocou de resolução, confira de novo os exemplos pessoais. |
| Resultado igual ou aviso sem resposta | Um resultado repetido pode parecer um toque ignorado. O assistente para para evitar clicar às cegas. Confira o jogo e use F6 antes de retomar. |

O reconhecimento depende da aparência do jogo. Animações, mudanças de fonte, escala e atrasos podem causar erros. Confira as regras do jogo antes de usar automação na sua conta.

## Como testar sem o jogo

Depois de instalar, abra o PowerShell na pasta do projeto. Os dois primeiros comandos simulam as sete linhas usando as imagens incluídas. O terceiro roda os testes. Nenhum deles envia toques ao jogo.

```powershell
.\.venv\Scripts\python.exe simulador.py
.\.venv\Scripts\python.exe simulador.py --ouro
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Para quem quer editar o código

Para clonar e instalar pelo PowerShell com Git e Python 3.12 disponíveis, use os comandos abaixo. Quem baixou o ZIP pode pular as duas primeiras linhas.

```powershell
git clone https://github.com/bieltrinker/legends-slayer-mumuplayer-roll-status-40.git
Set-Location legends-slayer-mumuplayer-roll-status-40
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe assistente.py
```

| Arquivo | Onde mexer |
| --- | --- |
| [metas.py](metas.py) | `MetaVisual.criar` recebe os exemplos. `conferir` compara o texto e verifica diferenças locais, inclusive de um único dígito. |
| [visao.py](visao.py) | `Visao._valor` lê os dígitos do ATQ. `meta_ouro` mostra como usar duas linhas de referência para outro atributo. `ler` identifica cadeados, avisos e linhas prontas. |
| [assistente.py](assistente.py) | Menu de metas, cadastro, atalhos e controles da janela. |
| [motor.py](motor.py) | Ordem das rolagens, validação dos cadeados, limite e confirmação de mítica. |
| [mumu.py](mumu.py) e [win_jogo.py](win_jogo.py) | Integração com o MuMu e modo alternativo pelo cursor do Windows. |

Para experimentar uma meta por código, salve este exemplo como `exemplo.py` na pasta do projeto e execute `.\.venv\Scripts\python.exe exemplo.py`. Ele usa a imagem [mitica.png](referencias/mitica.png) incluída no projeto e deve imprimir `[5]`.

```python
from metas import MetaVisual
from visao import Visao

visao = Visao()
linhas = visao.ler(visao.aviso).linhas
visao.meta = MetaVisual.criar("Dano de CRÍT 69%", [linhas[4].texto])
resultado = visao.ler(visao.aviso)
print([i + 1 for i in resultado.prontas])
```

Para incluir uma opção fixa no menu, crie o modelo a partir de exemplos como acima e registre-o em `self.metas` no início de `Assistente`. Use o índice 0 para a primeira linha. Inclua um teste em [tests/test_metas.py](tests/test_metas.py) com o resultado desejado e valores próximos que precisam ser rejeitados.
