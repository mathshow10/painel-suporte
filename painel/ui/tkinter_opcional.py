"""Importa o Tkinter sem derrubar o programa quando o Python foi instalado sem ele."""
from __future__ import annotations

try:  # o tkinter pode estar ausente em instalações incompletas do Python
    import tkinter as tk
    from tkinter import messagebox, ttk
    TK_ERRO = ""
except Exception as _e:  # pragma: no cover
    tk = messagebox = ttk = None  # type: ignore
    TK_ERRO = str(_e)
