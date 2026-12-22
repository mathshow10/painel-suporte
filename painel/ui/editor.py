"""Criar, editar e excluir respostas (parte da janela principal)."""
from __future__ import annotations

from typing import Callable

from .. import ambiente
from ..acervo import (
    RespostasIlegiveis,
    atalho_eh_custom,
    carregar_respostas,
    pegar_aviso_respostas,
    remover_resposta_custom,
    salvar_resposta_custom,
)
from ..erros import registrar_erro
from ..texto import html_para_texto, remover_acentos, remover_moldura_ticket, sugerir_palavras_chave, sugerir_titulo
from .cores import ACCENT, BG_INPUT, BG_MAIN, FG_MUTED, FG_TEXT, SUCCESS, WARN
from .tkinter_opcional import messagebox, tk, ttk


class EditorDeRespostas:
    """Parte da Aplicacao: usa root, cfg, respostas e os avisos definidos em janela.py."""

    def _modal(self, item: dict[str, object] | None, inicial: dict[str, str] | None = None,
               ao_fechar: Callable[[], None] | None = None) -> None:
        inicial = inicial or {}
        m = tk.Toplevel(self.root)
        m.title("Editar resposta" if item else "Nova resposta")
        m.geometry(f"{self.px(660)}x{self.px(740)}")
        m.configure(bg=BG_MAIN, padx=16, pady=16)
        m.transient(self.root)
        m.grab_set()
        if ao_fechar:
            m.bind("<Destroy>", lambda e: (ao_fechar() if e.widget is m else None))

        g = (lambda k: str(item.get(k, ""))) if item else (lambda k: str(inicial.get(k, "")))
        texto0 = g("resposta") if item else inicial.get("texto", "")
        kws0 = ", ".join(item.get("palavras_chave", [])) if item else (  # type: ignore
            inicial.get("kws") or ", ".join(sugerir_palavras_chave(texto0)))
        sugestoes = sugerir_palavras_chave(texto0, 1)
        at0 = g("atalho") or (sugestoes[0][:14] if sugestoes else "")
        ti0 = g("titulo") or (sugerir_titulo(texto0) if texto0 else "")

        def rotulo(txt: str) -> tk.Label:
            lb = tk.Label(m, text=txt, bg=BG_MAIN, fg=FG_TEXT, anchor="w")
            lb.pack(fill=tk.X)
            return lb

        def entrada(valor: str) -> tk.Entry:
            e = tk.Entry(m, bg=BG_INPUT, fg="#fff", insertbackground="#fff", relief=tk.FLAT)
            e.insert(0, valor)
            e.pack(fill=tk.X, ipady=4, pady=(2, 8))
            return e

        rotulo("Atalho (só letras e números, ex: pagamento):")
        e_at = entrada(at0)
        lbl_at = tk.Label(m, text="", bg=BG_MAIN, fg=FG_MUTED, anchor="w", font=("Segoe UI", 9))
        lbl_at.pack(fill=tk.X, pady=(0, 6))
        rotulo("Título da situação:")
        e_ti = entrada(ti0)
        rotulo("Categoria (escolha uma ou digite uma nova):")
        var_ca = tk.StringVar(value=g("categoria") or inicial.get("categoria", "") or "Personalizadas")
        cats = sorted({str(r.get("categoria", "")) for r in self.respostas} | {"Personalizadas"})
        ttk.Combobox(m, textvariable=var_ca, values=cats, font=("Segoe UI", 10)).pack(fill=tk.X, pady=(2, 8))
        rotulo("Palavras-chave separadas por vírgula (sugeridas a partir do texto):")
        e_kw = entrada(kws0)
        rotulo("Texto da resposta — linha em branco separa parágrafos, **texto** vira negrito (sem a frase final):")
        t = tk.Text(m, bg=BG_INPUT, fg="#fff", insertbackground="#fff", height=11, relief=tk.FLAT, wrap=tk.WORD,
                    undo=True, font=("Segoe UI", 10), padx=8, pady=8)
        t.tag_configure("negrito", font=("Segoe UI", 10, "bold"))
        t.tag_configure("marca", foreground=FG_MUTED)
        t.insert("1.0", texto0)
        t.pack(fill=tk.BOTH, expand=True, pady=(2, 6))
        t.bind("<KeyRelease>", lambda e: self._marcar_negrito(t))
        self._marcar_negrito(t)

        def limpar_atalho(valor: str) -> str:
            return "".join(c for c in remover_acentos(valor) if c.isalnum())

        def checar_atalho(*_a) -> None:
            at = limpar_atalho(e_at.get())
            ja_existe = any(r["atalho"] == at for r in self.respostas)
            if not at:
                lbl_at.config(text="", fg=FG_MUTED)
            elif item and at == str(item.get("atalho")):
                lbl_at.config(text=f"Editando ;{at}", fg=FG_MUTED)
            elif ja_existe:
                lbl_at.config(text=f"⚠ ;{at} já existe — salvar vai substituir pela sua versão", fg=WARN)
            else:
                lbl_at.config(text=f"✓ ;{at} está disponível", fg=SUCCESS)

        e_at.bind("<KeyRelease>", checar_atalho)
        checar_atalho()

        def salvar() -> None:
            at = limpar_atalho(e_at.get())
            ti, corpo = e_ti.get().strip(), t.get("1.0", tk.END).strip()
            if not at or not ti or not corpo:
                messagebox.showwarning("Campos obrigatórios", "Preencha atalho, título e resposta.", parent=m)
                return
            editando_o_mesmo = bool(item) and at == str(item.get("atalho"))  # type: ignore
            if not editando_o_mesmo and any(r["atalho"] == at for r in self.respostas):
                if not messagebox.askyesno("Substituir?", f"Já existe a resposta ;{at}.\nSubstituir pela sua versão?",
                                           parent=m):
                    return
            lista_kw = [k.strip() for k in e_kw.get().split(",") if k.strip()]
            if at not in lista_kw:
                lista_kw.insert(0, at)
            try:
                salvar_resposta_custom({"atalho": at, "palavras_chave": lista_kw,
                                        "categoria": var_ca.get().strip() or "Personalizadas",
                                        "frequencia": "Custom", "titulo": ti, "resposta": corpo})
            except RespostasIlegiveis as e:
                pegar_aviso_respostas()
                messagebox.showerror("Resposta não salva", str(e), parent=m)
                return
            except Exception:
                registrar_erro("salvar_resposta_custom")
                messagebox.showerror("Resposta não salva", "Não consegui gravar a resposta. Suas respostas "
                                     f"anteriores não foram mexidas.\n\nDetalhes em: {ambiente.ARQUIVO_LOG}", parent=m)
                return
            self._mostrar_aviso_respostas(parent=m)
            self.respostas = carregar_respostas()
            self._recarregar_categorias()
            self._atualizar_lista()
            self.status_var.set(f"✔ Resposta ';{at}' salva!")
            self.status_lbl.config(fg=SUCCESS)
            m.destroy()

        self._botao(m, "Salvar resposta", salvar, ACCENT, True).pack(fill=tk.X, ipady=6)
        try:
            m.attributes("-topmost", True)
            m.after(300, lambda: m.attributes("-topmost", False))
            m.focus_force()
        except Exception:
            pass
        e_at.focus_set()
        e_at.select_range(0, tk.END)

    def _abrir_salvar_rascunho(self, html: str | None, texto: str | None) -> None:
        conteudo = html_para_texto(html) if html else (texto or "")
        conteudo = remover_moldura_ticket(conteudo)
        if not conteudo.strip():
            self._avisar("Não achei texto para guardar. Escreva (ou selecione) a resposta no ticket e tente de novo.")
            return
        estava_oculto = self.tray_ok and self.root.state() == "withdrawn"

        def voltar() -> None:
            try:
                if estava_oculto:
                    self._esconder_painel()
            except Exception:
                pass

        self._mostrar_painel()
        self._modal(None, inicial={"texto": conteudo}, ao_fechar=voltar)

    def _excluir(self) -> None:
        it = self._selecionado()
        if not it:
            return
        at = str(it["atalho"])
        if not atalho_eh_custom(at):
            messagebox.showinfo("Resposta padrão", "Esta é uma resposta padrão do programa.\n"
                                "Use ✎ Editar para criar a sua própria versão (que passa a valer no lugar dela).")
            return
        if messagebox.askyesno("Excluir", f"Excluir a versão personalizada de ;{at}?\n"
                               "(Se existir uma resposta padrão com esse atalho, ela volta a valer.)"):
            try:
                remover_resposta_custom(at)
            except RespostasIlegiveis as e:
                pegar_aviso_respostas()
                messagebox.showerror("Resposta não excluída", str(e))
                return
            except Exception:
                registrar_erro("remover_resposta_custom")
                messagebox.showerror("Resposta não excluída", "Não consegui gravar a mudança. Suas respostas "
                                     f"não foram mexidas.\n\nDetalhes em: {ambiente.ARQUIVO_LOG}")
                return
            self._mostrar_aviso_respostas()
            self.respostas = carregar_respostas()
            self._recarregar_categorias()
            self._atualizar_lista()
