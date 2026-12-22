"""Registro de erros. Nada pode fechar o programa em silêncio: tudo vai para dados/erro_painel.log."""
from __future__ import annotations

import sys
import time
import traceback

from . import ambiente
from .ambiente import IS_WIN


def registrar_erro(contexto: str = "") -> None:
    """Grava o traceback atual em erro_painel.log."""
    try:
        with open(ambiente.ARQUIVO_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {contexto}\n")
            f.write(traceback.format_exc())
    except Exception:
        pass


def mostrar_mensagem_so(titulo: str, texto: str, erro: bool = True) -> None:
    """Caixa de mensagem que funciona mesmo sem tkinter (usa a API do Windows)."""
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, texto, titulo, 0x10 if erro else 0x40)
            return
        except Exception:
            pass
    try:
        print(f"\n[{titulo}]\n{texto}\n", file=sys.stderr)
        if sys.stdin and sys.stdin.isatty():
            input("Pressione Enter para fechar...")
    except Exception:
        pass


def anotar_no_log(texto: str) -> None:
    try:
        with open(ambiente.ARQUIVO_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {texto}\n")
    except Exception:
        pass
