"""Contador de usos: com a mesma pontuação na busca, a resposta mais usada aparece primeiro."""
from __future__ import annotations

import json
import os
import threading

from . import ambiente
from .erros import registrar_erro

_USOS: dict[str, int] = {}
_USOS_CARREGADO = False
_USOS_LOCK = threading.Lock()


def _carregar_usos() -> None:
    global _USOS_CARREGADO
    if _USOS_CARREGADO:
        return
    _USOS_CARREGADO = True
    try:
        if os.path.exists(ambiente.ARQUIVO_USOS):
            with open(ambiente.ARQUIVO_USOS, encoding="utf-8") as f:
                dados = json.load(f)
            if isinstance(dados, dict):
                for k, v in dados.items():
                    if isinstance(v, int) and v > 0:
                        _USOS[str(k)] = v
    except Exception:
        registrar_erro("carregar usos_painel.json")


def usos_de(atalho: object) -> int:
    """Quantas vezes essa resposta já foi colada (0 se nunca)."""
    with _USOS_LOCK:
        _carregar_usos()
        return _USOS.get(str(atalho), 0)


def registrar_uso(atalho: object) -> None:
    """Soma 1 ao contador da resposta e grava (nunca derruba o programa)."""
    try:
        with _USOS_LOCK:
            _carregar_usos()
            chave = str(atalho)
            _USOS[chave] = _USOS.get(chave, 0) + 1
            tmp = ambiente.ARQUIVO_USOS + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(_USOS, f, ensure_ascii=False, indent=1)
            os.replace(tmp, ambiente.ARQUIVO_USOS)
    except Exception:
        registrar_erro("registrar_uso")
