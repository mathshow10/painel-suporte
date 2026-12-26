"""A janela de verdade (Tkinter), com teclado, bandeja e área de transferência falsos.

No Windows ela é criada em uma área de trabalho invisível: nada aparece na tela de quem está rodando os testes.
"""
import ctypes
import json
import sys
import time

import pytest
from falsos import esperar

from painel.acervo import carregar_respostas

tk = pytest.importorskip("tkinter")

from painel.ui import assistente_ia, editor, janela, relatorio  # noqa: E402


@pytest.fixture(scope="module")
def tela():
    if not sys.platform.startswith("win"):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            pytest.skip("sem tela para abrir a janela")
        yield
        return
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    for funcao in (user32.CreateDesktopW, user32.GetThreadDesktop):
        funcao.restype = ctypes.c_void_p
    atual = user32.GetThreadDesktop(kernel32.GetCurrentThreadId())
    todos_os_acessos = 0x10000000
    invisivel = user32.CreateDesktopW("testes_do_painel", None, None, 0, todos_os_acessos, None)
    if not invisivel or not user32.SetThreadDesktop(ctypes.c_void_p(invisivel)):
        pytest.skip("o Windows não deixou criar a área de trabalho invisível")
    yield
    user32.SetThreadDesktop(ctypes.c_void_p(atual))
    user32.CloseDesktop(ctypes.c_void_p(invisivel))


def abrir_tk(*args, _tk=tk.Tk, **kwargs):
    """No Windows do GitHub, o Tcl às vezes não consegue ler os próprios arquivos quando uma janela abre logo depois de outra.

    É passageiro: tentar de novo resolve. Se o erro continuar, ele aparece.
    """
    for falta in (3, 2, 1, 0):
        try:
            return _tk(*args, **kwargs)
        except tk.TclError:
            if not falta:
                raise
            time.sleep(0.5)


class BandejaFalsa:
    def __init__(self):
        self.avisos = []

    def iniciar(self):
        return True

    def atualizar(self):
        pass

    def avisar(self, texto):
        self.avisos.append(texto)

    def parar(self):
        pass


class MensagensFalsas:
    """No lugar do messagebox: responde "sim" e guarda os títulos, em vez de travar esperando um clique."""

    def __init__(self):
        self.titulos = []

    def __getattr__(self, _nome):
        def mostrar(titulo, *_a, **_k):
            self.titulos.append(titulo)
            return True
        return mostrar


@pytest.fixture
def caixas(monkeypatch):
    falsas = MensagensFalsas()
    for modulo in (editor, janela, relatorio):
        monkeypatch.setattr(modulo, "messagebox", falsas)
    return falsas


@pytest.fixture
def app(tela, dados, teclado, janela_ativa, area, ponte, sem_pausas, caixas, monkeypatch):
    (dados / "config_painel.json").write_text(
        json.dumps({"menu_porta": 0, "gemini_api_key": "chave-de-teste", "gemini_modelos": ["modelo"]}), encoding="utf-8")
    for modulo in (assistente_ia, janela):
        monkeypatch.setattr(modulo, "copiar_para_clipboard", area.copiar)
    monkeypatch.setattr(janela, "botao_esquerdo_pressionado", lambda: False)
    monkeypatch.setattr(tk, "Tk", abrir_tk)
    a = janela.Aplicacao(kb=teclado, janela=janela_ativa, bandeja=BandejaFalsa(), minimizado=True)
    yield a
    a._fechar()
    assert not (dados / "erro_painel.log").exists(), (dados / "erro_painel.log").read_text(encoding="utf-8")


def ate(app, condicao):
    """Deixa a janela trabalhar até a condição valer."""
    def passo():
        app.root.update()
        return condicao()
    return esperar(passo)


def achar(pai, classe, texto):
    """O primeiro widget dessa classe com esse texto."""
    for w in pai.winfo_children():
        if isinstance(w, classe) and texto in str(w.cget("text")):
            return w
        achado = achar(w, classe, texto)
        if achado:
            return achado
    return None


def caixinha(popup):
    return popup.txt.get("1.0", "end-1c")


# ----- lista e busca -------------------------------------------------------
def test_abre_com_todas_as_respostas(app):
    assert len(app.tree.get_children()) == len(carregar_respostas())
    assert "ATIVO" in app.lbl_exp.cget("text")


def test_busca_filtra_e_copiar_leva_a_resposta_sem_marcacao(app, area):
    app.busca_var.set("banimento")
    app.root.update()
    escolhida = app._selecionado()
    assert escolhida["atalho"] == "banrevisao"
    app._copiar()
    assert area.texto and "**" not in area.texto and area.html.startswith("<p>")
    assert "copiada" in app.status_var.get()


def test_busca_sem_resultado_mostra_aviso(app):
    app.busca_var.set("zzzz")
    app.root.update()
    assert app.tree.get_children() == ()
    assert app.lbl_titulo.cget("text") == "Nenhuma resposta encontrada"


# ----- expansor + janela ---------------------------------------------------
def test_atalho_digitado_mostra_a_lista_e_cola(app, teclado, area):
    teclado.digitar(";banrev")
    assert ate(app, lambda: app.popup.visivel)
    assert app.popup.rotulos[0][0].cget("text") == ";banrevisao"
    teclado.apertar("enter")
    assert ate(app, lambda: not app.popup.visivel and not app.expansor.injetando)
    assert teclado.enviadas[-2:] == ["ctrl+v", "enter"]


def test_melhorar_com_a_ia_mostra_a_previa_e_cola(app, teclado, area, api_gemini):
    api_gemini("Seu item foi **devolvido**.")
    area.selecionado = "seu item foi devolvido"
    teclado.atalho("ctrl", "f10")
    assert ate(app, lambda: app._pm and "Seu item" in caixinha(app._pm))
    assert "**" not in caixinha(app._pm), "o negrito aparece formatado"
    teclado.apertar("enter")
    assert ate(app, lambda: not app._pm.visivel and not app.expansor.injetando)
    assert area.texto.startswith("Seu item foi devolvido.")


def test_sugestao_da_busca_local_nao_gasta_a_ia(app, teclado, area):
    area.selecionado = "fui banido e quero pedir a revisão do meu banimento"
    teclado.atalho("ctrl", "f11")
    assert ate(app, lambda: app._ps and app._ps.visivel)      # sem internet: a IA falharia aqui
    assert ";banrevisao" in [r[0].cget("text") for r in app._ps.rotulos]
    teclado.apertar("esc")
    assert ate(app, lambda: not app._ps.visivel)


def test_reporte_de_bug_ja_sai_copiado(app, teclado, area):
    area.campo = "TICKET #123456\nMENSAGEM ORIGINAL\nHeroi\n01/02/2030, 10:30\nO boss sumiu.\nRESPONDER"
    teclado.atalho("ctrl", "f7")
    assert ate(app, lambda: app._pm and app._pm.visivel)
    assert area.texto == "Ticket: 123456\nJogador: Heroi\n\nO boss sumiu."


def test_sem_chave_da_ia_avisa_o_que_falta(app, teclado, area):
    app.cfg["gemini_api_key"] = ""
    area.selecionado = "texto"
    teclado.atalho("ctrl", "f10")
    assert ate(app, lambda: "Falta a chave" in app.status_var.get())
    assert app.expansor.melhoria is None


# ----- criar e excluir respostas -------------------------------------------
def test_texto_do_ticket_vira_resposta_nova(app, teclado, area, caixas):
    area.selecionado = "Olá!\n\nO torneio começa no sábado às 15h.\n\nAtenciosamente,"
    teclado.atalho("ctrl", "f9")
    assert ate(app, lambda: achar(app.root, tk.Button, "Salvar resposta"))
    achar(app.root, tk.Button, "Salvar resposta").invoke()
    assert caixas.titulos == []
    nova = [r for r in carregar_respostas() if r["frequencia"] == "Custom"]
    assert [r["resposta"] for r in nova] == ["O torneio começa no sábado às 15h."]
    assert f"';{nova[0]['atalho']}' salva" in app.status_var.get()

    app.busca_var.set(nova[0]["atalho"])
    app._excluir()
    assert caixas.titulos == ["Excluir"]
    assert not [r for r in carregar_respostas() if r["frequencia"] == "Custom"]


def test_resposta_padrao_nao_pode_ser_excluida(app, caixas):
    antes = carregar_respostas()
    app._excluir()
    assert caixas.titulos == ["Resposta padrão"] and carregar_respostas() == antes


def test_o_que_foi_procurado_e_nao_existe_aparece_no_relatorio(app, teclado):
    teclado.digitar(";boleto ")
    assert ate(app, app.fila.empty)
    app._abrir_relatorio()
    assert achar(app.root, tk.Label, "1 assunto(s) ainda sem resposta")


# ----- opções e bandeja ----------------------------------------------------
def test_desligar_o_expansor_vale_na_hora_e_fica_salvo(app, teclado, dados):
    app._acao_bandeja("expansor")
    teclado.digitar(";banrev")
    assert not app.expansor.visivel
    assert json.loads((dados / "config_painel.json").read_text(encoding="utf-8"))["expansor_ativo"] is False


def test_fechar_manda_para_a_bandeja_e_avisa_so_uma_vez(app):
    app._ao_fechar()
    app._ao_fechar()
    assert app.root.state() == "withdrawn"
    assert len(app.bandeja.avisos) == 1


def test_cartao_do_ticket_responde_pela_mesma_porta_do_menu(app):
    ticket = {"id": "9012", "status": "aberto", "mensagens": [{"equipe": False, "html": "<p>oi</p>"}]}
    assert json.loads(app._acao_menu("cartao", {"ticket": json.dumps(ticket)}))["mostrar"]
    assert json.loads(app._acao_menu("cartao", {})) == {"mostrar": False}
