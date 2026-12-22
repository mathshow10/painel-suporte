"""Janela "Buscas sem resultado" (parte da janela principal)."""
from __future__ import annotations

import os
from typing import Any

from .. import ambiente
from ..ambiente import IS_WIN
from ..relatorios import resumir_buscas_sem_resultado
from ..texto import remover_acentos
from .cores import ACCENT, BG_MAIN, FG_MUTED, FG_TEXT
from .tkinter_opcional import messagebox, tk, ttk


class RelatorioDeBuscas:
    """Parte da Aplicacao: mostra o que foi procurado e ainda não tem resposta."""

    def _abrir_relatorio(self) -> None:
        r = tk.Toplevel(self.root)
        r.title("Buscas sem resultado")
        r.geometry(f"{self.px(780)}x{self.px(520)}")
        r.configure(bg=BG_MAIN, padx=14, pady=14)
        r.transient(self.root)
        topo = tk.Frame(r, bg=BG_MAIN)
        topo.pack(fill=tk.X, pady=(0, 8))
        tk.Label(topo, text="Período:", bg=BG_MAIN, fg=FG_TEXT, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        periodo = ttk.Combobox(topo, values=["Últimos 7 dias", "Últimos 30 dias", "Tudo"], state="readonly", width=16)
        periodo.current(0)
        periodo.pack(side=tk.LEFT)
        info = tk.Label(topo, text="", bg=BG_MAIN, fg=FG_MUTED, font=("Segoe UI", 10, "bold"))
        info.pack(side=tk.RIGHT)
        tv = ttk.Treeview(r, columns=("termo", "vezes", "ultima", "origem"), show="headings", selectmode="browse")
        for col, texto, larg in (("termo", "O que foi procurado", 330), ("vezes", "Vezes", 70),
                                 ("ultima", "Última vez", 120), ("origem", "Onde", 130)):
            tv.heading(col, text=texto)
            tv.column(col, width=self.px(larg), anchor=tk.W, stretch=(col == "termo"))
        tv.pack(fill=tk.BOTH, expand=True)
        dados: list[dict[str, Any]] = []

        def carregar(*_a) -> None:
            try:
                dias = [7, 30, None][max(0, periodo.current())]
                dados[:] = resumir_buscas_sem_resultado(self.respostas, dias)
                tv.delete(*tv.get_children())
                for i, g in enumerate(dados):
                    tv.insert("", tk.END, iid=str(i), values=(
                        g["termo"], g["vezes"], g["ultima"].strftime("%d/%m %H:%M"),
                        ", ".join(sorted(x for x in g["origens"] if x))))
                info.config(text=f"{len(dados)} assunto(s) ainda sem resposta" if dados else "Nada pendente ✔")
            except tk.TclError:
                pass  # janela já fechada

        def criar(*_a) -> None:
            sel = tv.selection()
            if not sel:
                return
            g = dados[int(sel[0])]
            at = "".join(c for c in remover_acentos(g["termo"]) if c.isalnum())[:14]
            self._modal(None, inicial={"atalho": at, "titulo": g["termo"][:1].upper() + g["termo"][1:],
                                       "kws": g["termo"]}, ao_fechar=carregar)

        def abrir_csv() -> None:
            if not os.path.exists(ambiente.ARQUIVO_SEM_RESULTADO):
                messagebox.showinfo("Sem registro", "Ainda não há buscas registradas.", parent=r)
            elif IS_WIN:
                os.startfile(ambiente.ARQUIVO_SEM_RESULTADO)  # type: ignore[attr-defined]
            else:
                messagebox.showinfo("Arquivo", ambiente.ARQUIVO_SEM_RESULTADO, parent=r)

        def limpar() -> None:
            if os.path.exists(ambiente.ARQUIVO_SEM_RESULTADO) and messagebox.askyesno(
                    "Limpar", "Apagar todo o registro de buscas sem resultado?", parent=r):
                os.remove(ambiente.ARQUIVO_SEM_RESULTADO)
                carregar()

        base = tk.Frame(r, bg=BG_MAIN)
        base.pack(fill=tk.X, pady=(8, 0))
        self._botao(base, "Criar resposta para o selecionado", criar, ACCENT).pack(
            side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 3))
        self._botao(base, "Abrir no Excel", abrir_csv).pack(side=tk.LEFT, ipady=6, padx=3)
        self._botao(base, "Limpar registro", limpar).pack(side=tk.LEFT, ipady=6, padx=(3, 0))
        periodo.bind("<<ComboboxSelected>>", carregar)
        tv.bind("<Double-1>", criar)
        carregar()
