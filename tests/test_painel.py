"""Texto, busca no acervo e proteção de dados pessoais."""
from falsos import RESPOSTAS

from painel.busca import buscar_atalhos, filtrar_respostas, formatar_resposta_final
from painel.privacidade import anonimizar, mascarar_texto
from painel.respostas_padrao import RESPOSTAS_PADRAO
from painel.texto import (
    html_para_texto,
    remover_acentos,
    remover_moldura_ticket,
    sugerir_palavras_chave,
    sugerir_titulo,
    texto_para_html,
    texto_sem_marcacao,
)
from painel.usos import registrar_uso, usos_de


def atalhos(lista):
    return [r["atalho"] for r in lista]


# ----- texto ---------------------------------------------------------------
def test_remover_acentos():
    assert remover_acentos("  Ação ÇÃO ") == "acao cao"
    assert remover_acentos("") == ""


def test_texto_para_html_negrito_paragrafos_e_escape():
    html = texto_para_html("Olá **mundo**\n\n\n<b>x</b>")
    assert html == "<p>Olá <strong>mundo</strong></p><p></p><p>&lt;b&gt;x&lt;/b&gt;</p>"


def test_html_do_ticket_vai_e_volta_sem_perder_nada():
    texto = "Primeiro parágrafo com **negrito**.\n\nSegundo & último."
    assert html_para_texto(texto_para_html(texto)) == texto


def test_texto_sem_marcacao():
    assert texto_sem_marcacao("a **b** c") == "a b c"


def test_remover_moldura_tira_saudacao_assinatura_e_fecho():
    texto = "Olá, Fulano!\n\nSeu item foi devolvido.\n\nPodemos ajudar em algo mais?\n\nAtenciosamente,\nPainel de Suporte"
    assert remover_moldura_ticket(texto) == "Seu item foi devolvido."


def test_remover_moldura_mantem_o_conteudo_da_linha_da_saudacao():
    assert remover_moldura_ticket("Olá! Seu item foi devolvido.") == "Seu item foi devolvido."


def test_sugestoes_para_uma_resposta_nova():
    texto = "O **reembolso** cai em 5 dias. Se o reembolso atrasar, avise o suporte."
    assert sugerir_palavras_chave(texto, 1) == ["reembolso"]
    assert sugerir_titulo(texto) == "O reembolso cai em 5 dias."


# ----- busca ---------------------------------------------------------------
def test_buscar_atalhos_prioriza_atalho_exato_e_ignora_acento():
    assert atalhos(buscar_atalhos(RESPOSTAS, "SENHA")) == ["senha", "senhajogo"]
    assert atalhos(buscar_atalhos(RESPOSTAS, "cobrança")) == ["pagamento"]
    assert buscar_atalhos(RESPOSTAS, "") == []


def test_empate_na_busca_e_decidido_pelo_uso():
    assert atalhos(buscar_atalhos(RESPOSTAS, "sen")) == ["senha", "senhajogo"]
    registrar_uso("senhajogo")
    assert usos_de("senhajogo") == 1
    assert atalhos(buscar_atalhos(RESPOSTAS, "sen")) == ["senhajogo", "senha"]


def test_filtrar_respostas_por_categoria_e_termo():
    assert len(filtrar_respostas(RESPOSTAS, "", "Todas")) == 3
    assert atalhos(filtrar_respostas(RESPOSTAS, "", "Conta")) == ["senha", "senhajogo"]
    assert atalhos(filtrar_respostas(RESPOSTAS, "analise")) == ["pagamento"]


def test_formatar_resposta_final():
    assert formatar_resposta_final(RESPOSTAS[2]).endswith("em análise.\n\nPodemos ajudar em algo mais?")
    assert formatar_resposta_final(RESPOSTAS[2], "nenhum") == "Seu pagamento está em análise."


def test_respostas_padrao_tem_campos_obrigatorios_e_atalhos_unicos():
    for r in RESPOSTAS_PADRAO:
        for campo in ("atalho", "titulo", "categoria", "palavras_chave", "resposta"):
            assert r.get(campo), f"{r.get('atalho')} sem {campo}"
    todos = atalhos(RESPOSTAS_PADRAO)
    assert len(todos) == len(set(todos)), "atalhos duplicados"


# ----- dados pessoais ------------------------------------------------------
def test_anonimizar_troca_email_e_numero_longo_e_reaproveita_marcador():
    limpo, mapa = anonimizar("Meu email é a@b.com, de novo a@b.com e o CPF 12345678901.")
    assert "a@b.com" not in limpo and "12345678901" not in limpo
    assert limpo.count("[EMAIL_1]") == 2
    assert sorted(mapa.values()) == ["12345678901", "a@b.com"]


def test_anonimizar_nao_mexe_em_numero_curto():
    assert anonimizar("Ticket 123456") == ("Ticket 123456", {})


def test_mascarar_texto_antes_de_guardar():
    assert mascarar_texto("a@b.com de 10.0.0.1, tel 35999990000") == "[EMAIL] de [IP], tel [NUMERO]"
