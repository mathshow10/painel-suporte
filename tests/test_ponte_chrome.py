"""Servidor local que conversa com a extensão do Chrome (requisições HTTP de verdade, em uma porta livre)."""
import http.client
import json
import threading
import time

import pytest
from falsos import esperar

from painel.ponte_chrome import ServidorMenu

DA_EXTENSAO = {"X-Painel": "1", "Origin": "chrome-extension://abc"}


@pytest.fixture(scope="module")
def servidor():
    chamadas = []
    s = ServidorMenu(0, lambda modo, dados: chamadas.append((modo, dados)) or "ok")
    s.chamadas = chamadas
    assert s.iniciar()
    yield s
    s.parar()


@pytest.fixture
def chamadas(servidor):
    servidor.chamadas.clear()
    return servidor.chamadas


@pytest.fixture
def pedir(servidor, ponte):
    def _pedir(metodo, caminho, cabecalhos=DA_EXTENSAO, corpo=None):
        conexao = http.client.HTTPConnection("127.0.0.1", servidor.httpd.server_address[1], timeout=5)
        try:
            conexao.request(metodo, caminho, json.dumps(corpo).encode() if corpo is not None else None, cabecalhos)
            r = conexao.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            conexao.close()
    return _pedir


def test_escuta_so_no_proprio_computador(servidor):
    assert servidor.httpd.server_address[0] == "127.0.0.1"


def test_responde_a_extensao(pedir):
    assert pedir("GET", "/ping") == (200, "ok")


@pytest.mark.parametrize("cabecalhos", [{}, {"X-Painel": "1", "Origin": "https://site.exemplo"}])
def test_pagina_comum_nao_aciona_nada(pedir, chamadas, cabecalhos):
    assert pedir("GET", "/ping", cabecalhos)[0] == 404
    assert pedir("POST", "/menu?modo=resumo", cabecalhos, {"pagina": "x"})[0] == 403
    assert chamadas == []


def test_preflight_de_pagina_comum_e_recusado(pedir):
    assert pedir("OPTIONS", "/menu?modo=resumo", {"Origin": "https://site.exemplo"})[0] == 403


def test_clique_no_menu_leva_o_texto_da_pagina(pedir, chamadas):
    corpo = {"pagina": "TICKET #1 ção", "selecao": "", "outro": "ignorado"}
    assert pedir("POST", "/menu?modo=resumo", corpo=corpo) == (200, "ok")
    assert chamadas == [("resumo", {"pagina": "TICKET #1 ção", "selecao": "", "ticket": ""})]


def test_modo_que_nao_existe_e_recusado(pedir, chamadas):
    assert pedir("POST", "/menu?modo=apagar")[0] == 400
    assert chamadas == []


def test_pedido_vai_ate_a_extensao_e_a_resposta_volta(pedir, ponte):
    def extensao():
        pedido = json.loads(pedir("GET", "/esperar")[1])
        pedir("POST", "/resposta", corpo={"id": pedido["id"], "ok": True, "eco": pedido["texto"]})
    threading.Thread(target=extensao, daemon=True).start()
    assert esperar(ponte.conectada)
    assert ponte.pedir("colar", {"texto": "olá"})["eco"] == "olá"


def test_sem_extensao_desiste_na_hora(ponte):
    inicio = time.time()
    assert ponte.pedir("ler") is None
    assert time.time() - inicio < 0.5


def test_pedido_que_expirou_nao_e_entregue(ponte):
    ponte._ultimo = time.time()                            # a extensão falou há pouco, mas sumiu
    assert ponte.pedir("colar", limite=0.01) is None
    assert ponte.esperar_pedido(0.05) is None, "colaria duas vezes: o teclado já assumiu"


def test_porta_ocupada_nao_derruba_o_programa(monkeypatch, dados):
    def ocupada(*_):
        raise OSError("porta em uso")
    monkeypatch.setattr("http.server.ThreadingHTTPServer", ocupada)
    assert ServidorMenu(47391, lambda *_: "ok").iniciar() is False
    assert "porta 47391 ocupada" in (dados / "erro_painel.log").read_text(encoding="utf-8")


def test_cartao_leva_o_ticket_lido_pela_extensao(pedir, chamadas):
    assert pedir("POST", "/acao?modo=cartao", corpo={"ticket": '{"id": "1"}', "selecao": "0"}) == (200, "ok")
    assert chamadas == [("cartao", {"pagina": "", "selecao": "0", "ticket": '{"id": "1"}'})]
