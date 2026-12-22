"""Área de transferência do Windows (Win32 via ctypes), com texto simples e HTML.

Fora do Windows só copia, usando pbcopy, xclip ou xsel.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from typing import Any

from .ambiente import IS_WIN
from .erros import registrar_erro

_WIN_CB: dict[str, Any] = {}


def _win_cb():
    """Prepara as chamadas da API do Windows para o clipboard (uma única vez)."""
    if not _WIN_CB:
        import ctypes
        from ctypes import wintypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        u.OpenClipboard.argtypes = [wintypes.HWND]
        u.OpenClipboard.restype = wintypes.BOOL
        u.CloseClipboard.restype = wintypes.BOOL
        u.EmptyClipboard.restype = wintypes.BOOL
        u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        u.SetClipboardData.restype = wintypes.HANDLE
        u.GetClipboardData.argtypes = [wintypes.UINT]
        u.GetClipboardData.restype = wintypes.HANDLE
        k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k.GlobalAlloc.restype = wintypes.HGLOBAL
        k.GlobalLock.argtypes = [wintypes.HGLOBAL]
        k.GlobalLock.restype = wintypes.LPVOID
        k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        k.GlobalFree.argtypes = [wintypes.HGLOBAL]
        k.GlobalSize.argtypes = [wintypes.HGLOBAL]
        k.GlobalSize.restype = ctypes.c_size_t
        u.GetClipboardSequenceNumber.restype = wintypes.DWORD
        u.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        u.RegisterClipboardFormatW.restype = wintypes.UINT
        _WIN_CB.update(ctypes=ctypes, u=u, k=k)
    return _WIN_CB["ctypes"], _WIN_CB["u"], _WIN_CB["k"]


def _win_abrir_clipboard(u) -> bool:
    for _ in range(40):  # outro programa pode estar usando o clipboard por instantes
        if u.OpenClipboard(None):
            return True
        time.sleep(0.025)
    return False


def _montar_cf_html(fragmento: str) -> bytes:
    """Monta o formato 'HTML Format' do clipboard do Windows (cabeçalho com offsets em bytes)."""
    pre = b"<html><body><!--StartFragment-->"
    frag = fragmento.encode("utf-8")
    pos = b"<!--EndFragment--></body></html>"
    cab = "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
    n = len(cab.format(0, 0, 0, 0).encode("ascii"))
    ini_frag = n + len(pre)
    fim_frag = ini_frag + len(frag)
    fim_html = fim_frag + len(pos)
    return cab.format(n, fim_html, ini_frag, fim_frag).encode("ascii") + pre + frag + pos + b"\x00"


def _win_colocar(ctypes, u, k, formato: int, dados: bytes) -> bool:
    h = k.GlobalAlloc(0x0002, len(dados))  # GMEM_MOVEABLE
    if not h:
        return False
    p = k.GlobalLock(h)
    if not p:
        k.GlobalFree(h)
        return False
    ctypes.memmove(p, dados, len(dados))
    k.GlobalUnlock(h)
    if not u.SetClipboardData(formato, h):
        k.GlobalFree(h)
        return False
    return True


def copiar_para_clipboard(texto: str, tk_root=None, html: str | None = None) -> bool:
    """Copia texto (Unicode completo) e, se informado, também a versão HTML."""
    if IS_WIN:
        try:
            ctypes, u, k = _win_cb()
            dados = texto.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16le") + b"\x00\x00"
            if not _win_abrir_clipboard(u):
                return False
            try:
                u.EmptyClipboard()
                if not _win_colocar(ctypes, u, k, 13, dados):  # CF_UNICODETEXT
                    return False
                if html:
                    try:
                        formato = u.RegisterClipboardFormatW("HTML Format")
                        if formato:
                            _win_colocar(ctypes, u, k, formato, _montar_cf_html(html))
                    except Exception:
                        registrar_erro("clipboard HTML")  # o texto simples já foi copiado
                return True
            finally:
                u.CloseClipboard()
        except Exception:
            registrar_erro("copiar_para_clipboard (Windows)")
    elif sys.platform == "darwin":
        try:
            p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            p.communicate(input=texto.encode("utf-8"))
            return p.returncode == 0
        except Exception:
            pass
    else:
        for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "-b", "-i"]):
            try:
                p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
                p.communicate(input=texto.encode("utf-8"))
                if p.returncode == 0:
                    return True
            except Exception:
                continue
    if tk_root is not None:
        try:
            tk_root.clipboard_clear()
            tk_root.clipboard_append(texto)
            tk_root.update()
            return True
        except Exception:
            pass
    return False


def ler_clipboard() -> str | None:
    """Lê o texto atual do clipboard (para restaurar depois). None se não for texto."""
    if not IS_WIN:
        return None
    try:
        ctypes, u, k = _win_cb()
        if not _win_abrir_clipboard(u):
            return None
        try:
            h = u.GetClipboardData(13)
            if not h:
                return None
            p = k.GlobalLock(h)
            if not p:
                return None
            try:
                return ctypes.wstring_at(p).replace("\r\n", "\n")
            finally:
                k.GlobalUnlock(h)
        finally:
            u.CloseClipboard()
    except Exception:
        return None


def numero_sequencia_clipboard() -> int:
    """Muda toda vez que algo é copiado (serve para saber se o Ctrl+C realmente copiou)."""
    if not IS_WIN:
        return 0
    try:
        _, u, _ = _win_cb()
        return int(u.GetClipboardSequenceNumber())
    except Exception:
        return 0


def _extrair_fragmento_cf_html(dados: bytes) -> str | None:
    """Tira do formato 'HTML Format' do Windows só o trecho copiado (StartFragment..EndFragment)."""
    dados = dados.rstrip(b"\x00")
    try:
        ini = int(re.search(rb"StartFragment:(\d+)", dados).group(1))  # type: ignore
        fim = int(re.search(rb"EndFragment:(\d+)", dados).group(1))    # type: ignore
        if 0 < ini < fim <= len(dados):
            return dados[ini:fim].decode("utf-8", "replace")
    except Exception:
        pass
    texto = dados.decode("utf-8", "replace")
    m = re.search(r"<!--StartFragment-->(.*)<!--EndFragment-->", texto, re.S)
    return m.group(1) if m else None


def ler_clipboard_html() -> str | None:
    """HTML do que está copiado (com negrito e parágrafos), se o programa de origem fornecer."""
    if not IS_WIN:
        return None
    try:
        ctypes, u, k = _win_cb()
        formato = u.RegisterClipboardFormatW("HTML Format")
        if not formato or not _win_abrir_clipboard(u):
            return None
        try:
            h = u.GetClipboardData(formato)
            if not h:
                return None
            p = k.GlobalLock(h)
            if not p:
                return None
            try:
                dados = ctypes.string_at(p, k.GlobalSize(h))
            finally:
                k.GlobalUnlock(h)
        finally:
            u.CloseClipboard()
        return _extrair_fragmento_cf_html(dados)
    except Exception:
        registrar_erro("ler_clipboard_html")
        return None
