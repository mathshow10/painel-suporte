"""Gravação segura das respostas personalizadas e cópia diária de dados/."""
import json
import os

import pytest

from painel import acervo
from painel.acervo import (
    RespostasIlegiveis,
    carregar_respostas,
    fazer_backup_diario,
    pegar_aviso_respostas,
    remover_resposta_custom,
    salvar_resposta_custom,
)
from painel.respostas_padrao import RESPOSTAS_PADRAO


@pytest.fixture
def arquivo(dados):
    return dados / "respostas_custom_painel.json"


def resposta(atalho, texto="oi"):
    return {"atalho": atalho, "titulo": atalho, "categoria": "Personalizadas", "resposta": texto}


def atalhos_em(caminho):
    return [r["atalho"] for r in json.loads(caminho.read_text(encoding="utf-8"))]


def copias_do_estragado(dados):
    return [f for f in os.listdir(dados) if ".estragado-" in f]


def gravar_backup(dados, dia, conteudo):
    pasta = dados / "backups" / dia
    pasta.mkdir(parents=True)
    (pasta / "respostas_custom_painel.json").write_text(conteudo, encoding="utf-8")


def test_salvar_grava_e_substitui_mesmo_atalho_sem_deixar_tmp(dados, arquivo):
    salvar_resposta_custom(resposta("a", "1"))
    salvar_resposta_custom(resposta("b"))
    salvar_resposta_custom(resposta("a", "2"))
    lista = json.loads(arquivo.read_text(encoding="utf-8"))
    assert [(r["atalho"], r["resposta"]) for r in lista] == [("b", "oi"), ("a", "2")]
    assert not (dados / "respostas_custom_painel.json.tmp").exists()


def test_resposta_personalizada_substitui_a_padrao_e_remover_traz_a_padrao_de_volta():
    padrao = RESPOSTAS_PADRAO[0]
    salvar_resposta_custom(resposta(padrao["atalho"], "do meu jeito"))
    da_lista = [r for r in carregar_respostas() if r["atalho"] == padrao["atalho"]]
    assert [r["resposta"] for r in da_lista] == ["do meu jeito"]
    remover_resposta_custom(padrao["atalho"])
    assert carregar_respostas() == RESPOSTAS_PADRAO


def test_arquivo_estragado_sem_copia_nao_e_gravado_por_cima(dados, arquivo):
    arquivo.write_text('[{"atalho": "a", "resposta": "metade', encoding="utf-8")   # gravação cortada no meio
    antes = arquivo.read_bytes()
    with pytest.raises(RespostasIlegiveis):
        salvar_resposta_custom(resposta("nova"))
    assert arquivo.read_bytes() == antes                   # nada foi apagado
    copias = copias_do_estragado(dados)
    assert len(copias) == 1 and (dados / copias[0]).read_bytes() == antes
    assert "estragado" in pegar_aviso_respostas()
    # a janela continua abrindo (só com as respostas padrão) e não cria outra cópia do mesmo arquivo
    assert carregar_respostas() == RESPOSTAS_PADRAO
    assert len(copias_do_estragado(dados)) == 1


def test_remover_em_arquivo_estragado_tambem_nao_grava(arquivo):
    arquivo.write_text("", encoding="utf-8")               # arquivo zerado (o PC desligou)
    with pytest.raises(RespostasIlegiveis):
        remover_resposta_custom("a")
    assert arquivo.read_text(encoding="utf-8") == ""


def test_arquivo_estragado_volta_a_copia_boa_mais_nova(dados, arquivo):
    gravar_backup(dados, "2026-12-13", json.dumps([resposta("velha")]))
    gravar_backup(dados, "2026-12-14", json.dumps([resposta("a"), resposta("b")]))
    gravar_backup(dados, "2026-12-15", "{estragado")       # a cópia de hoje pegou o arquivo já estragado
    arquivo.write_text("{estragado", encoding="utf-8")
    assert [r["atalho"] for r in acervo._ler_custom()] == ["a", "b"]
    assert atalhos_em(arquivo) == ["a", "b"]
    assert copias_do_estragado(dados)
    assert "2026-12-14" in pegar_aviso_respostas() and pegar_aviso_respostas() == ""
    salvar_resposta_custom(resposta("c"))                  # depois de recuperar, salvar volta a funcionar
    assert atalhos_em(arquivo) == ["a", "b", "c"]


def test_formato_errado_conta_como_estragado(arquivo):
    arquivo.write_text('{"atalho": "a"}', encoding="utf-8")
    with pytest.raises(RespostasIlegiveis):
        acervo._ler_custom(estrito=True)


def test_backup_diario_uma_vez_por_dia_so_json_e_sem_cache_da_wiki(dados, arquivo):
    arquivo.write_text("[]", encoding="utf-8")
    (dados / "config_painel.json").write_text("{}", encoding="utf-8")
    (dados / "erro_painel.log").write_text("log", encoding="utf-8")
    (dados / "wiki_jogo_cache.json").write_text("{}", encoding="utf-8")
    destino = fazer_backup_diario("2026-12-15")
    assert destino and sorted(os.listdir(destino)) == ["config_painel.json", "respostas_custom_painel.json"]
    assert fazer_backup_diario("2026-12-15") is None       # segunda vez no mesmo dia não faz nada
    assert not any(n.endswith(".parcial") for n in os.listdir(dados / "backups"))


def test_backup_diario_guarda_so_os_ultimos_dias(dados, arquivo, monkeypatch):
    monkeypatch.setattr(acervo, "DIAS_DE_BACKUP", 3)
    arquivo.write_text("[]", encoding="utf-8")
    for dia in range(1, 7):
        fazer_backup_diario(f"2026-12-{dia:02d}")
    assert sorted(os.listdir(dados / "backups")) == ["2026-12-04", "2026-12-05", "2026-12-06"]


def test_salvar_faz_a_copia_do_dia_antes_de_gravar(dados, arquivo):
    arquivo.write_text(json.dumps([resposta("antiga")]), encoding="utf-8")
    salvar_resposta_custom(resposta("nova"))
    dias = os.listdir(dados / "backups")
    assert len(dias) == 1
    assert atalhos_em(dados / "backups" / dias[0] / "respostas_custom_painel.json") == ["antiga"]
