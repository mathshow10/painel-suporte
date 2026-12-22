"""Respostas salvas pelo usuário: leitura, gravação segura e cópia diária.

Antes, um arquivo estragado (o PC desligou no meio da gravação) era lido como lista vazia, e o próximo Ctrl+F9 gravava
por cima, apagando tudo. Agora:

- a gravação é atômica: escreve num .tmp e troca de uma vez, então o arquivo nunca fica pela metade;
- dados/ ganha uma cópia por dia em dados/backups/AAAA-MM-DD/;
- o arquivo estragado é guardado ao lado (.estragado-...) e a cópia boa mais nova volta;
- sem cópia boa, o programa se recusa a salvar por cima e avisa.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from typing import Any

from . import ambiente
from .erros import anotar_no_log, registrar_erro
from .respostas_padrao import RESPOSTAS_PADRAO

DIAS_DE_BACKUP = 14

_CUSTOM_LOCK = threading.RLock()
_AVISO_CUSTOM = ""                       # aviso pendente para mostrar na janela
_ESTRAGADO_GUARDADO: dict[Any, str] = {}  # (tamanho, mtime) do estragado que já foi guardado -> caminho da cópia


class RespostasIlegiveis(Exception):
    """O arquivo de respostas personalizadas está estragado e não há cópia boa para voltar."""


def _gravar_json_seguro(caminho: str, dados: Any, indent: int = 2) -> None:
    """Grava num arquivo temporário e só então troca pelo original: ou fica o arquivo antigo, ou o novo inteiro."""
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=indent)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, caminho)


def _limpar_backups_antigos() -> None:
    try:
        dias = sorted(n for n in os.listdir(ambiente.PASTA_BACKUPS)
                      if re.fullmatch(r"\d{4}-\d{2}-\d{2}", n) and os.path.isdir(os.path.join(ambiente.PASTA_BACKUPS, n)))
        for n in dias[:-DIAS_DE_BACKUP] if DIAS_DE_BACKUP > 0 else []:
            shutil.rmtree(os.path.join(ambiente.PASTA_BACKUPS, n), ignore_errors=True)
    except OSError:
        pass


def fazer_backup_diario(hoje: str | None = None) -> str | None:
    """Copia os .json de dados/ para dados/backups/AAAA-MM-DD/ (uma vez por dia). Devolve a pasta criada
    ou None se a cópia de hoje já existia (ou se não deu para copiar; o erro vai para o log)."""
    hoje = hoje or time.strftime("%Y-%m-%d")
    destino = os.path.join(ambiente.PASTA_BACKUPS, hoje)
    if os.path.isdir(destino):
        return None
    parcial = destino + ".parcial"
    try:
        os.makedirs(ambiente.PASTA_BACKUPS, exist_ok=True)
        shutil.rmtree(parcial, ignore_errors=True)
        os.makedirs(parcial)
        for nome in os.listdir(ambiente.PASTA_DADOS):
            origem = os.path.join(ambiente.PASTA_DADOS, nome)
            if (os.path.isfile(origem) and nome.endswith(".json")
                    and origem != ambiente.ARQUIVO_WIKI_JOGO):          # o cache da wiki é grande e baixa de novo sozinho
                shutil.copy2(origem, os.path.join(parcial, nome))
        os.replace(parcial, destino)                          # a pasta do dia só aparece completa
        _limpar_backups_antigos()
        return destino
    except Exception:
        registrar_erro("backup diário de dados/")
        shutil.rmtree(parcial, ignore_errors=True)
        return None


def _ler_lista_json(caminho: str) -> list[dict[str, object]] | None:
    """A lista de respostas do arquivo, ou None se ele estiver estragado (vazio, cortado, formato errado)."""
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except Exception:
        return None
    if not isinstance(dados, list) or not all(isinstance(r, dict) for r in dados):
        return None
    return dados


def _backups_de_respostas() -> list[str]:
    """Cópias diárias do arquivo de respostas, da mais nova para a mais velha."""
    try:
        dias = sorted((n for n in os.listdir(ambiente.PASTA_BACKUPS) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", n)), reverse=True)
    except OSError:
        return []
    nome = os.path.basename(ambiente.ARQUIVO_CUSTOM)
    return [c for c in (os.path.join(ambiente.PASTA_BACKUPS, d, nome) for d in dias) if os.path.isfile(c)]


def _guardar_estragado() -> str:
    """Copia o arquivo estragado para o lado (uma vez por versão estragada). Devolve o caminho da cópia."""
    st = os.stat(ambiente.ARQUIVO_CUSTOM)
    marca = (st.st_size, st.st_mtime_ns)
    copia = _ESTRAGADO_GUARDADO.get(marca)
    if copia and os.path.exists(copia):
        return copia
    copia = ambiente.ARQUIVO_CUSTOM + ".estragado-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(ambiente.ARQUIVO_CUSTOM, copia)
    _ESTRAGADO_GUARDADO[marca] = copia
    return copia


def _recuperar_custom() -> list[dict[str, object]]:
    """O arquivo de respostas está estragado: guarda-o ao lado e volta a cópia diária boa mais nova."""
    global _AVISO_CUSTOM
    try:
        copia = _guardar_estragado()
    except Exception:
        registrar_erro("guardar respostas_custom_painel.json estragado")
        raise RespostasIlegiveis(
            "O arquivo de respostas personalizadas está estragado e não consegui fazer uma cópia dele, "
            f"então não mexi em nada.\n\nArquivo: {ambiente.ARQUIVO_CUSTOM}") from None
    nome_copia = os.path.basename(copia)
    for bk in _backups_de_respostas():
        dados = _ler_lista_json(bk)
        if dados is None:
            continue
        _gravar_json_seguro(ambiente.ARQUIVO_CUSTOM, dados)
        dia = os.path.basename(os.path.dirname(bk))
        _AVISO_CUSTOM = (f"O arquivo das suas respostas personalizadas estava estragado. Voltei a cópia de {dia} "
                         f"({len(dados)} respostas). Respostas salvas depois disso podem ter ficado de fora.\n\n"
                         f"O arquivo estragado ficou guardado em dados/ como {nome_copia}.")
        anotar_no_log(f"respostas_custom_painel.json estragado: guardado como {nome_copia}; voltou a cópia de {dia}")
        return dados
    _AVISO_CUSTOM = (f"O arquivo das suas respostas personalizadas está estragado e não achei uma cópia boa. "
                     f"Para não apagar nada, o painel não vai salvar respostas por cima dele.\n\n"
                     f"Ele ficou guardado em dados/ como {nome_copia}. Para começar uma lista nova, "
                     f"apague ou renomeie {os.path.basename(ambiente.ARQUIVO_CUSTOM)} em dados/.")
    anotar_no_log(f"respostas_custom_painel.json estragado e sem cópia boa: guardado como {nome_copia}")
    raise RespostasIlegiveis(_AVISO_CUSTOM)


def _ler_custom(estrito: bool = False) -> list[dict[str, object]]:
    """Respostas personalizadas. Com estrito=True (antes de gravar), um arquivo estragado sem cópia boa
    levanta RespostasIlegiveis em vez de virar lista vazia, para ninguém gravar por cima."""
    with _CUSTOM_LOCK:
        if not os.path.exists(ambiente.ARQUIVO_CUSTOM):
            return []
        dados = _ler_lista_json(ambiente.ARQUIVO_CUSTOM)
        if dados is not None:
            return dados
        try:
            return _recuperar_custom()
        except RespostasIlegiveis:
            if estrito:
                raise
            return []


def pegar_aviso_respostas() -> str:
    """Devolve (e limpa) o aviso pendente sobre o arquivo de respostas, para a janela mostrar."""
    global _AVISO_CUSTOM
    aviso, _AVISO_CUSTOM = _AVISO_CUSTOM, ""
    return aviso


def carregar_respostas() -> list[dict[str, object]]:
    """Banco padrão + respostas salvas pelo usuário (as do usuário têm prioridade)."""
    custom = _ler_custom()
    atalhos_custom = {c.get("atalho") for c in custom}
    base = [r for r in RESPOSTAS_PADRAO if r["atalho"] not in atalhos_custom]
    return base + custom


def salvar_resposta_custom(nova: dict[str, object]) -> None:
    """Grava a resposta (substitui a de mesmo atalho). Levanta RespostasIlegiveis se o arquivo estiver
    estragado e não houver cópia boa."""
    with _CUSTOM_LOCK:
        fazer_backup_diario()
        lista = [r for r in _ler_custom(estrito=True) if r.get("atalho") != nova.get("atalho")]
        lista.append(nova)
        _gravar_json_seguro(ambiente.ARQUIVO_CUSTOM, lista)


def remover_resposta_custom(atalho: str) -> bool:
    """Apaga a versão personalizada (se existir). Retorna True se removeu algo."""
    with _CUSTOM_LOCK:
        fazer_backup_diario()
        atual = _ler_custom(estrito=True)
        lista = [r for r in atual if r.get("atalho") != atalho]
        if len(lista) == len(atual):
            return False
        _gravar_json_seguro(ambiente.ARQUIVO_CUSTOM, lista)
        return True


def atalho_eh_custom(atalho: str) -> bool:
    return any(r.get("atalho") == atalho for r in _ler_custom())
