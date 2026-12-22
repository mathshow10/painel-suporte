"""Chamadas ao Gemini (com respostas falsas da API), escolha da resposta, casos parecidos, resumo e reporte."""
import json

import pytest
from falsos import RESPOSTAS

from painel import gemini, sugestoes, ticket
from painel.casos import aprender_caso, buscar_casos
from painel.respostas_padrao import RESPOSTAS_PADRAO
from painel.ticket import extrair_reporte, montar_reporte

CFG = {"gemini_api_key": "chave-de-teste", "gemini_modelos": ["modelo-a", "modelo-b"], "gemini_raciocinio": "minimal"}


# ----- Gemini --------------------------------------------------------------
def test_cota_esgotada_passa_para_o_proximo_modelo_e_pula_o_primeiro_na_vez_seguinte(api_gemini):
    api = api_gemini(429, "resposta", "outra")
    assert gemini.chamar_gemini("oi", CFG) == "resposta"
    assert gemini.chamar_gemini("oi", CFG) == "outra"
    assert api.modelos == ["modelo-a", "modelo-b", "modelo-b"]


def test_modelo_que_nao_aceita_nivel_de_raciocinio_e_chamado_de_novo_sem_ele(api_gemini):
    api = api_gemini(400, "resposta")
    assert gemini.chamar_gemini("oi", CFG) == "resposta"
    assert api.modelos == ["modelo-a", "modelo-a"]
    assert ["thinkingConfig" in p["corpo"]["generationConfig"] for p in api.pedidos] == [True, False]


def test_chave_recusada_nao_tenta_outros_modelos(api_gemini):
    api = api_gemini(403)
    with pytest.raises(RuntimeError, match="recusou a chave"):
        gemini.chamar_gemini("oi", CFG)
    assert len(api.pedidos) == 1


def test_cota_de_todos_os_modelos_esgotada_explica_o_motivo(api_gemini):
    api_gemini(429, 429)
    with pytest.raises(RuntimeError, match="cota gratuita"):
        gemini.chamar_gemini("oi", CFG)


def test_sem_chave_avisa_sem_usar_a_internet():
    with pytest.raises(RuntimeError, match="Falta a chave"):
        gemini.chamar_gemini("oi", {**CFG, "gemini_api_key": ""})


def test_dados_pessoais_nao_saem_do_computador_e_voltam_na_resposta(api_gemini):
    api = api_gemini("Enviamos o código para [EMAIL_1].")
    texto = gemini.melhorar_texto("mandei o codigo pra ana@exemplo.com", RESPOSTAS, CFG)
    assert texto == "Enviamos o código para ana@exemplo.com."
    assert "ana@exemplo.com" not in json.dumps(api.pedidos[0]["corpo"])


# ----- escolher a resposta -------------------------------------------------
def test_busca_local_so_responde_quando_tem_certeza():
    achadas = sugestoes.busca_local_confiante("esqueci minha senha e não consigo fazer login", RESPOSTAS)
    assert achadas and achadas[0]["atalho"] == "senha"
    assert sugestoes.busca_local_confiante("qual a senha? e cadê meu pagamento?", RESPOSTAS) is None
    assert sugestoes.busca_local_confiante("bom dia", RESPOSTAS) is None


def test_ia_escolhe_no_acervo_e_ignora_atalho_inventado(api_gemini):
    api_gemini('{"atalhos": ["inventado", "pagamento"], "combinar": []}')
    opcoes = sugestoes.sugerir_respostas("paguei e não caiu", RESPOSTAS, CFG)
    assert opcoes[0]["atalho"] == "pagamento"


def test_duas_perguntas_viram_uma_resposta_so(api_gemini):
    api_gemini('{"atalhos": ["senha"], "combinar": ["senha", "pagamento"]}')
    primeira = sugestoes.sugerir_respostas("perdi a senha e o pix não caiu", RESPOSTAS, CFG)[0]
    assert primeira["usos"] == ["senha", "pagamento"]
    assert "Esqueci minha senha" in primeira["resposta"] and "em análise" in primeira["resposta"]


def test_sem_resposta_pronta_a_ia_escreve_um_rascunho(api_gemini):
    api_gemini('{"atalhos": []}', "Olá!\n\nO evento começa às 20h.")
    rascunho = sugestoes.sugerir_respostas("que horas começa o evento xyz?", RESPOSTAS, {**CFG, "sugerir_wiki": False})[0]
    assert rascunho["atalho"] == "" and rascunho["resposta"] == "O evento começa às 20h."


def test_mensagem_de_bug_sempre_oferece_pedir_print():
    assert sugestoes.parece_bug("O jogo TRAVOU quando abri o mapa")
    assert sugestoes.parece_bug("não está funcionando o login")
    assert not sugestoes.parece_bug("Quero mudar meu e-mail de cadastro")
    opcoes = sugestoes.com_registro_bug([], "o mapa travou", RESPOSTAS_PADRAO)
    assert [o["atalho"] for o in opcoes] == ["pedirprint"]


# ----- casos parecidos -----------------------------------------------------
def test_acha_caso_parecido_nos_tickets_de_exemplo():
    achados = buscar_casos("comprei moedas na loja e não chegou nada no personagem")
    assert achados and achados[0]["sim"] > 0.3
    assert achados[0]["pergunta"].startswith("Comprei um pacote de moedas")


def test_resposta_aprovada_vira_caso_sem_dados_pessoais_e_sem_repetir():
    pergunta = "Meu mascote dourado sumiu depois da manutenção, contato ana@exemplo.com"
    resposta = "O mascote dourado some da lista até o próximo login. " * 4
    assert aprender_caso(pergunta, resposta)
    assert not aprender_caso(pergunta, resposta), "não guarda a mesma resposta duas vezes"
    caso = buscar_casos("o mascote dourado sumiu da minha lista")[0]
    assert caso["aprendida"] and "ana@exemplo.com" not in caso["pergunta"]


# ----- resumo e reporte ----------------------------------------------------
PAGINA = "TICKET #123456\nMENSAGEM ORIGINAL\nHeroi\n01/02/2030, 10:30\nO boss sumiu.\nRESPONDER"


def test_extrair_reporte_da_pagina_e_de_um_trecho():
    dados = extrair_reporte(PAGINA)
    assert (dados["ticket"], dados["jogador"], dados["mensagem"]) == ("123456", "Heroi", "O boss sumiu.")
    trecho = extrair_reporte("O boss não aparece mais.")
    assert (trecho["ticket"], trecho["mensagem"]) == ("", "O boss não aparece mais.")


def test_montar_reporte():
    assert montar_reporte({"ticket": "99999", "jogador": "Ana"}, " texto ") == "Ticket: 99999\nJogador: Ana\n\ntexto"


def test_resumo_sai_em_texto_corrido(api_gemini):
    api_gemini("**Pedido:** a jogadora quer o item de volta.\n- Mandou print.")
    assert ticket.resumir_ticket("texto do ticket", CFG) == "a jogadora quer o item de volta.\nMandou print."
