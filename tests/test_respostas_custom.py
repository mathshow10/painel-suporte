"""Testes da gravação segura das respostas personalizadas e da cópia diária de dados/."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import painel_suporte as p  # noqa: E402


@pytest.fixture
def dados(tmp_path, monkeypatch):
    """Aponta dados/ para uma pasta temporária e zera o estado guardado entre testes."""
    pasta = tmp_path / "dados"
    pasta.mkdir()
    monkeypatch.setattr(p, "PASTA_DADOS", str(pasta))
    monkeypatch.setattr(p, "PASTA_BACKUPS", str(pasta / "backups"))
    monkeypatch.setattr(p, "ARQUIVO_CUSTOM", str(pasta / "respostas_custom_painel.json"))
    monkeypatch.setattr(p, "ARQUIVO_LOG", str(pasta / "erro_painel.log"))
    monkeypatch.setattr(p, "ARQUIVO_WIKI_RB", str(pasta / "wiki_jogo_cache.json"))
    monkeypatch.setattr(p, "_AVISO_CUSTOM", "")
    monkeypatch.setattr(p, "_ESTRAGADO_GUARDADO", {})
    return pasta


def _resposta(atalho, texto="oi"):
    return {"atalho": atalho, "titulo": atalho, "categoria": "Personalizadas", "resposta": texto}


def _gravar_backup(pasta, dia, conteudo):
    d = pasta / "backups" / dia
    d.mkdir(parents=True)
    (d / "respostas_custom_painel.json").write_text(conteudo, encoding="utf-8")


def test_salvar_grava_e_substitui_mesmo_atalho_sem_deixar_tmp(dados):
    p.salvar_resposta_custom(_resposta("a", "1"))
    p.salvar_resposta_custom(_resposta("b"))
    p.salvar_resposta_custom(_resposta("a", "2"))
    lista = json.loads((dados / "respostas_custom_painel.json").read_text(encoding="utf-8"))
    assert [(r["atalho"], r["resposta"]) for r in lista] == [("b", "oi"), ("a", "2")]
    assert not (dados / "respostas_custom_painel.json.tmp").exists()


def test_arquivo_estragado_sem_copia_nao_e_gravado_por_cima(dados):
    arq = dados / "respostas_custom_painel.json"
    arq.write_text('[{"atalho": "a", "resposta": "metade', encoding="utf-8")   # gravação cortada no meio
    antes = arq.read_bytes()
    with pytest.raises(p.RespostasIlegiveis):
        p.salvar_resposta_custom(_resposta("nova"))
    assert arq.read_bytes() == antes                       # nada foi apagado
    copias = [f for f in os.listdir(dados) if ".estragado-" in f]
    assert len(copias) == 1 and (dados / copias[0]).read_bytes() == antes
    assert "estragado" in p.pegar_aviso_respostas()
    # a janela continua abrindo (só com as respostas padrão) e não cria outra cópia do mesmo arquivo
    assert p.carregar_respostas() == p.RESPOSTAS_PADRAO
    assert len([f for f in os.listdir(dados) if ".estragado-" in f]) == 1


def test_remover_em_arquivo_estragado_tambem_nao_grava(dados):
    arq = dados / "respostas_custom_painel.json"
    arq.write_text("", encoding="utf-8")                   # arquivo zerado (PC desligou)
    with pytest.raises(p.RespostasIlegiveis):
        p.remover_resposta_custom("a")
    assert arq.read_text(encoding="utf-8") == ""


def test_arquivo_estragado_volta_a_copia_boa_mais_nova(dados):
    _gravar_backup(dados, "2026-12-13", json.dumps([_resposta("velha")]))
    _gravar_backup(dados, "2026-12-14", json.dumps([_resposta("a"), _resposta("b")]))
    _gravar_backup(dados, "2026-12-15", "{estragado")      # a cópia de hoje pegou o arquivo já estragado
    arq = dados / "respostas_custom_painel.json"
    arq.write_text("{estragado", encoding="utf-8")
    assert [r["atalho"] for r in p._ler_custom()] == ["a", "b"]
    assert [r["atalho"] for r in json.loads(arq.read_text(encoding="utf-8"))] == ["a", "b"]
    assert any(".estragado-" in f for f in os.listdir(dados))
    aviso = p.pegar_aviso_respostas()
    assert "2026-12-14" in aviso and p.pegar_aviso_respostas() == ""
    p.salvar_resposta_custom(_resposta("c"))               # depois de recuperar, salvar volta a funcionar
    assert [r["atalho"] for r in json.loads(arq.read_text(encoding="utf-8"))] == ["a", "b", "c"]


def test_formato_errado_conta_como_estragado(dados):
    (dados / "respostas_custom_painel.json").write_text('{"atalho": "a"}', encoding="utf-8")
    with pytest.raises(p.RespostasIlegiveis):
        p._ler_custom(estrito=True)


def test_backup_diario_uma_vez_por_dia_so_json_e_sem_cache_da_wiki(dados):
    (dados / "respostas_custom_painel.json").write_text("[]", encoding="utf-8")
    (dados / "config_painel.json").write_text("{}", encoding="utf-8")
    (dados / "erro_painel.log").write_text("log", encoding="utf-8")
    (dados / "wiki_jogo_cache.json").write_text("{}", encoding="utf-8")
    destino = p.fazer_backup_diario("2026-12-15")
    assert destino and sorted(os.listdir(destino)) == ["config_painel.json", "respostas_custom_painel.json"]
    assert p.fazer_backup_diario("2026-12-15") is None    # segunda vez no mesmo dia não faz nada
    assert not any(n.endswith(".parcial") for n in os.listdir(dados / "backups"))


def test_backup_diario_guarda_so_os_ultimos_dias(dados, monkeypatch):
    monkeypatch.setattr(p, "DIAS_DE_BACKUP", 3)
    (dados / "respostas_custom_painel.json").write_text("[]", encoding="utf-8")
    for dia in range(1, 7):
        p.fazer_backup_diario(f"2026-12-{dia:02d}")
    assert sorted(os.listdir(dados / "backups")) == ["2026-12-04", "2026-12-05", "2026-12-06"]


def test_salvar_faz_a_copia_do_dia_antes_de_gravar(dados):
    arq = dados / "respostas_custom_painel.json"
    arq.write_text(json.dumps([_resposta("antiga")]), encoding="utf-8")
    p.salvar_resposta_custom(_resposta("nova"))
    dias = os.listdir(dados / "backups")
    assert len(dias) == 1
    copia = json.loads((dados / "backups" / dias[0] / "respostas_custom_painel.json").read_text(encoding="utf-8"))
    assert [r["atalho"] for r in copia] == ["antiga"]
