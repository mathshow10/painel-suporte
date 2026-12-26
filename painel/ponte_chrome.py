"""Ponte com a extensão do Chrome: um servidor HTTP local para o menu, a leitura e a colagem no ticket."""
from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any, Callable

from .cartao import MODOS_CARTAO
from .erros import registrar_erro

MODOS_MENU = ("sugerir", "melhorar", "resumo", "reporte", "salvar", *MODOS_CARTAO)


class PonteChrome:
    """
    Ler e colar no ticket pela extensão do Chrome, sem teclas simuladas (o anti-cheat do jogo barra
    Ctrl+C/Ctrl+V/Enter simulados no Windows inteiro). A extensão (documento offscreen) fica esperando
    em GET /esperar; o programa põe um pedido aqui, ela executa na aba ativa e devolve em POST /resposta.
    Se a extensão não estiver ligada, não responder a tempo ou a aba não for do ticket, quem chamou volta
    ao jeito antigo (teclado).
    """

    def __init__(self) -> None:
        self._fila: queue.Queue[dict[str, Any]] = queue.Queue()
        self._lock = threading.Lock()
        self._seq = 0
        self._aguardando: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._esperando = 0              # quantas conexões da extensão estão paradas em /esperar
        self._ultimo = 0.0               # último contato da extensão

    def conectada(self) -> bool:
        with self._lock:
            return self._esperando > 0 or time.time() - self._ultimo < 5

    def pedir(self, acao: str, dados: dict[str, Any] | None = None, limite: float = 2.5) -> dict[str, Any] | None:
        """Manda um pedido para a extensão e espera a resposta. None = sem extensão/sem resposta."""
        if not self.conectada():
            return None
        with self._lock:
            self._seq += 1
            ident = self._seq
            evento: threading.Event = threading.Event()
            caixa: dict[str, Any] = {}
            self._aguardando[ident] = (evento, caixa)
        expira = time.time() + limite
        # "expira" vai junto: a página confere e não faz nada atrasado (senão colaria duas vezes com o teclado)
        self._fila.put({"id": ident, "acao": acao, "expira": int(expira * 1000), **(dados or {})})
        evento.wait(limite + 0.3)
        with self._lock:
            self._aguardando.pop(ident, None)
        return caixa.get("r") if evento.is_set() else None

    def esperar_pedido(self, maximo: float = 20.0) -> dict[str, Any] | None:
        """Chamado pela conexão da extensão (/esperar). Devolve um pedido ou None depois de `maximo` s."""
        with self._lock:
            self._esperando += 1
            self._ultimo = time.time()
        try:
            limite = time.time() + maximo
            while True:
                resta = limite - time.time()
                if resta <= 0:
                    return None
                try:
                    p = self._fila.get(timeout=resta)
                except queue.Empty:
                    return None
                with self._lock:
                    vivo = p["id"] in self._aguardando
                if vivo and p["expira"] > time.time() * 1000:
                    return p                     # pedido velho (ninguém esperando mais) é jogado fora
        finally:
            with self._lock:
                self._esperando -= 1
                self._ultimo = time.time()

    def responder(self, ident: int, resultado: dict[str, Any]) -> None:
        with self._lock:
            self._ultimo = time.time()
            par = self._aguardando.get(ident)
        if par:
            par[1]["r"] = resultado
            par[0].set()


PONTE = PonteChrome()


class ServidorMenu:
    """
    Recebe os cliques do menu do botão direito do Chrome (extensão em extensao_chrome/).
    Escuta só em 127.0.0.1. Exige o cabeçalho X-Painel: uma página comum não consegue
    mandar esse cabeçalho para outro endereço sem "preflight" (que este servidor recusa),
    então só a extensão (que tem permissão para 127.0.0.1) consegue acionar as funções.
    """

    def __init__(self, porta: int, acionar: Callable[[str, dict[str, str]], str]) -> None:
        self.porta, self.acionar, self.httpd = porta, acionar, None

    def iniciar(self) -> bool:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        acionar = self.acionar

        class _H(BaseHTTPRequestHandler):
            def log_message(self, *a) -> None:      # sem log no console
                pass

            def _responder(self, codigo: int, texto: str) -> None:
                corpo = texto.encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def do_OPTIONS(self) -> None:            # preflight de página comum: recusado
                self._responder(403, "proibido")

            def _da_extensao(self) -> bool:
                origem = self.headers.get("Origin", "")
                return self.headers.get("X-Painel") == "1" and (not origem or origem.startswith("chrome-extension://"))

            def do_GET(self) -> None:                # a extensão confere se o programa está aberto
                if not self._da_extensao():
                    return self._responder(404, "")
                if self.path.startswith("/ping"):
                    self._responder(200, "ok")
                elif self.path.startswith("/esperar"):     # ponte: a extensão fica aqui esperando um pedido
                    try:
                        p = PONTE.esperar_pedido()
                        if p is None:
                            self.send_response(204)
                            self.end_headers()
                        else:
                            corpo = json.dumps(p, ensure_ascii=False).encode("utf-8")
                            self.send_response(200)
                            self.send_header("Content-Type", "application/json; charset=utf-8")
                            self.send_header("Content-Length", str(len(corpo)))
                            self.end_headers()
                            self.wfile.write(corpo)
                    except Exception:                    # conexão fechada pelo Chrome: tudo bem
                        pass
                else:
                    self._responder(404, "")

            def do_POST(self) -> None:
                try:
                    if not self._da_extensao():
                        return self._responder(403, "proibido")
                    if self.path.startswith("/resposta"):  # ponte: resultado de um pedido
                        tam = int(self.headers.get("Content-Length") or 0)
                        bruto = json.loads(self.rfile.read(tam).decode("utf-8", "replace")) if 0 < tam <= 8_000_000 else {}
                        if isinstance(bruto, dict) and isinstance(bruto.get("id"), int):
                            PONTE.responder(bruto["id"], bruto)
                        return self._responder(200, "ok")
                    modo = self.path.split("?modo=", 1)[-1].split("&")[0] if "?modo=" in self.path else ""
                    if modo not in MODOS_MENU and modo != "painel":
                        return self._responder(400, "modo desconhecido")
                    dados: dict[str, str] = {}
                    tam = int(self.headers.get("Content-Length") or 0)
                    if 0 < tam <= 4_000_000:                 # texto da página/seleção lido pela extensão
                        try:
                            bruto = json.loads(self.rfile.read(tam).decode("utf-8", "replace"))
                            if isinstance(bruto, dict):
                                dados = {k: str(bruto.get(k) or "") for k in ("pagina", "selecao", "ticket")}
                        except ValueError:
                            dados = {}
                    self._responder(200, acionar(modo, dados))
                except Exception:
                    registrar_erro("servidor do menu")
                    try:
                        self._responder(500, "erro")
                    except Exception:
                        pass

        try:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", self.porta), _H)
        except OSError:
            registrar_erro(f"servidor do menu (porta {self.porta} ocupada?)")
            return False
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return True

    def parar(self) -> None:
        try:
            if self.httpd:
                self.httpd.shutdown()
                self.httpd.server_close()
        except Exception:
            pass
