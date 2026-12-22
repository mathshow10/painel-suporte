"""Integração com o Windows: instância única, DPI, janela ativa, posição do cursor e bibliotecas que faltam."""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from . import ambiente
from .ambiente import IS_WIN
from .erros import registrar_erro


def jogo_aberto(nome: str) -> bool:
    """True se o processo do cliente do jogo (ex.: jogo.exe) estiver rodando. Com ele aberto, o anti-cheat
    barra as teclas simuladas (Ctrl+V/Enter) no Windows inteiro."""
    nome = (nome or "").strip().lower()
    if not IS_WIN or not nome:
        return False
    if not nome.endswith(".exe"):
        nome += ".exe"
    try:
        saida = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {nome}", "/NH", "/FO", "CSV"],
                               capture_output=True, text=True, errors="replace", timeout=3,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return nome in saida.lower()
    except Exception:
        return False


def importar_modulo(nome_import: str, nome_pip: str):
    """Importa uma biblioteca; se faltar, instala sozinha (só na primeira vez)."""
    import importlib
    try:
        return importlib.import_module(nome_import)
    except ImportError:
        pass
    print(f"Instalando a biblioteca '{nome_pip}' (só na primeira vez)...")
    kw: dict[str, Any] = {}
    if IS_WIN:
        kw["creationflags"] = 0x08000000  # sem piscar janela de console
    r = None
    for extra in (["--user"], []):  # tenta na pasta do usuário; se falhar, instalação normal
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check"] + extra + [nome_pip],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, **kw)
        if r.returncode == 0:
            break
    if r is None or r.returncode != 0:
        raise RuntimeError(f"Não consegui instalar a biblioteca '{nome_pip}':\n" + (r.stderr or r.stdout)[-600:])
    import site
    try:  # a pasta de pacotes do usuário pode não ter existido quando o Python iniciou
        for caminho in (site.getusersitepackages(), *site.getsitepackages()):
            if caminho and os.path.isdir(caminho) and caminho not in sys.path:
                sys.path.append(caminho)
    except Exception:
        pass
    importlib.invalidate_caches()
    return importlib.import_module(nome_import)


def importar_keyboard():
    return importar_modulo("keyboard", "keyboard")


def relancar_sem_console(args: list[str]) -> bool:
    """No Windows, reabre o programa com pythonw.exe (sem a janela preta do CMD)."""
    if not IS_WIN or "--console" in args:
        return False
    exe = sys.executable or ""
    if os.path.basename(exe).lower() != "python.exe":
        return False  # já está sem console (pythonw) ou é outro tipo de Python
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if not os.path.exists(pyw):
        return False
    try:
        subprocess.Popen([pyw, ambiente.SCRIPT] + list(args), cwd=ambiente.APP_DIR, close_fds=True,
                         creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | NEW_PROCESS_GROUP
        return True
    except Exception:
        registrar_erro("relancar_sem_console")
        return False


class JanelaWin:
    """Descobre qual janela está em primeiro plano (Windows)."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes
        self._ct, self._wt = ctypes, wintypes
        self.u = ctypes.windll.user32
        self.u.GetForegroundWindow.restype = wintypes.HWND
        self.u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self.u.GetWindowThreadProcessId.restype = wintypes.DWORD
        self.u.SetForegroundWindow.argtypes = [wintypes.HWND]
        self.u.IsIconic.argtypes = [wintypes.HWND]
        self.u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        self.pid = os.getpid()

    def foreground(self) -> int:
        return self.u.GetForegroundWindow() or 0

    def ativar(self, hwnd: int) -> None:
        """Traz a janela de volta ao primeiro plano (usado para colar o texto melhorado no ticket)."""
        try:
            if hwnd:
                if self.u.IsIconic(hwnd):
                    self.u.ShowWindow(hwnd, 9)  # SW_RESTORE
                self.u.SetForegroundWindow(hwnd)
        except Exception:
            registrar_erro("janela/ativar")

    def eh_do_app(self, hwnd: int) -> bool:
        """True se a janela pertence a este programa (ex.: a caixa de busca dele)."""
        if not hwnd:
            return False
        pid = self._wt.DWORD(0)
        self.u.GetWindowThreadProcessId(hwnd, self._ct.byref(pid))
        return pid.value == self.pid


class JanelaNula:
    def foreground(self) -> int:
        return 0

    def ativar(self, hwnd: int) -> None:
        pass

    def eh_do_app(self, hwnd: int) -> bool:
        return False


def posicao_cursor_texto() -> tuple[int, int, int] | None:
    """(x, y_topo, y_base) do cursor de texto da janela ativa, se o programa informar."""
    if not IS_WIN:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [(n, ctypes.c_long) for n in ("left", "top", "right", "bottom")]

        class GTI(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                        ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                        ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                        ("rcCaret", RECT)]

        u = ctypes.windll.user32
        info = GTI()
        info.cbSize = ctypes.sizeof(GTI)
        if not u.GetGUIThreadInfo(0, ctypes.byref(info)) or not info.hwndCaret:
            return None
        u.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        topo = wintypes.POINT(info.rcCaret.left, info.rcCaret.top)
        base = wintypes.POINT(info.rcCaret.left, info.rcCaret.bottom)
        u.ClientToScreen(info.hwndCaret, ctypes.byref(topo))
        u.ClientToScreen(info.hwndCaret, ctypes.byref(base))
        if base.y <= topo.y:
            return None
        return topo.x, topo.y, base.y
    except Exception:
        return None


def area_do_monitor(x: int, y: int, fallback: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """(esq, topo, dir, base) da área útil do monitor que contém o ponto (x, y)."""
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [(n, ctypes.c_long) for n in ("left", "top", "right", "bottom")]

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT),
                            ("dwFlags", wintypes.DWORD)]

            u = ctypes.windll.user32
            u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
            u.MonitorFromPoint.restype = wintypes.HANDLE
            u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
            hm = u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if hm and u.GetMonitorInfoW(hm, ctypes.byref(mi)):
                r = mi.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    return fallback


def botao_esquerdo_pressionado() -> bool:
    if not IS_WIN:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    except Exception:
        return False


_MUTEX_REF: list[Any] = []


def instancia_unica() -> bool:
    """Impede abrir duas cópias (as duas expandiriam o texto ao mesmo tempo)."""
    if not IS_WIN:
        return True
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        k.CreateMutexW.restype = ctypes.c_void_p
        h = k.CreateMutexW(None, False, "Local\\PainelSuporteExpansor")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            return False
        _MUTEX_REF.append(h)
    except Exception:
        pass
    return True


def ativar_dpi() -> None:
    """Texto nítido em telas com escala (125%, 150%...)."""
    if not IS_WIN:
        return
    try:
        import ctypes
        try:  # sem isto a barra de tarefas mostra o ícone do Python em vez do logo do programa
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PainelSuporte.Respostas")
        except Exception:
            pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
