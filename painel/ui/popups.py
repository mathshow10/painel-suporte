"""Janelinhas que aparecem perto do cursor sem tirar o foco da caixa de texto."""
from __future__ import annotations

import time
from typing import Any, Callable

from ..ambiente import IS_WIN
from ..configuracao import carregar_config
from ..erros import registrar_erro
from ..sistema import area_do_monitor, posicao_cursor_texto
from ..texto import NEGRITO
from .cores import POP_BG, POP_BG_SEL, POP_BORDA, POP_FG, POP_LINHA, POP_MUTED
from .tkinter_opcional import tk


def aplicar_noactivate(win) -> None:
    """Faz a janela não ativar ao aparecer/clicar, para a caixa de texto manter o foco."""
    if not IS_WIN:
        return
    try:
        import ctypes
        from ctypes import wintypes
        win.update_idletasks()
        u = ctypes.windll.user32
        u.GetParent.argtypes, u.GetParent.restype = [wintypes.HWND], wintypes.HWND
        u.GetWindowLongW.argtypes, u.GetWindowLongW.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_long
        u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u.SetWindowLongW.restype = ctypes.c_long
        hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
        estilo = u.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        u.SetWindowLongW(hwnd, -20, estilo | 0x08000000)  # WS_EX_NOACTIVATE
    except Exception:
        registrar_erro("aplicar_noactivate")


def estilizar_popup(win, opacidade: float = 0.93) -> None:
    """Transparência leve, cantos arredondados, borda fininha e sombra (Windows 11; no 10 só a transparência)."""
    try:
        win.attributes("-alpha", opacidade)
    except Exception:
        pass
    if not IS_WIN:
        return
    try:
        import ctypes
        from ctypes import wintypes
        win.update_idletasks()
        u = ctypes.windll.user32
        u.GetParent.argtypes, u.GetParent.restype = [wintypes.HWND], wintypes.HWND
        hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

        def atributo(codigo: int, valor: int) -> None:
            v = ctypes.c_int(valor)
            dwm.DwmSetWindowAttribute(hwnd, codigo, ctypes.byref(v), 4)

        r, g, b = (int(POP_BORDA[i:i + 2], 16) for i in (1, 3, 5))
        atributo(20, 1)                       # DWMWA_USE_IMMERSIVE_DARK_MODE
        atributo(33, 2)                       # DWMWA_WINDOW_CORNER_PREFERENCE = arredondado
        atributo(34, r | (g << 8) | (b << 16))  # DWMWA_BORDER_COLOR (cinza discreto)

        class MARGENS(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int), ("b", ctypes.c_int), ("c", ctypes.c_int), ("d", ctypes.c_int)]
        dwm.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.c_void_p]
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGENS(1, 1, 1, 1)))   # liga a sombra suave
    except Exception:
        registrar_erro("estilizar_popup")


class _PopupBase:
    """Janelinha sem borda, sem roubar o foco, que aparece perto do cursor (suavemente)."""

    def __init__(self, root) -> None:
        self.root = root
        self.visivel = False
        self.desde = 0.0
        self.ancora: Any = (0, 0, False, (0, 0, 0, 0))
        try:
            self.opacidade = min(1.0, max(0.6, float(carregar_config().get("popup_opacidade", 0.92))))
        except Exception:
            self.opacidade = 0.92
        w = self.win = tk.Toplevel(root)
        w.withdraw()
        w.overrideredirect(True)
        try:
            w.attributes("-topmost", True)
        except Exception:
            pass
        w.configure(bg=POP_BORDA)
        self.interno = tk.Frame(w, bg=POP_BG)
        self.interno.pack(fill="both", expand=True, padx=1, pady=1)

    def _finalizar(self) -> None:
        aplicar_noactivate(self.win)
        estilizar_popup(self.win, self.opacidade)

    def _ancora(self, w: int, h: int):
        pos = posicao_cursor_texto()
        if pos:
            x, topo, base = pos
        else:  # muitos navegadores não informam o cursor: usa a posição do mouse
            mx, my = self.root.winfo_pointerxy()
            x, topo, base = mx, my - 6, my + 20
        tela = (0, 0, self.win.winfo_screenwidth(), self.win.winfo_screenheight())
        esq, topo_a, dir_, base_a = area_do_monitor(x, topo, tela)   # monitor ONDE está o cursor
        x = max(esq, min(x, dir_ - w - 8))
        acima = (base_a - base) < (h + 16)
        return x, (topo - 4 if acima else base + 4), acima, (esq, topo_a, dir_, base_a)

    def _posicionar(self) -> None:
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        if not self.visivel:
            self.ancora = self._ancora(w, h)
            self.desde = time.time()
        x, y_ref, acima, (_, topo_area, _, base_area) = self.ancora
        y = y_ref - h if acima else y_ref
        y = max(topo_area, min(y, base_area - h))   # nunca sai do monitor
        self.win.geometry(f"{w}x{h}+{x}+{y}")       # x/y podem ser negativos (monitor à esquerda)
        if not self.visivel:
            self.visivel = True
            self._surgir()

    def _surgir(self) -> None:
        alvo = self.opacidade
        try:
            self.win.attributes("-alpha", 0.0)
            self.win.deiconify()
            self.win.lift()

            def passo(i: int = 1) -> None:
                try:
                    self.win.attributes("-alpha", alvo * i / 4)
                    if i < 4 and self.visivel:
                        self.win.after(20, lambda: passo(i + 1))
                except Exception:
                    pass
            passo()
        except Exception:
            self.win.deiconify()
            self.win.lift()

    def fechar(self) -> None:
        if self.visivel:
            self.win.withdraw()
            self.visivel = False

    def contem_ponteiro(self) -> bool:
        px, py = self.root.winfo_pointerxy()
        x0, y0 = self.win.winfo_rootx(), self.win.winfo_rooty()
        return x0 <= px <= x0 + self.win.winfo_width() and y0 <= py <= y0 + self.win.winfo_height()


class PopupSugestoes(_PopupBase):
    """Lista de respostas (do ;atalho e do Ctrl+F11): linhas limpas, a marcada fica mais clara."""

    def __init__(self, root, ao_clicar: Callable[[int], None]) -> None:
        super().__init__(root)
        self.ao_clicar = ao_clicar
        self.itens: list[dict[str, str]] = []
        self.rotulos: list[tuple[tk.Label, tk.Label]] = []
        i = self.interno
        tk.Frame(i, width=520, height=1, bg=POP_BG).pack()        # largura mínima agradável
        self.lbl_topo = tk.Label(i, bg=POP_BG, fg=POP_MUTED, anchor="w", padx=14, pady=0, font=("Segoe UI", 8))
        self.lbl_topo.pack(fill="x", pady=(10, 4))
        self.area = tk.Frame(i, bg=POP_BG)
        self.area.pack(fill="x", padx=6)
        self.area.columnconfigure(1, weight=1)
        tk.Frame(i, height=1, bg=POP_LINHA).pack(fill="x", padx=14, pady=(6, 0))
        self.lbl_prev = tk.Label(i, bg=POP_BG, fg=POP_MUTED, anchor="w", justify="left", padx=14, pady=8,
                                 wraplength=500, font=("Segoe UI", 9))
        self.lbl_prev.pack(fill="x")
        self.lbl_dica = tk.Label(i, bg=POP_BG, fg=POP_MUTED, anchor="w", padx=14, pady=0, font=("Segoe UI", 8))
        self.lbl_dica.pack(fill="x", pady=(0, 10))
        self._finalizar()

    def mostrar(self, consulta: str, itens: list[dict[str, str]], indice: int, dica: str,
                topo: str | None = None, prefixo: str = ";") -> None:
        self.itens = itens
        self.lbl_topo.config(text=(topo or f";{consulta}   ·   {len(itens)} resposta(s)").strip())
        for filho in self.area.winfo_children():
            filho.destroy()
        self.rotulos = []
        for n, it in enumerate(itens):
            la = tk.Label(self.area, text=f"{prefixo}{it['atalho']}", bg=POP_BG, fg=POP_FG, anchor="nw",
                          font=("Segoe UI Semibold", 10), padx=10, pady=6, cursor="hand2")
            lt = tk.Label(self.area, text=it["titulo"], bg=POP_BG, fg=POP_MUTED, anchor="nw", justify="left",
                          wraplength=360, font=("Segoe UI", 10), padx=0, pady=6, cursor="hand2")
            la.grid(row=n, column=0, sticky="nsew")
            lt.grid(row=n, column=1, sticky="nsew", padx=(0, 4), ipadx=6)
            for wdg in (la, lt):
                wdg.bind("<ButtonRelease-1>", lambda ev, k=n: self.ao_clicar(k))
            self.rotulos.append((la, lt))
        self.lbl_dica.config(text=dica)
        self.selecionar(indice)
        self._posicionar()

    def selecionar(self, i: int) -> None:
        if not self.itens:
            return
        i = max(0, min(i, len(self.itens) - 1))
        for n, (la, lt) in enumerate(self.rotulos):
            ativo = n == i
            fundo = POP_BG_SEL if ativo else POP_BG
            la.config(bg=fundo, fg="#ffffff" if ativo else POP_FG)
            lt.config(bg=fundo, fg=POP_FG if ativo else POP_MUTED)
        self.lbl_prev.config(text=self.itens[i]["preview"] + "…")


def inserir_com_negrito(widget, texto: str) -> None:
    """Escreve o texto num tk.Text mostrando **trecho** em negrito (sem os asteriscos)."""
    widget.delete("1.0", "end")
    pos = 0
    for m in NEGRITO.finditer(texto):
        widget.insert("end", texto[pos:m.start()])
        widget.insert("end", m.group(1), "negrito")
        pos = m.end()
    widget.insert("end", texto[pos:])


class PopupMelhoria(_PopupBase):
    """Prévia de texto (melhorado, resumo...) perto do cursor, sem roubar o foco."""

    def __init__(self, root) -> None:
        super().__init__(root)
        i = self.interno
        self.lbl_topo = tk.Label(i, bg=POP_BG, fg=POP_MUTED, anchor="w", padx=14, pady=0, font=("Segoe UI", 8))
        self.lbl_topo.pack(fill="x", pady=(10, 0))
        self.txt = tk.Text(i, bg=POP_BG, fg=POP_FG, width=68, height=3, wrap="word", relief="flat", borderwidth=0,
                           highlightthickness=0, padx=14, pady=8, cursor="arrow", font=("Segoe UI", 10), takefocus=0,
                           spacing3=2)
        self.txt.tag_configure("negrito", font=("Segoe UI Semibold", 10), foreground="#ffffff")
        self.txt.pack(fill="x")
        tk.Frame(i, height=1, bg=POP_LINHA).pack(fill="x", padx=14)
        self.lbl_dica = tk.Label(i, bg=POP_BG, fg=POP_MUTED, anchor="w", padx=14, pady=0, font=("Segoe UI", 8))
        self.lbl_dica.pack(fill="x", pady=(6, 10))
        self._finalizar()

    def mostrar(self, topo: str, texto: str, dica: str) -> None:
        self.lbl_topo.config(text=topo.strip())
        self.lbl_dica.config(text=dica)
        inserir_com_negrito(self.txt, texto)
        self.win.update_idletasks()
        try:
            c = self.txt.count("1.0", "end", "displaylines")
            linhas = int(c[0]) if c else 3
        except Exception:
            linhas = max(3, sum(len(linha) // 66 + 1 for linha in texto.split("\n")))
        self.txt.config(height=max(2, min(linhas, 16)))
        self._posicionar()
