"""O expansor inteiro, da tecla digitada até o texto colado, com teclado e janela falsos."""
import queue
import threading

import pytest
from falsos import RESPOSTAS, esperar

from painel import expansor as modulo
from painel.configuracao import CONFIG_PADRAO
from painel.expansor import Expansor
from painel.usos import usos_de


@pytest.fixture
def cfg():
    return dict(CONFIG_PADRAO)


@pytest.fixture
def expansor(teclado, janela_ativa, area, ponte, sem_pausas, cfg):
    e = Expansor(teclado, lambda: RESPOSTAS, lambda: cfg, queue.Queue(), janela=janela_ativa)
    e.iniciar()
    yield e
    e.parar()


def terminou(expansor):
    return esperar(lambda: not expansor.injetando)


def mensagens(expansor, tipo):
    """O que o expansor mandou para a janela, só do tipo pedido."""
    itens = []
    while not expansor.fila.empty():
        itens.append(expansor.fila.get())
    return [m for m in itens if m[0] == tipo]


# ----- lista de sugestões --------------------------------------------------
def test_atalho_abre_a_lista_e_as_letras_continuam_chegando_ao_programa(expansor, teclado):
    assert teclado.digitar(";sen") == [True] * 4
    _, digitado, itens, marcado = mensagens(expansor, "mostrar")[-1]
    assert (digitado, [i["atalho"] for i in itens], marcado) == ("sen", ["senha", "senhajogo"], 0)


def test_enter_apaga_o_que_foi_digitado_cola_e_envia(expansor, teclado, area):
    teclado.digitar(";senha")
    assert teclado.apertar("enter") is False, "o Enter não pode chegar ao programa"
    assert terminou(expansor)
    assert teclado.enviadas == ["backspace"] * len(";senha") + ["ctrl+v", "enter"]
    assert area.texto.startswith("Clique em Esqueci minha senha.")
    assert area.html.startswith("<p>Clique em <strong>Esqueci minha senha</strong>.</p>")
    assert usos_de("senha") == 1


def test_tab_cola_sem_enviar(expansor, teclado):
    teclado.digitar(";senha")
    teclado.apertar("tab")
    assert terminou(expansor)
    assert teclado.enviadas[-1] == "ctrl+v"


def test_setas_escolhem_outra_resposta(expansor, teclado, area):
    teclado.digitar(";sen")
    assert teclado.apertar("down") is False
    teclado.apertar("enter")
    assert terminou(expansor)
    assert area.texto.startswith("Abra as configurações.")


def test_esc_fecha_sem_colar(expansor, teclado):
    teclado.digitar(";senha")
    assert teclado.apertar("esc") is False
    assert mensagens(expansor, "fechar") and teclado.enviadas == []
    assert teclado.apertar("enter") is True, "com a lista fechada o Enter volta ao normal"


def test_ponto_e_virgula_no_meio_do_texto_nao_abre_a_lista(expansor, teclado):
    teclado.digitar("ok;senha")
    assert not expansor.visivel


def test_trocar_de_janela_cancela(expansor, teclado, janela_ativa):
    teclado.digitar(";sen")
    janela_ativa.atual = 2
    teclado.digitar("h")
    assert not expansor.visivel


def test_nao_age_dentro_do_proprio_painel(expansor, teclado, janela_ativa):
    janela_ativa.atual = janela_ativa.PAINEL
    teclado.digitar(";senha")
    assert not expansor.visivel


def test_atalho_que_nao_existe_e_anotado_para_o_relatorio(expansor, teclado):
    teclado.digitar(";boleto ")
    assert mensagens(expansor, "sem_resultado") == [("sem_resultado", "boleto")]


def test_erro_interno_nunca_trava_o_teclado(teclado, janela_ativa, dados):
    def cfg_quebrada():
        raise ValueError("config estragada")
    e = Expansor(teclado, lambda: RESPOSTAS, cfg_quebrada, queue.Queue(), janela=janela_ativa)
    e.iniciar()
    assert teclado.digitar(";a") == [True, True]
    assert "config estragada" in (dados / "erro_painel.log").read_text(encoding="utf-8")


def test_avisa_quando_o_jogo_pode_ter_barrado_a_colagem(expansor, teclado, monkeypatch):
    monkeypatch.setattr(modulo, "jogo_aberto", lambda _processo: True)
    teclado.digitar(";senha")
    teclado.apertar("tab")
    assert terminou(expansor)
    assert "use Ctrl+V" in mensagens(expansor, "aviso")[0][1]


# ----- melhorar, sugerir e resumir -----------------------------------------
def test_melhorar_mostra_a_previa_e_o_enter_cola_no_lugar(expansor, teclado, area):
    area.selecionado = "texto ruim"
    assert teclado.atalho("ctrl", "f10") is False
    assert terminou(expansor)
    _, _, texto, _, tudo, ident = mensagens(expansor, "melhorar_rascunho")[0]
    assert (texto, tudo) == ("texto ruim", False)
    assert area.texto == "o que estava copiado antes", "devolve o que a pessoa tinha copiado"

    assert expansor.melhoria_pronta(ident, "texto bom", None) == "previa"
    assert teclado.apertar("enter") is False
    assert terminou(expansor)
    assert area.texto == "texto bom" and teclado.enviadas[-1] == "ctrl+v"


def test_sem_selecao_melhora_o_campo_inteiro(expansor, teclado, area):
    area.campo = "o rascunho todo"
    teclado.atalho("ctrl", "f10")
    assert terminou(expansor)
    _, _, texto, _, tudo, _ = mensagens(expansor, "melhorar_rascunho")[0]
    assert (texto, tudo) == ("o rascunho todo", True)


def test_enter_antes_de_a_ia_responder_cola_assim_que_chegar(expansor, teclado, area):
    ident = expansor.iniciar_melhoria(1, False)
    assert teclado.apertar("enter") is False
    assert expansor.melhoria_pronta(ident, "chegou", None) == "colado"
    assert terminou(expansor)
    assert area.texto == "chegou"


def test_resposta_da_ia_que_chega_depois_do_esc_e_ignorada(expansor, teclado):
    ident = expansor.iniciar_melhoria(1, False)
    teclado.apertar("esc")
    assert expansor.melhoria_pronta(ident, "tarde demais", None) == "velha"
    assert teclado.enviadas == []


def test_sugerir_exige_a_mensagem_selecionada(expansor, teclado, area):
    area.campo = "a página inteira"
    teclado.atalho("ctrl", "f11")
    assert terminou(expansor)
    assert "ctrl+a" not in teclado.enviadas, "a página inteira traria texto que não é do jogador"
    assert "Selecione a mensagem" in mensagens(expansor, "aviso")[0][1]


def test_sugestao_escolhida_com_a_seta_e_colada_e_conta_o_uso(expansor, teclado, area):
    ident = expansor.iniciar_melhoria(1, False, "sugerir")
    opcoes = [{"texto": t, "html": None, "usos": [t]} for t in ("primeira", "segunda")]
    assert expansor.sugestao_pronta(ident, opcoes) == "previa"
    teclado.apertar("down")
    teclado.apertar("enter")
    assert terminou(expansor)
    assert area.texto == "segunda"
    assert (usos_de("primeira"), usos_de("segunda")) == (0, 1)


# ----- com a extensão do Chrome --------------------------------------------
def extensao_responde(ponte, resposta):
    """Faz o papel da extensão: pega um pedido e responde. A lista devolvida recebe o pedido."""
    recebidos = []

    def extensao():
        pedido = ponte.esperar_pedido(5)
        recebidos.append(pedido)
        ponte.responder(pedido["id"], resposta)
    threading.Thread(target=extensao, daemon=True).start()
    assert esperar(ponte.conectada)
    return recebidos


def test_com_a_extensao_cola_sem_simular_teclas(expansor, teclado, ponte):
    recebidos = extensao_responde(ponte, {"ok": True})
    teclado.digitar(";senha")
    teclado.apertar("enter")
    assert terminou(expansor)
    assert teclado.enviadas == []
    assert (recebidos[0]["acao"], recebidos[0]["apagar"]) == ("colar", ";senha")
    assert usos_de("senha") == 1


def test_se_a_extensao_nao_consegue_colar_volta_ao_teclado(expansor, teclado, ponte):
    extensao_responde(ponte, {"ok": False})
    teclado.digitar(";senha")
    teclado.apertar("tab")
    assert terminou(expansor)
    assert teclado.enviadas[-1] == "ctrl+v"


def test_resumo_usa_o_texto_da_pagina_lido_pela_extensao(expansor, teclado, ponte):
    extensao_responde(ponte, {"ok": True, "pagina": "TICKET #1", "selecao": ""})
    teclado.atalho("ctrl", "f8")
    assert terminou(expansor)
    assert mensagens(expansor, "resumir_ticket")[0][2] == "TICKET #1"
    assert teclado.enviadas == []
