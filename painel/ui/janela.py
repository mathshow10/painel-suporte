"""Janela principal: busca, prévia, configuração e a fila que liga o teclado e as threads à interface.

O Tkinter não é thread-safe. O gancho do teclado e as chamadas de IA só colocam mensagens em ``fila``, e ``_poll`` trata
cada uma na thread da interface.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from typing import Any, Callable

from .. import ambiente
from ..acervo import carregar_respostas, fazer_backup_diario, pegar_aviso_respostas
from ..ambiente import IS_WIN
from ..area_transferencia import copiar_para_clipboard
from ..busca import filtrar_respostas, formatar_resposta_final
from ..cartao import MODOS_CARTAO, CartaoDoTicket
from ..configuracao import FECHAMENTO_ROTULOS, carregar_config, salvar_config
from ..erros import registrar_erro
from ..expansor import Expansor
from ..ponte_chrome import ServidorMenu
from ..relatorios import abrir_lista_atalhos, registrar_busca_sem_resultado
from ..sistema import JanelaNula, JanelaWin, ativar_dpi, botao_esquerdo_pressionado, importar_keyboard
from ..texto import NEGRITO, texto_para_html, texto_sem_marcacao
from ..usos import registrar_uso
from ..wiki import FORMATO_WIKI_JOGO, atualizar_wiki_jogo, ler_cache_wiki_jogo
from .assistente_ia import AssistenteIA
from .bandeja import Bandeja
from .cores import ACCENT, ACCENT_HOVER, BG_CARD, BG_INPUT, BG_MAIN, FG_MUTED, FG_TEXT, SUCCESS, WARN
from .editor import EditorDeRespostas
from .popups import PopupMelhoria, PopupSugestoes
from .relatorio import RelatorioDeBuscas
from .tkinter_opcional import TK_ERRO, messagebox, tk, ttk


class Aplicacao(EditorDeRespostas, AssistenteIA, RelatorioDeBuscas):
    def __init__(self, usar_expansor: bool = True, minimizado: bool = False, kb=None, janela=None,
                 bandeja=None) -> None:
        if tk is None:
            raise RuntimeError(
                "O seu Python está sem o Tkinter (Tcl/Tk), necessário para a janela.\n\n"
                "Solução: reinstale o Python em python.org e, no instalador, deixe marcada a opção "
                "'tcl/tk and IDLE'.\n\nDetalhe técnico: " + TK_ERRO
            )
        ativar_dpi()
        self.cfg = carregar_config()
        fazer_backup_diario()
        self.respostas = carregar_respostas()
        self.itens_atuais: list[dict[str, object]] = []
        self.fila: queue.Queue = queue.Queue()
        self.expansor: Expansor | None = None
        self.popup: PopupSugestoes | None = None
        self.bandeja = None
        self.tray_ok = False
        self._job_busca: str | None = None
        self.erro_expansor = ""
        self.ultimo_ui = time.time()
        self._pm: PopupMelhoria | None = None     # prévia da IA
        self._ps: PopupSugestoes | None = None    # sugestões da IA
        self._ps_desde = 0.0
        self._msg_sugestao: tuple[int, str] | None = None   # (pedido, mensagem do jogador) da última sugestão
        self._msg_sugestao_t = 0.0
        self._reporte: dict[str, Any] | None = None
        self._tratadores = self._criar_tratadores()

        self.root = tk.Tk()
        self.esc = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.root.title("Painel de Suporte — Respostas + Expansor")
        try:  # ícone da janela e da barra de tarefas (o mesmo da bandeja e da extensão)
            self._icone_tk = tk.PhotoImage(file=ambiente.ARQUIVO_ICONE_PNG)
            self.root.iconphoto(True, self._icone_tk)
        except Exception:
            pass
        self.root.geometry(f"{self.px(1120)}x{self.px(720)}")
        self.root.minsize(self.px(940), self.px(600))
        self.root.configure(bg=BG_MAIN)
        self.root.protocol("WM_DELETE_WINDOW", self._ao_fechar)
        self.root.bind("<Unmap>", self._ao_unmap)

        self._montar_ui()
        self._atualizar_lista()
        self._iniciar_expansor(usar_expansor, kb, janela)
        self.cartao = CartaoDoTicket(lambda: self.cfg, lambda: list(self.respostas))
        self.servidor_menu: ServidorMenu | None = None
        porta = int(self.cfg.get("menu_porta", 0) or 0)
        if self.expansor is not None and porta > 0:      # menu do botão direito (extensão do Chrome)
            srv = ServidorMenu(porta, self._acao_menu)
            self.servidor_menu = srv if srv.iniciar() else None
        if bandeja is None and IS_WIN:
            bandeja = Bandeja(self.fila, lambda: self.cfg)
        if bandeja is not None:
            self.tray_ok = bool(bandeja.iniciar())
            self.bandeja = bandeja if self.tray_ok else None
        self._status_expansor()
        self.entry_busca.focus_set()
        if minimizado:
            if self.tray_ok:
                self.root.withdraw()
            else:
                self.root.iconify()
        self.root.after(25, self._poll)
        self.root.after(600, self._mostrar_aviso_respostas)

    def _mostrar_aviso_respostas(self, parent=None) -> None:
        """Mostra o aviso sobre o arquivo de respostas (estragado/recuperado), se houver."""
        aviso = pegar_aviso_respostas()
        if aviso:
            messagebox.showwarning("Respostas personalizadas", aviso, parent=parent or self.root)

    def px(self, n: int) -> int:
        return int(n * self.esc)

    # ----- montagem da interface ---------------------------------------------
    def _botao(self, pai, texto, comando, cor="#2d334a", grande=False):
        return tk.Button(pai, text=texto, command=comando, bg=cor, fg="#ffffff", activebackground=ACCENT_HOVER,
                         activeforeground="#ffffff", relief=tk.FLAT, cursor="hand2",
                         font=("Segoe UI", 11 if grande else 9, "bold"))

    def _montar_ui(self) -> None:
        self._montar_estilo()
        self._montar_topo()
        self._montar_filtros()
        self._montar_opcoes()
        corpo = tk.Frame(self.root, bg=BG_MAIN, padx=18, pady=12)
        corpo.pack(fill=tk.BOTH, expand=True)
        self._montar_lista(corpo)
        self._montar_previa(corpo)
        self._ligar_eventos()

    def _montar_estilo(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Treeview", background=BG_CARD, foreground=FG_TEXT, fieldbackground=BG_CARD,
                        rowheight=self.px(30), borderwidth=0, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background="#25293c", foreground=FG_TEXT,
                        font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "#ffffff")])

    def _montar_topo(self) -> None:
        topo = tk.Frame(self.root, bg=BG_MAIN, padx=18, pady=12)
        topo.pack(fill=tk.X)
        tk.Label(topo, text="SUPPORT PANEL", bg=BG_MAIN, fg=ACCENT,
                 font=("Segoe UI", 14, "bold")).pack(side=tk.LEFT)
        self.status_var = tk.StringVar(value=f"{len(self.respostas)} respostas prontas")
        self.status_lbl = tk.Label(topo, textvariable=self.status_var, bg=BG_MAIN, fg=SUCCESS,
                                   font=("Segoe UI", 10, "bold"))
        self.status_lbl.pack(side=tk.RIGHT)

    def _montar_filtros(self) -> None:
        """Busca, categoria e frase de finalização."""
        barra = tk.Frame(self.root, bg=BG_MAIN, padx=18, pady=4)
        barra.pack(fill=tk.X)
        tk.Label(barra, text="Buscar:", bg=BG_MAIN, fg=FG_TEXT, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT, padx=(0, 8))
        self.busca_var = tk.StringVar()
        self.entry_busca = tk.Entry(barra, textvariable=self.busca_var, bg=BG_INPUT, fg="#ffffff",
                                    insertbackground="#ffffff", relief=tk.FLAT, font=("Segoe UI", 12), width=28)
        self.entry_busca.pack(side=tk.LEFT, ipady=6, padx=(0, 14))

        tk.Label(barra, text="Categoria:", bg=BG_MAIN, fg=FG_TEXT, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        self.cat_var = tk.StringVar(value="Todas")
        self.combo_cat = ttk.Combobox(barra, textvariable=self.cat_var, state="readonly", width=24, font=("Segoe UI", 10))
        self.combo_cat.pack(side=tk.LEFT, ipady=3, padx=(0, 14))
        self._recarregar_categorias()

        tk.Label(barra, text="Finalização:", bg=BG_MAIN, fg=FG_TEXT, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        self.combo_fecha = ttk.Combobox(barra, values=[r for _, r in FECHAMENTO_ROTULOS], state="readonly",
                                        width=34, font=("Segoe UI", 10))
        self.combo_fecha.current([k for k, _ in FECHAMENTO_ROTULOS].index(self.cfg["fechamento"])
                                 if self.cfg["fechamento"] in dict(FECHAMENTO_ROTULOS) else 0)
        self.combo_fecha.pack(side=tk.LEFT, ipady=3)

    def _montar_opcoes(self) -> None:
        """Opções do expansor, da bandeja e da colagem."""
        exp = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=8)
        exp.pack(fill=tk.X, padx=18, pady=(10, 0))
        self.var_exp = tk.BooleanVar(value=bool(self.cfg["expansor_ativo"]))
        self.var_env = tk.BooleanVar(value=bool(self.cfg["enviar_automaticamente"]))
        self.var_band = tk.BooleanVar(value=bool(self.cfg["fechar_para_bandeja"]))
        self.var_html = tk.BooleanVar(value=bool(self.cfg["colar_como_html"]))

        def check(texto, var):
            return tk.Checkbutton(exp, text=texto, variable=var, command=self._config_mudou, bg=BG_CARD, fg=FG_TEXT,
                                  activebackground=BG_CARD, activeforeground=FG_TEXT, selectcolor=BG_INPUT,
                                  font=("Segoe UI", 10, "bold"), cursor="hand2")

        self.chk_exp = check("Expansor global (;atalho)", self.var_exp)
        self.chk_exp.pack(side=tk.LEFT, padx=(0, 16))
        check("Enviar automaticamente ao escolher (Enter)", self.var_env).pack(side=tk.LEFT, padx=(0, 16))
        tk.Label(exp, text="Tecla de envio:", bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(0, 6))
        self.combo_envio = ttk.Combobox(exp, values=["Enter", "Ctrl+Enter"], state="readonly", width=11, font=("Segoe UI", 10))
        self.combo_envio.current(1 if self.cfg["tecla_envio"] == "ctrl+enter" else 0)
        self.combo_envio.pack(side=tk.LEFT)
        self.lbl_exp = tk.Label(exp, text="", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9, "bold"))
        self.lbl_exp.pack(side=tk.RIGHT)

        exp2 = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=2)
        exp2.pack(fill=tk.X, padx=18)
        tk.Checkbutton(exp2, text="Ao fechar (X) manter rodando na bandeja do sistema", variable=self.var_band,
                       command=self._config_mudou, bg=BG_CARD, fg=FG_TEXT, activebackground=BG_CARD,
                       activeforeground=FG_TEXT, selectcolor=BG_INPUT, font=("Segoe UI", 10, "bold"),
                       cursor="hand2").pack(side=tk.LEFT)
        tk.Checkbutton(exp2, text="Colar com espaçamento do ticket (HTML)", variable=self.var_html,
                       command=self._config_mudou, bg=BG_CARD, fg=FG_TEXT, activebackground=BG_CARD,
                       activeforeground=FG_TEXT, selectcolor=BG_INPUT, font=("Segoe UI", 10, "bold"),
                       cursor="hand2").pack(side=tk.LEFT, padx=(16, 0))

    def _montar_lista(self, corpo) -> None:
        esq = tk.Frame(corpo, bg=BG_CARD)
        esq.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 12))
        self.tree = ttk.Treeview(esq, columns=("atalho", "categoria", "titulo"), show="headings", selectmode="browse")
        for col, texto, larg, stretch in (("atalho", "Atalho", 135, False), ("categoria", "Categoria", 165, False),
                                          ("titulo", "Situação / Resposta", 310, True)):
            self.tree.heading(col, text=texto)
            self.tree.column(col, width=self.px(larg), anchor=tk.W, stretch=stretch)
        sb = ttk.Scrollbar(esq, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

    def _montar_previa(self, corpo) -> None:
        """Prévia da resposta marcada e os botões."""
        dir_ = tk.Frame(corpo, bg=BG_CARD, width=self.px(450), padx=14, pady=14)
        dir_.pack(side=tk.RIGHT, fill=tk.BOTH)
        dir_.pack_propagate(False)
        self.lbl_titulo = tk.Label(dir_, text="Selecione uma resposta", bg=BG_CARD, fg="#ffffff", anchor="w",
                                   justify=tk.LEFT, wraplength=self.px(420), font=("Segoe UI", 11, "bold"))
        self.lbl_titulo.pack(fill=tk.X, pady=(0, 4))
        self.lbl_kws = tk.Label(dir_, text="", bg=BG_CARD, fg=FG_MUTED, anchor="w", justify=tk.LEFT,
                                wraplength=self.px(420), font=("Segoe UI", 9))
        self.lbl_kws.pack(fill=tk.X, pady=(0, 10))
        self.txt_preview = tk.Text(dir_, bg=BG_INPUT, fg="#ffffff", insertbackground="#ffffff", relief=tk.FLAT,
                                   wrap=tk.WORD, font=("Segoe UI", 11), padx=12, pady=12, height=4)   # cresce até onde der
        self.txt_preview.pack(fill=tk.BOTH, expand=True, pady=(0, 12))
        self.txt_preview.tag_configure("negrito", font=("Segoe UI", 11, "bold"))
        self.txt_preview.tag_configure("marca", foreground=FG_MUTED)
        self.txt_preview.bind("<KeyRelease>", lambda e: self._marcar_negrito())
        self._botao(dir_, "COPIAR RESPOSTA (ENTER)", self._copiar, ACCENT, True).pack(fill=tk.X, ipady=8, pady=(0, 8))
        linha = tk.Frame(dir_, bg=BG_CARD)
        linha.pack(fill=tk.X)
        for texto, cmd, lado in (("+ Nova", lambda: self._modal(None), tk.LEFT),
                                 ("✎ Editar", lambda: self._modal(self._selecionado()), tk.LEFT),
                                 ("Excluir personalizada", self._excluir, tk.LEFT)):
            self._botao(linha, texto, cmd).pack(side=lado, fill=tk.X, expand=True, ipady=5, padx=2)
        linha2 = tk.Frame(dir_, bg=BG_CARD)
        linha2.pack(fill=tk.X, pady=(4, 0))
        self._botao(linha2, "Buscas sem resultado", self._abrir_relatorio).pack(
            side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=2)
        self._botao(linha2, "📋 Lista de atalhos", lambda: abrir_lista_atalhos(self.respostas, self.cfg)).pack(
            side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=2)
        tk.Label(dir_, text=f"Dica: no ticket, aperte {str(self.cfg['atalho_salvar']).upper()} para guardar o texto "
                             "que você escreveu como nova resposta.",
                 bg=BG_CARD, fg=FG_MUTED, anchor="w", justify=tk.LEFT, wraplength=self.px(420),
                 font=("Segoe UI", 9)).pack(fill=tk.X, pady=(8, 0))

    def _ligar_eventos(self) -> None:
        self.busca_var.trace_add("write", self._atualizar_lista)
        self.combo_cat.bind("<<ComboboxSelected>>", self._atualizar_lista)
        self.combo_fecha.bind("<<ComboboxSelected>>", lambda e: self._config_mudou())
        self.combo_envio.bind("<<ComboboxSelected>>", lambda e: self._config_mudou())
        self.tree.bind("<<TreeviewSelect>>", self._atualizar_preview)
        self.tree.bind("<Double-1>", lambda e: self._copiar())
        self.tree.bind("<Return>", lambda e: self._copiar())
        self.entry_busca.bind("<Return>", lambda e: self._copiar())
        self.entry_busca.bind("<Down>", self._seta)
        self.entry_busca.bind("<Up>", self._seta)
        self.root.bind("<Escape>", lambda e: (self.busca_var.set(""), self.entry_busca.focus_set()))

    # ----- lista / preview ----------------------------------------------------
    def _recarregar_categorias(self) -> None:
        self.combo_cat["values"] = ["Todas"] + sorted({str(r.get("categoria", "Geral")) for r in self.respostas})

    def _modo_fechamento(self) -> str:
        return FECHAMENTO_ROTULOS[max(0, self.combo_fecha.current())][0]

    def _selecionado(self) -> dict[str, object] | None:
        sel = self.tree.selection()
        if sel and int(sel[0]) < len(self.itens_atuais):
            return self.itens_atuais[int(sel[0])]
        return None

    def _atualizar_lista(self, *_a) -> None:
        self.itens_atuais = filtrar_respostas(self.respostas, self.busca_var.get(), self.cat_var.get())
        self.tree.delete(*self.tree.get_children())
        for i, it in enumerate(self.itens_atuais):
            self.tree.insert("", tk.END, iid=str(i), values=(f";{it['atalho']}", it["categoria"], it["titulo"]))
        if self.itens_atuais:
            self.tree.selection_set("0")
            self.tree.focus("0")
            self._atualizar_preview()
        else:
            self.lbl_titulo.config(text="Nenhuma resposta encontrada")
            self.lbl_kws.config(text="Tente outra palavra-chave")
            self.txt_preview.delete("1.0", tk.END)
        self._agendar_registro()

    def _agendar_registro(self) -> None:
        """Se a busca ficar sem resultado (e você parar de digitar), anota para criar a resposta depois."""
        if self._job_busca:
            self.root.after_cancel(self._job_busca)
            self._job_busca = None
        termo = self.busca_var.get().strip()
        if self.itens_atuais or len(termo) < 3 or self.cat_var.get() != "Todas":
            return
        self._job_busca = self.root.after(1500, lambda t=termo: self._registrar_se_igual(t))

    def _registrar_se_igual(self, termo: str) -> None:
        self._job_busca = None
        if self.busca_var.get().strip() == termo and not self.itens_atuais:
            if registrar_busca_sem_resultado(termo, "painel"):
                self.lbl_kws.config(text="Anotado em “Buscas sem resultado” para você criar essa resposta depois.")

    def _atualizar_preview(self, *_a) -> None:
        it = self._selecionado()
        if not it:
            return
        self.lbl_titulo.config(text=f"[{it['atalho']}] {it['titulo']}")
        self.lbl_kws.config(text=f"Expansor: ;{it['atalho']}   |   Busca: {', '.join(it.get('palavras_chave', []))}")  # type: ignore
        self.txt_preview.delete("1.0", tk.END)
        self.txt_preview.insert(tk.END, formatar_resposta_final(it, self._modo_fechamento()))
        self._marcar_negrito()

    def _marcar_negrito(self, w=None) -> None:
        """Mostra em negrito (e apaga o brilho dos asteriscos) o que está entre ** **."""
        w = w or self.txt_preview
        for tag in ("negrito", "marca"):
            w.tag_remove(tag, "1.0", tk.END)
        conteudo = w.get("1.0", "end-1c")
        for m in NEGRITO.finditer(conteudo):
            w.tag_add("negrito", f"1.0+{m.start(1)}c", f"1.0+{m.end(1)}c")
            w.tag_add("marca", f"1.0+{m.start()}c", f"1.0+{m.start(1)}c")
            w.tag_add("marca", f"1.0+{m.end(1)}c", f"1.0+{m.end()}c")

    def _seta(self, ev):
        sel = self.tree.selection()
        if not sel or not self.itens_atuais:
            return "break"
        novo = int(sel[0]) + (1 if ev.keysym == "Down" else -1)
        if 0 <= novo < len(self.itens_atuais):
            self.tree.selection_set(str(novo))
            self.tree.focus(str(novo))
            self.tree.see(str(novo))
        return "break"

    def _copiar(self) -> None:
        texto = self.txt_preview.get("1.0", tk.END).strip()
        if not texto:
            return
        html = texto_para_html(texto, str(self.cfg.get("html_linha_vazia") or "<p></p>")) if self.cfg["colar_como_html"] else None
        ok = copiar_para_clipboard(texto_sem_marcacao(texto), self.root, html=html)
        it = self._selecionado()
        if ok and it:
            registrar_uso(it["atalho"])
        nome = f" (;{it['atalho']})" if it else ""
        self.status_var.set(f"✔ Resposta{nome} copiada para o Ctrl+V!" if ok else "✖ Não consegui copiar")
        self.status_lbl.config(fg=SUCCESS if ok else ACCENT)

    # ----- guardar o texto escrito no ticket ----------------------------------
    def _avisar(self, texto: str) -> None:
        self.status_var.set("ℹ " + texto)
        self.status_lbl.config(fg=WARN)
        if self.bandeja:
            self.bandeja.avisar(texto)

    # ----- expansor -----------------------------------------------------------
    def _iniciar_expansor(self, usar: bool, kb, janela) -> None:
        if not usar:
            self.erro_expansor = "desligado (--sem-expansor)"
            return
        if not IS_WIN and kb is None:
            self.erro_expansor = "funciona só no Windows"
            return
        try:
            kb = kb or importar_keyboard()
            self.popup = PopupSugestoes(self.root, self._clique_popup)
            self.expansor = Expansor(kb, lambda: self.respostas, lambda: self.cfg, self.fila,
                                     janela or (JanelaWin() if IS_WIN else JanelaNula()))
            self.expansor.ativo = bool(self.cfg["expansor_ativo"])
            self.expansor.iniciar()
        except Exception as e:
            registrar_erro("iniciar expansor")
            self.expansor = None
            self.erro_expansor = (str(e).strip().splitlines() or [type(e).__name__])[0][:110]

    def _config_mudou(self) -> None:
        self.cfg.update(
            expansor_ativo=bool(self.var_exp.get()),
            enviar_automaticamente=bool(self.var_env.get()),
            tecla_envio="ctrl+enter" if self.combo_envio.current() == 1 else "enter",
            fechamento=self._modo_fechamento(),
            fechar_para_bandeja=bool(self.var_band.get()),
            colar_como_html=bool(self.var_html.get()),
        )
        salvar_config(self.cfg)
        if self.bandeja:
            self.bandeja.atualizar()
        if self.expansor:
            self.expansor.ativo = self.cfg["expansor_ativo"]
            if not self.cfg["expansor_ativo"]:
                self.expansor.cancelar()
        self._status_expansor()
        self._atualizar_preview()

    def _status_expansor(self) -> None:
        if self.expansor is None:
            self.lbl_exp.config(text=f"⚠ Expansor indisponível: {self.erro_expansor}", fg=WARN)
            self.chk_exp.config(state=tk.DISABLED)
        elif self.cfg["expansor_ativo"]:
            self.lbl_exp.config(text="● ATIVO — digite ;atalho em qualquer caixa de texto", fg=SUCCESS)
        else:
            self.lbl_exp.config(text="○ desligado", fg=FG_MUTED)

    def _dica(self) -> str:
        if self.cfg["enviar_automaticamente"]:
            return "↑↓ escolhe   •   Enter cola e envia   •   Tab só cola   •   Esc fecha"
        return "↑↓ escolhe   •   Enter / Tab cola   •   Esc fecha"

    def _clique_popup(self, indice: int) -> None:
        if self.expansor:
            self.expansor.escolher_clique(indice)

    # ----- fila: mensagens do teclado, da bandeja e das threads ---------------
    def _criar_tratadores(self) -> dict[str, Callable[..., None]]:
        """Quem trata cada mensagem da fila: (tipo, *argumentos)."""
        return {
            "tray": self._acao_bandeja,
            "aviso": self._avisar,
            "sem_resultado": lambda termo: registrar_busca_sem_resultado(termo, "expansor", minimo=2),
            "salvar_rascunho": self._abrir_salvar_rascunho,
            # lista do ;atalho
            "mostrar": self._mostrar_lista,
            "indice": self._marcar_na_lista,
            "fechar": self._fechar_lista,
            # melhorar o texto
            "melhorar_rascunho": self._iniciar_melhoria,
            "melhoria_pronta": self._mostrar_melhoria,
            "melhoria_aguardando": self._avisar_que_vai_colar,
            "melhoria_fechar": self._fechar_previas,
            # resumo e reporte
            "resumir_ticket": self._iniciar_resumo,
            "resumo_pronto": self._mostrar_resumo,
            "reporte_ticket": self._iniciar_reporte,
            "reporte_alternar": self._alternar_reporte,
            "reporte_ia": self._reporte_ia_pronto,
            # sugerir a resposta
            "sugerir_mensagem": self._iniciar_sugestao,
            "sugerir_gemini": self._gemini_na_sugestao,
            "sugestao_pronta": self._mostrar_sugestao,
            "sugestao_indice": self._marcar_sugestao,
        }

    def _poll(self) -> None:
        try:
            self._tratar_fila()
            self._fechar_esquecidas()
        except Exception:
            registrar_erro("loop da interface")
        self.root.after(25, self._poll)

    def _tratar_fila(self) -> None:
        while True:
            try:
                tipo, *argumentos = self.fila.get_nowait()
            except queue.Empty:
                return
            self._tratadores[tipo](*argumentos)

    def _fechar_esquecidas(self) -> None:
        """Fecha a caixinha que ficou aberta: clicou fora dela ou parou de usar."""
        if not self.expansor:
            return
        agora = time.time()
        pm, ps = self._pm, self._ps
        if pm and pm.visivel:
            m = self.expansor.melhoria
            sugerindo = bool(m and m.get("modo") == "sugerir")   # aqui o clique na caixa de resposta é esperado
            if (not sugerindo and self._clicou_fora(pm)) or agora - pm.desde > 120:
                self.expansor.cancelar_melhoria()
        if ps and ps.visivel and agora - self._ps_desde > 180:
            self.expansor.cancelar_melhoria()
        if self.popup and self.popup.visivel:
            parado = agora - self.ultimo_ui > float(self.cfg["timeout_popup_s"])
            if parado or self._clicou_fora(self.popup):
                self.expansor.cancelar()

    @staticmethod
    def _clicou_fora(popup) -> bool:
        return botao_esquerdo_pressionado() and not popup.contem_ponteiro()

    def _mostrar_lista(self, digitado: str, itens: list[dict[str, str]], indice: int) -> None:
        if self.popup:
            self.popup.mostrar(digitado, itens, indice, self._dica())
            self.ultimo_ui = time.time()

    def _marcar_na_lista(self, indice: int) -> None:
        if self.popup:
            self.popup.selecionar(indice)
            self.ultimo_ui = time.time()

    def _fechar_lista(self) -> None:
        if self.popup:
            self.popup.fechar()

    # ----- bandeja do sistema -------------------------------------------------
    def _mostrar_painel(self) -> None:
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        try:  # "pisca" no topo para garantir que venha para a frente do navegador
            self.root.attributes("-topmost", True)
            self.root.after(200, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        except Exception:
            pass

    def _esconder_painel(self) -> None:
        self.root.withdraw()

    def _ao_unmap(self, ev) -> None:
        """Minimizar (−) manda o painel para a bandeja."""
        try:
            if ev.widget is self.root and self.tray_ok and self.root.state() == "iconic":
                self.root.after(20, self._esconder_painel)
        except Exception:
            pass

    def _ao_fechar(self) -> None:
        """Botão X: vai para a bandeja (se ativado) ou encerra de vez."""
        if self.tray_ok and self.cfg["fechar_para_bandeja"]:
            self._esconder_painel()
            if not self.cfg["aviso_bandeja"] and self.bandeja:
                self.bandeja.avisar("Continuo rodando aqui na bandeja. Clique com o botão direito no ícone para sair.")
                self.cfg["aviso_bandeja"] = True
                salvar_config(self.cfg)
        else:
            self._fechar()

    def _acao_bandeja(self, nome: str) -> None:
        if nome == "abrir":
            self._mostrar_painel()
        elif nome == "expansor":
            self.var_exp.set(not self.var_exp.get())
            self._config_mudou()
        elif nome == "enviar":
            self.var_env.set(not self.var_env.get())
            self._config_mudou()
        elif nome == "sair":
            self._fechar()

    def _acao_menu(self, modo: str, dados: dict[str, str] | None = None) -> str:
        """Chamado (fora da thread do Tk) quando você clica numa opção do menu do botão direito."""
        if modo == "painel":
            self.fila.put(("tray", "abrir"))
            return "ok"
        if modo in MODOS_CARTAO:
            return json.dumps(self.cartao.atender(modo, dados or {}), ensure_ascii=False)
        if self.expansor is None:
            return "expansor indisponível"
        return self.expansor.acionar_pelo_menu(modo, dados)

    def _fechar(self) -> None:
        """Encerra de verdade (expansor, ícone da bandeja e janela)."""
        if self.servidor_menu:
            self.servidor_menu.parar()
        if self.expansor:
            self.expansor.parar()
        if self.bandeja:
            self.bandeja.parar()
        self.root.destroy()

    def _atualizar_wiki_em_segundo_plano(self) -> None:
        """Guarda/atualiza a wiki do jogo sem travar nada (a 1ª vez leva alguns minutos)."""
        url = str(self.cfg.get("wiki_jogo_url", "")).strip()
        if not url or not self.cfg.get("sugerir_wiki", True):
            return
        primeira = not os.path.exists(ambiente.ARQUIVO_WIKI_JOGO) or ler_cache_wiki_jogo().get("formato") != FORMATO_WIKI_JOGO
        if not primeira:
            dias = (time.time() - os.path.getmtime(ambiente.ARQUIVO_WIKI_JOGO)) / 86400
            if dias < max(1, int(self.cfg.get("wiki_jogo_dias", 7))):
                return
        if primeira:
            self.fila.put(("aviso", "Baixando a wiki do jogo em segundo plano (só na 1ª vez; leva alguns minutos)."))

        def trabalho() -> None:
            try:
                n = atualizar_wiki_jogo(url)
                if primeira:
                    self.fila.put(("aviso", f"Wiki do Jogo pronta ({n} páginas). O Ctrl+F11 já usa."))
            except Exception:
                registrar_erro("atualizar wiki do jogo")
                if primeira:
                    self.fila.put(("aviso", "Não consegui baixar a wiki do jogo agora (sem internet?). Tento de novo na próxima vez."))

        threading.Thread(target=trabalho, daemon=True).start()

    def executar(self) -> None:
        self._atualizar_wiki_em_segundo_plano()
        self.root.mainloop()
