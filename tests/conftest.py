"""Preparação dos testes.

Nenhum teste toca no computador de verdade: os arquivos vão para uma pasta temporária, a internet é bloqueada, e o
teclado e a área de transferência são falsos (veja falsos.py).
"""
import time

import pytest
from falsos import ApiGemini, AreaDeTransferencia, JanelaAtiva, Teclado

from painel import acervo, ambiente, casos, cli, expansor, gemini, ponte_chrome, relatorios, usos


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    """Aponta dados/ e relatorios/ para uma pasta temporária e zera o que os módulos guardam na memória."""
    pastas = {ambiente.PASTA_DADOS: tmp_path / "dados", ambiente.PASTA_RELATORIOS: tmp_path / "relatorios"}
    for pasta in pastas.values():
        pasta.mkdir()
    for nome, valor in list(vars(ambiente).items()):
        for antiga, nova in pastas.items():
            if isinstance(valor, str) and valor.startswith(antiga):
                monkeypatch.setattr(ambiente, nome, str(nova) + valor[len(antiga):])
    monkeypatch.setattr(acervo, "_AVISO_CUSTOM", "")
    monkeypatch.setattr(acervo, "_ESTRAGADO_GUARDADO", {})
    monkeypatch.setattr(usos, "_USOS", {})
    monkeypatch.setattr(usos, "_USOS_CARREGADO", False)
    monkeypatch.setattr(casos, "_CASOS", {"mtime": None, "lista": [], "idf": {}})
    monkeypatch.setattr(gemini, "_MODELOS_PAUSADOS", {})
    monkeypatch.setattr(relatorios, "_ULTIMO_REGISTRO", {})
    return tmp_path / "dados"


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch):
    def bloqueado(*_a, **_k):
        raise AssertionError("o teste tentou usar a internet")
    monkeypatch.setattr("urllib.request.urlopen", bloqueado)


@pytest.fixture(autouse=True)
def area(monkeypatch):
    """Troca a área de transferência do Windows pela falsa."""
    falsa = AreaDeTransferencia()
    for modulo in (cli, expansor):
        monkeypatch.setattr(modulo, "copiar_para_clipboard", falsa.copiar)
    monkeypatch.setattr(expansor, "ler_clipboard", falsa.ler)
    monkeypatch.setattr(expansor, "ler_clipboard_html", falsa.ler_html)
    monkeypatch.setattr(expansor, "numero_sequencia_clipboard", falsa.sequencia)
    return falsa


@pytest.fixture
def api_gemini(monkeypatch):
    """Uso: api = api_gemini(429, "resposta")"""
    def criar(*respostas):
        api = ApiGemini(*respostas)
        monkeypatch.setattr("urllib.request.urlopen", api)
        monkeypatch.setattr(gemini.time, "sleep", lambda _s: None)
        return api
    return criar


@pytest.fixture
def teclado(area):
    return Teclado(area)


@pytest.fixture
def janela_ativa():
    return JanelaAtiva()


@pytest.fixture
def ponte(monkeypatch):
    """Uma ponte nova com a extensão do Chrome, sem nada conectado."""
    nova = ponte_chrome.PonteChrome()
    monkeypatch.setattr(ponte_chrome, "PONTE", nova)
    monkeypatch.setattr(expansor, "PONTE", nova)
    return nova


@pytest.fixture
def sem_pausas(monkeypatch):
    """Tira as pausas que o expansor faz entre uma tecla e outra."""
    class Relogio:
        time = staticmethod(time.time)

        @staticmethod
        def sleep(_segundos):
            time.sleep(0)
    monkeypatch.setattr(expansor, "time", Relogio)
