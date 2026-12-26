"""Cartão dentro da página do ticket: leitura da conversa, sugestão, resumo e o que não pode acontecer sozinho."""
import json
import re
from pathlib import Path

import pytest
from falsos import RESPOSTAS, esperar

from painel import cartao, usos
from painel.cartao import MODOS_CARTAO, CartaoDoTicket, ler_ticket, montar_conversa, texto_para_resumo
from painel.configuracao import CONFIG_PADRAO

EXTENSAO = Path(__file__).parent.parent / "extensao_chrome"
CFG = {**CONFIG_PADRAO, "gemini_api_key": "chave-de-teste", "gemini_modelos": ["modelo-a"], "sugerir_wiki": False}
DUVIDA = "Que horas começa o festival das lanternas?"


def msg(texto, equipe=False, interna=False, anexos=0):
    return {"equipe": equipe, "interna": interna, "html": f"<p>{texto}</p>", "anexos": anexos, "data": "01/02/2030, 10:00"}


def ticket(*mensagens, **outros):
    return json.dumps({"id": "77", "titulo": "Dúvida", "status": "aberto", "mensagens": list(mensagens), **outros})


@pytest.fixture
def relogio(monkeypatch):
    class Relogio:
        agora = 1000.0

        def time(self):
            return self.agora
    r = Relogio()
    monkeypatch.setattr(cartao, "time", r)
    return r


def criar(**cfg):
    c = CartaoDoTicket(lambda: {**CFG, **cfg}, lambda: RESPOSTAS)

    def pedir(modo, texto, selecao=""):
        return c.atender(modo, {"ticket": texto, "selecao": selecao})

    def ate(texto, condicao):
        assert esperar(lambda: condicao(pedir("cartao", texto)))
        return pedir("cartao", texto)
    c.pedir, c.ate = pedir, ate
    return c


def pronta(estado):
    return estado["estado"] == "pronta"


# ----- leitura da conversa -------------------------------------------------
def test_nota_interna_fica_fora_da_sugestao_e_entra_marcada_no_resumo():
    t = ler_ticket(ticket(msg("perdi o mascote"), msg("suspeita de fraude", equipe=True, interna=True)))
    lido = montar_conversa(t)
    assert "fraude" not in lido["conversa"] + lido["busca"] and lido["respostas"] == 0
    assert not lido["equipe_por_ultimo"], "a nota interna não responde o jogador"
    assert "[NOTA INTERNA DA EQUIPE, 01/02/2030, 10:00]\nsuspeita de fraude" in texto_para_resumo(t)


def test_busca_usa_a_primeira_mensagem_e_o_que_o_jogador_disse_por_ultimo():
    lido = montar_conversa(ler_ticket(ticket(msg("primeira"), msg("antiga"), msg("resposta", True), msg("nova"), msg("mais nova"))))
    assert lido["busca"] == "primeira\nnova\nmais nova"
    assert lido["conversa"].count("[JOGADOR,") == 4 and lido["conversa"].count("[SUPORTE,") == 1


def test_conversa_enorme_guarda_o_comeco_e_o_fim():
    meio = [msg(f"numero {i} " + "x" * 1500) for i in range(20)]
    conversa = montar_conversa(ler_ticket(ticket(msg("o começo"), *meio, msg("o fim"))))["conversa"]
    assert "o começo" in conversa and conversa.endswith("o fim") and "cortadas" in conversa
    assert len(conversa) < cartao.MAX_CONVERSA + 500


def test_mensagem_so_com_anexo_diz_quantos_sao():
    assert "(anexos: 2)" in montar_conversa(ler_ticket(ticket(msg("", anexos=2))))["conversa"]


@pytest.mark.parametrize("texto", ["", "isto não é json", "[]", "null", '{"id": 1}', ticket(), '{"id": "1", "mensagens": [1]}'])
def test_formato_inesperado_so_esconde_o_cartao(texto):
    assert criar().pedir("cartao", texto) == {"mostrar": False}


def test_ticket_fechado_ou_cartao_desligado_nao_mostra_nada():
    assert criar().pedir("cartao", ticket(msg(DUVIDA), status="fechado")) == {"mostrar": False}
    assert criar(cartao_no_ticket=False).pedir("cartao", ticket(msg(DUVIDA))) == {"mostrar": False}


# ----- sugestão ------------------------------------------------------------
def test_consultar_o_cartao_nao_gasta_ia(api_gemini, relogio):
    api = api_gemini()
    c = criar()
    for _ in range(3):
        assert c.pedir("cartao", ticket(msg(DUVIDA)))["estado"] == "parada"
        relogio.agora += 40
    assert api.pedidos == []


def test_busca_local_com_certeza_aparece_sem_ia_e_sem_chave(api_gemini):
    api = api_gemini()
    estado = criar(gemini_api_key="").pedir("cartao", ticket(msg("esqueci minha senha e não consigo fazer login")))
    assert estado["estado"] == "pronta" and api.pedidos == []
    opcao = estado["opcoes"][0]
    assert opcao["texto"] == "Clique em Esqueci minha senha.\n\nPodemos ajudar em algo mais?"
    assert "<strong>Esqueci minha senha</strong>" in opcao["html"]


def test_conversa_em_andamento_vai_inteira_e_sem_dados_pessoais(api_gemini):
    api = api_gemini("Olá!\n\nConferimos o e-mail [EMAIL_1].")
    c = criar()
    conversa = ticket(msg("não recebo o código"), msg("qual é o e-mail?", True), msg("é ana@exemplo.com"))
    c.pedir("cartao_gerar", conversa)
    estado = c.ate(conversa, pronta)
    assert estado["opcoes"][0]["texto"].startswith("Conferimos o e-mail ana@exemplo.com.")
    enviado = json.dumps(api.pedidos[0]["corpo"], ensure_ascii=False)
    assert "não recebo o código" in enviado and "qual é o e-mail?" in enviado and "ana@exemplo.com" not in enviado


def test_outra_versao_entra_na_frente_e_a_antiga_continua(api_gemini):
    api_gemini("Primeira versão.", "Segunda versão.")
    c, t = criar(), ticket(msg(DUVIDA), msg("oi", True), msg("e aí?"))
    c.pedir("cartao_gerar", t)
    c.ate(t, pronta)
    c.pedir("cartao_gerar", t)
    textos = [o["texto"].split("\n")[0] for o in c.ate(t, pronta)["opcoes"]]
    assert textos == ["Segunda versão.", "Primeira versão."]


def test_mensagem_nova_descarta_a_sugestao_antiga(api_gemini):
    api_gemini("Resposta.")
    c, antes = criar(), ticket(msg(DUVIDA), msg("oi", True), msg("e aí?"))
    c.pedir("cartao_gerar", antes)
    c.ate(antes, pronta)
    assert c.pedir("cartao", ticket(msg(DUVIDA), msg("oi", True), msg("e aí?"), msg("já resolvi")))["opcoes"] == []


def test_nota_interna_nova_nao_apaga_a_sugestao(api_gemini):
    api_gemini("Resposta.")
    c, mensagens = criar(), [msg(DUVIDA), msg("oi", True), msg("e aí?")]
    c.pedir("cartao_gerar", ticket(*mensagens))
    c.ate(ticket(*mensagens), pronta)
    assert c.pedir("cartao", ticket(*mensagens, msg("ver com a equipe", True, interna=True)))["estado"] == "pronta"


def test_erro_da_ia_aparece_no_cartao(api_gemini):
    api_gemini(403)
    c, t = criar(), ticket(msg(DUVIDA))
    c.pedir("cartao_gerar", t)
    assert "recusou a chave" in c.ate(t, lambda e: e["estado"] == "erro")["aviso"]


def test_mensagem_de_bug_oferece_pedir_print_mesmo_na_busca_local():
    c = CartaoDoTicket(lambda: CFG, lambda: [*RESPOSTAS, {"atalho": "pedirprint", "titulo": "Print", "resposta": "Envie um print."}])
    estado = c.atender("cartao", {"ticket": ticket(msg("esqueci a senha e o login travou"))})
    assert estado["opcoes"][-1]["titulo"] == "Print" and len(estado["opcoes"]) > 1


def test_colar_conta_o_uso_da_resposta_certa():
    c, t = criar(), ticket(msg("esqueci minha senha e não consigo fazer login"))
    texto = c.pedir("cartao", t)["opcoes"][0]["texto"]
    for selecao in (texto, "outro texto", ""):
        c.pedir("cartao_usado", t, selecao)
    assert usos.usos_de("senha") == 1


# ----- sugestão automática -------------------------------------------------
AUTO = {"sugestao_automatica": True, "sugestao_automatica_espera_s": 60}


def test_automatica_espera_o_tempo_e_recomeca_se_voce_sair_do_ticket(api_gemini, relogio):
    api = api_gemini('{"atalhos": ["pagamento"]}')
    c, t = criar(**AUTO), ticket(msg(DUVIDA))
    assert c.pedir("cartao", t)["falta"] == 60
    relogio.agora += 30
    assert c.pedir("cartao", t)["falta"] == 30
    relogio.agora += cartao.LACUNA_S + 1
    assert c.pedir("cartao", t)["falta"] == 60
    assert api.pedidos == []
    for _ in range(2):
        relogio.agora += 30
        c.pedir("cartao", t)
    assert c.ate(t, pronta)["opcoes"][0]["titulo"] == "Pagamento pendente"
    assert len(api.pedidos) == 1


def test_automatica_nao_roda_se_a_equipe_falou_por_ultimo_nem_passa_do_limite(api_gemini, relogio):
    api = api_gemini()
    c = criar(**{**AUTO, "sugestao_automatica_espera_s": 0})
    assert "última mensagem é da equipe" in c.pedir("cartao", ticket(msg(DUVIDA), msg("resposta", True)))["aviso"]
    c = criar(**{**AUTO, "sugestao_automatica_espera_s": 0, "sugestao_automatica_max_hora": 0})
    assert c.pedir("cartao", ticket(msg(DUVIDA)))["estado"] == "parada"
    assert api.pedidos == []


def test_automatica_da_um_tempo_depois_de_erro(api_gemini, relogio):
    api = api_gemini(403)
    c, t = criar(**{**AUTO, "sugestao_automatica_espera_s": 0}), ticket(msg(DUVIDA))
    c.pedir("cartao", t)
    c.ate(t, lambda e: e["estado"] == "erro")
    assert len(api.pedidos) == 1


# ----- resumo --------------------------------------------------------------
def test_resumo_so_em_conversa_longa_e_avisa_quando_fica_antigo(api_gemini):
    api = api_gemini("O jogador perdeu o mascote.")
    c = criar(cartao_resumo_min_mensagens=3)
    assert not c.pedir("cartao", ticket(msg("a"), msg("b", True)))["pode_resumir"]
    mensagens = [msg("a"), msg("b", True), msg("c")]
    assert c.pedir("cartao_resumo", ticket(*mensagens))["pode_resumir"]
    estado = c.ate(ticket(*mensagens), lambda e: e["resumo"]["estado"] == "pronto")
    assert estado["resumo"] == {"estado": "pronto", "texto": "O jogador perdeu o mascote.", "antigo": False}
    c.pedir("cartao_resumo", ticket(*mensagens))
    assert len(api.pedidos) == 1, "o mesmo resumo não é pedido duas vezes"
    assert c.pedir("cartao", ticket(*mensagens, msg("d")))["resumo"]["antigo"]


def test_guarda_so_os_tickets_mais_recentes(relogio):
    c = criar()
    for i in range(cartao.MAX_TICKETS + 5):
        relogio.agora += 1
        c.pedir("cartao", ticket(msg(DUVIDA), id=str(i)))
    assert len(c._tickets) == cartao.MAX_TICKETS and "0" not in c._tickets


# ----- extensão ------------------------------------------------------------
def test_extensao_combina_com_o_painel_e_so_acessa_o_endereco_de_exemplo():
    manifesto = json.loads((EXTENSAO / "manifest.json").read_text(encoding="utf-8"))
    arquivos = [a for c in manifesto["content_scripts"] for a in c["js"]] + [manifesto["background"]["service_worker"]]
    fundo = (EXTENSAO / "background.js").read_text(encoding="utf-8")
    arquivos += re.findall(r'"([\w.]+\.js)"', re.search(r"importScripts\((.*?)\)", fundo).group(1))
    assert all((EXTENSAO / a).is_file() for a in arquivos)
    assert set(re.findall(r'"(cartao\w*)"', re.search(r"const MODOS_CARTAO = \{(.*?)\}", fundo).group(1))) == set(MODOS_CARTAO)
    enderecos = {e for a in EXTENSAO.glob("*.js*") for e in re.findall(r"https?://[\w.]+", a.read_text(encoding="utf-8"))}
    assert enderecos == {"https://tickets.exemplo.com", "http://127.0.0.1"}
