"""Versões falsas do teclado, da janela ativa, da área de transferência e da API do Gemini."""
from __future__ import annotations

import io
import json
import time
import urllib.error

RESPOSTAS = [
    {"atalho": "senha", "titulo": "Recuperar senha", "categoria": "Conta",
     "palavras_chave": ["esqueci", "login"], "resposta": "Clique em **Esqueci minha senha**."},
    {"atalho": "senhajogo", "titulo": "Senha dentro do jogo", "categoria": "Conta",
     "palavras_chave": ["pin"], "resposta": "Abra as configurações."},
    {"atalho": "pagamento", "titulo": "Pagamento pendente", "categoria": "Pagamentos",
     "palavras_chave": ["pix", "cobranca"], "resposta": "Seu pagamento está em análise."},
]


def esperar(condicao, limite=5.0):
    """Espera uma thread terminar o que está fazendo."""
    fim = time.time() + limite
    while time.time() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return False


class AreaDeTransferencia:
    """`selecionado` é o que um Ctrl+C copiaria; `campo` é o que um Ctrl+A selecionaria."""

    def __init__(self):
        self.texto, self.html, self.vezes = "o que estava copiado antes", None, 0
        self.selecionado = self.campo = None

    def copiar(self, texto, tk_root=None, html=None):
        self.texto, self.html, self.vezes = texto, html, self.vezes + 1
        return True

    def ler(self):
        return self.texto

    def ler_html(self):
        return self.html

    def sequencia(self):
        return self.vezes


class Evento:
    def __init__(self, nome, tipo="down"):
        self.name, self.event_type = nome, tipo


class Teclado:
    """Mesma interface da biblioteca `keyboard` que o Expansor usa. `enviadas` guarda as teclas que ele simulou."""

    def __init__(self, area):
        self.area, self.enviadas, self.pressionadas, self.gancho = area, [], set(), None

    def hook(self, funcao, suppress=False):
        self.gancho = funcao
        return funcao

    def unhook(self, _ref):
        self.gancho = None

    def is_pressed(self, tecla):
        return tecla in self.pressionadas

    def release(self, _tecla):
        pass

    def send(self, combinacao):
        self.enviadas.append(combinacao)
        if combinacao == "ctrl+a":
            self.area.selecionado = self.area.campo
        elif combinacao == "ctrl+c" and self.area.selecionado is not None:
            self.area.copiar(self.area.selecionado)

    # ----- o que a pessoa faz -------------------------------------------------
    def apertar(self, nome):
        """Aperta e solta. Devolve True se a tecla chegou ao programa da frente, False se o expansor a engoliu."""
        passou = self.gancho(Evento(nome))
        self.gancho(Evento(nome, "up"))
        return passou

    def digitar(self, texto):
        return [self.apertar(letra) for letra in texto]

    def atalho(self, *teclas):
        self.pressionadas = set(teclas[:-1])
        passou = self.apertar(teclas[-1])
        self.pressionadas = set()
        return passou


class JanelaAtiva:
    PAINEL = 99

    def __init__(self):
        self.atual = 1

    def foreground(self):
        return self.atual

    def ativar(self, hwnd):
        self.atual = hwnd

    def eh_do_app(self, hwnd):
        return hwnd == self.PAINEL


class ApiGemini:
    """Devolve cada item da lista, na ordem: um número é um erro HTTP; um texto é a resposta do modelo."""

    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []

    def __call__(self, req, timeout):
        self.pedidos.append({"url": req.full_url, "corpo": json.loads(req.data)})
        r = self.respostas.pop(0)
        if isinstance(r, int):
            raise urllib.error.HTTPError(req.full_url, r, "erro", {}, io.BytesIO(b'{"error": {"message": "x"}}'))
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": r}]}}]}).encode())

    @property
    def modelos(self):
        return [p["url"].split("/models/")[1].split(":")[0] for p in self.pedidos]
