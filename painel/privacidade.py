"""Tira dados pessoais dos textos antes de mandar para a IA ou de guardar no acervo."""
from __future__ import annotations

import re
from typing import Any, Callable

_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RE_NUMERO_LONGO = re.compile(r"\b\d{7,}\b")


def anonimizar(texto: str) -> tuple[str, dict[str, str]]:
    """Troca e-mails e números longos (telefone, documento) por marcadores antes de enviar à IA."""
    mapa: dict[str, str] = {}

    def trocar(prefixo: str) -> Callable[[Any], str]:
        def f(m) -> str:
            original = m.group(0)
            for marca, valor in mapa.items():
                if valor == original:
                    return marca
            marca = f"[{prefixo}_{len(mapa) + 1}]"
            mapa[marca] = original
            return marca
        return f

    texto = _RE_EMAIL.sub(trocar("EMAIL"), texto)
    texto = _RE_NUMERO_LONGO.sub(trocar("NUMERO"), texto)
    return texto, mapa


def mascarar_texto(t: str) -> str:
    t = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[EMAIL]", t)
    t = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "[IP]", t)
    return re.sub(r"\b\d{7,}\b", "[NUMERO]", t)
