"""Funções de texto puras: acentos, **negrito**, HTML do ticket (ida e volta) e palavras-chave."""
from __future__ import annotations

import html as _html
import re
import unicodedata
from html.parser import HTMLParser


def remover_acentos(texto: str) -> str:
    """Remove acentos e converte para minúsculas para busca rápida."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()


NEGRITO = re.compile(r"\*\*(.+?)\*\*")


def texto_sem_marcacao(texto: str) -> str:
    """Remove os marcadores **negrito** (para colar como texto simples)."""
    return NEGRITO.sub(r"\1", texto)


def texto_para_html(texto: str, linha_vazia: str = "<p></p>") -> str:
    """
    Converte o texto da resposta no HTML que o editor do ticket usa:
      - cada linha vira um <p>...</p>
      - linha em branco vira <p></p>  (é isso que cria o espaçamento entre blocos)
      - **texto** vira <strong>texto</strong>  (negrito)
    Colando só texto simples, esses editores juntam as quebras seguidas e a linha em branco some.
    """
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n")
    partes: list[str] = []
    ultima_vazia = False
    for linha in linhas:
        if linha.strip():
            escapada = _html.escape(linha.strip(), quote=False)
            partes.append("<p>" + NEGRITO.sub(r"<strong>\1</strong>", escapada) + "</p>")
            ultima_vazia = False
        elif not ultima_vazia:  # várias linhas em branco seguidas contam como uma
            partes.append(linha_vazia)
            ultima_vazia = True
    return "".join(partes)


class _ConversorHTML(HTMLParser):
    """<p>..</p> vira uma linha, <p></p> vira linha em branco, <strong> vira **...**."""
    FOLHAS = {"p", "h1", "h2", "h3", "h4", "h5", "h6"}
    CONTAINERS = {"div", "li", "blockquote", "tr", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.linhas: list[str] = []
        self.atual: list[str] = []
        self.emitido = False  # já saiu algo neste parágrafo?

    def _fechar(self) -> None:
        self.linhas.append("".join(self.atual).strip())
        self.atual = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag in ("strong", "b"):
            self.atual.append("**")
        elif tag == "br":
            if not self.emitido and not self.atual:
                return  # <br> "de enchimento" de parágrafo vazio
            self._fechar()
            self.emitido = True
        elif tag in self.FOLHAS or tag in self.CONTAINERS:
            if self.atual:
                self._fechar()
            self.emitido = False

    def handle_endtag(self, tag) -> None:
        if tag in ("strong", "b"):
            self.atual.append("**")
        elif tag in self.FOLHAS:
            self._fechar()
            self.emitido = False
        elif tag in self.CONTAINERS:
            if self.atual:
                self._fechar()
            self.emitido = False

    def handle_data(self, dado: str) -> None:
        dado = dado.replace("\xa0", " ").replace("\n", " ")
        if not dado.strip() and not self.atual:
            return
        self.atual.append(dado)
        self.emitido = True


def html_para_texto(html: str) -> str:
    conv = _ConversorHTML()
    conv.feed(html)
    conv.close()
    if conv.atual:
        conv._fechar()
    return "\n".join(conv.linhas)


def _arrumar_negrito(linha: str) -> str:
    """Tira marcadores vazios/soltos e move espaços para fora de **...**."""
    linha = linha.replace("****", "")
    if linha.count("**") % 2:                      # negrito aberto e nunca fechado: descarta na linha
        return linha.replace("**", "")
    linha = re.sub(r"\*\*(\s*)(.+?)(\s*)\*\*", lambda m: f"{m.group(1)}**{m.group(2)}**{m.group(3)}", linha)
    return re.sub(r"(?<=\S)[ \t]{2,}", " ", linha)  # espaços duplos (de dentro do negrito) viram um só


_FECHAMENTO_RE = re.compile(r"^(podemos ajudar|ajudamos) em (algo|mais alguma coisa)")


def remover_moldura_ticket(texto: str) -> str:
    """
    Deixa só o miolo da resposta: tira o "Olá, Nome!" do início, a assinatura
    ("Atenciosamente, Painel de Suporte") e a frase final (o programa adiciona a dele).
    """
    linhas = [_arrumar_negrito(linha.rstrip()) for linha in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")]

    def simples(linha: str) -> str:
        return remover_acentos(linha.replace("**", "")).strip(" ,.!?:;")

    while linhas and not linhas[0].strip():
        linhas.pop(0)
    if linhas and simples(linhas[0]).startswith("ola"):
        # tira só a saudação ("Olá!", "Olá, Nome!"); se a mesma linha continuar com conteúdo, ele fica
        resto = re.sub(r"^\s*[Oo]l[aá][^.!?\n]*[!.?]?", "", linhas[0], count=1)
        if resto.replace("**", "").strip():
            linhas[0] = _arrumar_negrito(resto.strip())
        else:
            linhas.pop(0)
    for _ in range(6):  # assinatura e fechamento no fim, em qualquer ordem
        while linhas and not linhas[-1].strip():
            linhas.pop()
        if not linhas:
            break
        s = simples(linhas[-1])
        if s in ("painel de suporte", "atenciosamente", "equipe do jogo") or _FECHAMENTO_RE.match(s):
            linhas.pop()
        else:
            break
    saida = "\n".join(linhas)
    saida = re.sub(r"\n{3,}", "\n\n", saida)       # várias linhas em branco = uma só
    return saida.strip()


PALAVRAS_COMUNS = set("""
nossa nosso nossos nossas seu sua seus suas para pelo pela pelos pelas porem porque quando sobre apenas ainda assim
mesmo entre essa esse essas esses isso esta este estas estes aquele desta deste dessa desse como caso sendo serao sera
podem pode possui possuem conforme atraves devido tambem todas todos toda todo qualquer outros outras outro outra antes
depois durante desde voce voces gostaria informamos lamentamos entendemos agradecemos recomendamos pedimos ressaltamos
esclarecer solicitamos sempre alguma algum nenhum nenhuma estamos estao estar foram seja sejam deve devem fazer feita
feito realizar realizada realizado possivel necessario necessaria maneira forma momento situacao questao pedido
""".split())


def sugerir_palavras_chave(texto: str, quantas: int = 5) -> list[str]:
    """Palavras mais repetidas (sem as comuns) — ponto de partida para o campo de palavras-chave."""
    palavras = re.findall(r"[a-z0-9]{5,}", remover_acentos(texto_sem_marcacao(texto)))
    contagem: dict[str, int] = {}
    for p in palavras:
        if p not in PALAVRAS_COMUNS:
            contagem[p] = contagem.get(p, 0) + 1
    ordem = {p: i for i, p in enumerate(dict.fromkeys(palavras))}
    return sorted(contagem, key=lambda p: (-contagem[p], ordem[p]))[:quantas]


def sugerir_titulo(texto: str) -> str:
    primeira = texto_sem_marcacao(texto).strip().split("\n")[0].strip()
    frase = re.split(r"(?<=[.!?])\s", primeira)[0]
    return (frase[:70] + "…") if len(frase) > 70 else frase


def so_palavras(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", remover_acentos(texto)).strip()
