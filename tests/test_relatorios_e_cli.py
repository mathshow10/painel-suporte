"""Configuração, contador de usos, relatórios e linha de comando."""
import json

import pytest
from falsos import RESPOSTAS

from painel import cli
from painel.configuracao import CONFIG_PADRAO, carregar_config, salvar_config
from painel.relatorios import gerar_lista_atalhos, registrar_busca_sem_resultado, resumir_buscas_sem_resultado
from painel.respostas_padrao import RESPOSTAS_PADRAO
from painel.usos import registrar_uso


@pytest.fixture
def rodar(monkeypatch, capsys):
    """Roda o programa como na linha de comando. Devolve o código de saída e o que foi impresso."""
    def _rodar(*args):
        monkeypatch.setattr("sys.argv", ["painel_suporte.py", *args])
        return cli.principal(), capsys.readouterr().out
    return _rodar


# ----- configuração --------------------------------------------------------
def test_config_guarda_so_o_que_tem_o_tipo_certo(dados):
    (dados / "config_painel.json").write_text(
        json.dumps({"max_sugestoes": 5, "gatilho": 1, "desconhecida": True}), encoding="utf-8")
    cfg = carregar_config()
    assert (cfg["max_sugestoes"], cfg["gatilho"]) == (5, CONFIG_PADRAO["gatilho"])
    assert "desconhecida" not in cfg


def test_config_estragada_volta_ao_padrao(dados):
    (dados / "config_painel.json").write_text("{metade", encoding="utf-8")
    assert carregar_config() == CONFIG_PADRAO


def test_config_salva_e_lida_de_novo():
    salvar_config({**CONFIG_PADRAO, "gatilho": ":"})
    assert carregar_config()["gatilho"] == ":"


def test_uso_fica_gravado(dados):
    registrar_uso("senha")
    registrar_uso("senha")
    assert json.loads((dados / "usos_painel.json").read_text(encoding="utf-8")) == {"senha": 2}


# ----- relatórios ----------------------------------------------------------
def test_relatorio_mostra_so_o_que_ainda_nao_tem_resposta():
    assert registrar_busca_sem_resultado("boleto vencido", "painel")
    assert not registrar_busca_sem_resultado("Boleto  Vencido", "painel"), "repetida em menos de um minuto"
    assert not registrar_busca_sem_resultado("ab", "painel"), "curta demais"
    assert registrar_busca_sem_resultado("pagamento", "painel")
    assert [g["termo"] for g in resumir_buscas_sem_resultado(RESPOSTAS)] == ["boleto vencido"]


def test_lista_de_atalhos_em_html_escapa_o_conteudo():
    resposta = {**RESPOSTAS[0], "titulo": "<script>alert(1)</script>"}
    with open(gerar_lista_atalhos([resposta], CONFIG_PADRAO), encoding="utf-8") as f:
        pagina = f.read()
    assert ";senha" in pagina and "1 respostas" in pagina
    assert "<script>alert(1)</script>" not in pagina


# ----- linha de comando ----------------------------------------------------
def test_listar_e_ajuda(rodar):
    codigo, saida = rodar("--listar")
    assert codigo == 0 and all(f";{r['atalho']} " in saida for r in RESPOSTAS_PADRAO)
    codigo, saida = rodar("--help")
    assert codigo == 0 and "--sem-expansor" in saida


def test_buscar_pela_linha_de_comando_copia_a_resposta(rodar, area):
    codigo, saida = rodar("esqueci", "senha", "--sem-final")
    assert codigo == 0 and area.texto in saida
    assert "**" not in area.texto


def test_buscar_o_que_nao_existe_devolve_erro(rodar, area):
    codigo, saida = rodar("zzzz")
    assert codigo == 1 and "Nenhuma resposta" in saida
    assert area.vezes == 0
