"""Expansor global: percebe ";atalho" digitado em qualquer programa e cola a resposta escolhida.

O teclado, a janela ativa e a área de transferência entram pelo construtor, então dá para testar sem o Windows.
"""
from __future__ import annotations

import queue
import threading
import time
from typing import Any, Callable

from .area_transferencia import copiar_para_clipboard, ler_clipboard, ler_clipboard_html, numero_sequencia_clipboard
from .busca import buscar_atalhos, formatar_resposta_final
from .casos import aprender_caso
from .erros import registrar_erro
from .ponte_chrome import PONTE
from .sistema import JanelaNula, jogo_aberto
from .texto import remover_acentos, texto_para_html, texto_sem_marcacao
from .usos import registrar_uso

MODIFICADORES = {
    "shift", "left shift", "right shift", "ctrl", "left ctrl", "right ctrl",
    "alt", "left alt", "right alt", "alt gr", "windows", "left windows",
    "right windows", "caps lock", "num lock", "scroll lock", "menu",
}


class Expansor:
    """
    Escuta o teclado em todo o sistema. Quando você digita  ;abc  numa caixa de
    texto, pede ao painel para mostrar uma lista de respostas. Enquanto a lista
    está aberta, ↑ ↓ Enter Tab Esc são "engolidos" (não chegam ao programa), e as
    letras continuam sendo digitadas normalmente na caixa. Ao escolher, apaga o
    ";abc" digitado, cola a resposta e (opcionalmente) envia.
    """

    def __init__(self, kb, obter_respostas: Callable[[], list], obter_cfg: Callable[[], dict],
                 fila: queue.Queue, janela=None,
                 clip_set: Callable[..., bool] = None, clip_get: Callable[[], str | None] = None,
                 clip_get_html: Callable[[], str | None] = None, clip_seq: Callable[[], int] = None) -> None:
        self.kb = kb
        self.obter_respostas = obter_respostas
        self.obter_cfg = obter_cfg
        self.fila = fila
        self.janela = janela or JanelaNula()
        self.clip_set = clip_set or copiar_para_clipboard
        self.clip_get = clip_get or ler_clipboard
        self.clip_get_html = clip_get_html or ler_clipboard_html
        self.clip_seq = clip_seq or numero_sequencia_clipboard
        self.lock = threading.RLock()
        self.ativo = True
        self.injetando = False      # True enquanto o programa mesmo digita (ignora eventos)
        self.capturando = False     # depois de digitar o gatilho (;)
        self.visivel = False        # lista de sugestões aberta
        self.buffer = ""
        self.itens: list[dict[str, object]] = []
        self.indice = 0
        self.hwnd_origem = 0
        self.prev_alnum = False     # a tecla anterior foi letra/número? (evita "ok;" disparar)
        self.bloquear: set = set()  # teclas engolidas até soltar (evita Enter "vazar")
        self.melhoria: dict[str, Any] | None = None   # pedido de "melhorar com IA" em andamento / prévia aberta
        self._melhoria_seq = 0
        self._hook_ref = None

    # ----- ciclo de vida ------------------------------------------------------
    def iniciar(self) -> None:
        self._hook_ref = self.kb.hook(self._hook, suppress=True)

    def parar(self) -> None:
        try:
            if self._hook_ref is not None:
                self.kb.unhook(self._hook_ref)
        except Exception:
            pass

    # ----- entrada do teclado (thread do hook: precisa ser rápida!) -----------
    def _hook(self, e) -> bool:
        """Retorna True = deixa a tecla passar; False = engole a tecla."""
        try:
            with self.lock:
                return bool(self._processar(e))
        except Exception:
            registrar_erro("expansor/hook")
            try:
                self.cancelar()
            except Exception:
                pass
            return True  # em caso de erro, nunca trava o teclado

    def _pressionado(self, *teclas: str) -> bool:
        try:
            return any(self.kb.is_pressed(t) for t in teclas)
        except Exception:
            return False

    def _processar(self, e) -> bool:
        if self.injetando or not self.ativo:
            return True
        nome = (e.name or "").lower()
        descendo = e.event_type == "down"

        if nome in MODIFICADORES:
            return True
        if self.visivel and nome in ("up", "down"):      # navegação na lista
            if descendo:
                self._mover(-1 if nome == "up" else 1)
            return False
        if nome in self.bloquear:                        # Enter/Tab/Esc já tratados
            if not descendo:
                self.bloquear.discard(nome)
            return False
        if not descendo:
            return True

        if self.melhoria is not None:                    # prévia do texto melhorado aberta: Enter cola, Esc descarta
            r = self._tecla_melhoria(nome)
            if r is not None:
                return r

        fg = self.janela.foreground()
        if self.janela.eh_do_app(fg):                    # digitando no próprio painel
            self.cancelar()
            return True
        if self.capturando and fg != self.hwnd_origem:   # trocou de janela
            self.cancelar()

        cfg = self.obter_cfg()
        ctrl_alt = self._pressionado("ctrl", "alt", "windows")

        if self._combo_salvar(nome, cfg):                  # atalho "guardar o que escrevi"
            self.cancelar()
            self.bloquear.add(nome)
            self._iniciar_captura_rascunho("salvar")
            return False

        if self._combo_salvar(nome, cfg, "atalho_melhorar"):   # atalho "melhorar o texto com a IA"
            self.cancelar()
            self.bloquear.add(nome)
            self._iniciar_captura_rascunho("melhorar")
            return False

        if self._combo_salvar(nome, cfg, "atalho_sugerir"):    # atalho "sugerir a resposta certa"
            self.cancelar()
            self.bloquear.add(nome)
            self._iniciar_captura_rascunho("sugerir")
            return False

        if self._combo_salvar(nome, cfg, "atalho_resumo"):     # atalho "resumir o ticket"
            self.cancelar()
            self.bloquear.add(nome)
            self._iniciar_captura_rascunho("resumo")
            return False

        if self._combo_salvar(nome, cfg, "atalho_reporte"):    # atalho "reporte de bug para o Discord"
            self.cancelar()
            self.bloquear.add(nome)
            self._iniciar_captura_rascunho("reporte")
            return False

        if self.capturando:
            return self._captura(nome, ctrl_alt, cfg)

        # ocioso: só procura o gatilho
        if nome == cfg["gatilho"] and not ctrl_alt and not self._pressionado("shift") and not self.prev_alnum:
            self.capturando = True
            self.buffer = ""
            self.hwnd_origem = fg
            self._atualizar()
            return True
        self.prev_alnum = (len(nome) == 1 and nome.isalnum()) and not ctrl_alt
        return True

    def _captura(self, nome: str, ctrl_alt: bool, cfg: dict) -> bool:
        if ctrl_alt:
            self.cancelar()
            return True
        if self.visivel:
            if nome == "esc":
                self.bloquear.add(nome)
                self.cancelar()
                return False
            if nome in ("enter", "tab"):
                self.bloquear.add(nome)
                enviar = nome == "enter" and bool(cfg["enviar_automaticamente"])
                self._escolher(self.indice, enviar)
                return False
        if nome == "backspace":
            if self.buffer:
                self.buffer = self.buffer[:-1]
                self._atualizar()
            else:                                         # apagou o próprio ";"
                self.cancelar()
            return True
        ch = self._caractere(nome)
        if ch:
            self.buffer += ch
            self._atualizar()
            return True
        self.cancelar()                                   # espaço, vírgula, setas etc. encerram
        return True

    def _caractere(self, nome: str) -> str:
        if len(nome) == 1 and nome.isalnum():
            if nome.isdigit() and self._pressionado("shift"):
                return ""                                 # Shift+2 = "@", não é número
            return remover_acentos(nome)[:1]
        return ""

    # ----- estado da lista ----------------------------------------------------
    def _atualizar(self) -> None:
        cfg = self.obter_cfg()
        if len(self.buffer) < cfg["min_caracteres"]:
            self._fechar_lista()
            return
        itens = buscar_atalhos(self.obter_respostas(), self.buffer, int(cfg["max_sugestoes"]))
        if not itens:
            self._fechar_lista()
            return
        self.itens, self.indice, self.visivel = itens, 0, True
        self._enviar_ui()

    def _enviar_ui(self) -> None:
        resumo = [
            {"atalho": str(i.get("atalho", "")), "titulo": str(i.get("titulo", "")),
             "preview": " ".join(texto_sem_marcacao(str(i.get("resposta", ""))).split())[:260]}
            for i in self.itens
        ]
        self.fila.put(("mostrar", self.buffer, resumo, self.indice))

    def _mover(self, delta: int) -> None:
        if self.itens:
            self.indice = (self.indice + delta) % len(self.itens)
            self.fila.put(("indice", self.indice))

    def _fechar_lista(self) -> None:
        if self.visivel:
            self.visivel = False
            self.fila.put(("fechar",))

    def cancelar(self) -> None:
        """Encerra a captura e fecha a lista (seguro para chamar de qualquer thread)."""
        with self.lock:
            if self.capturando and not self.visivel and len(self.buffer) >= max(2, int(self.obter_cfg()["min_caracteres"])):
                self.fila.put(("sem_resultado", self.buffer))  # digitou ;algo e nada combinou
            self.capturando = False
            self.buffer = ""
            self.prev_alnum = False
            self._fechar_lista()

    def escolher_clique(self, indice: int) -> None:
        """Chamado pelo painel quando o usuário clica numa sugestão."""
        with self.lock:
            if self.capturando and self.visivel and 0 <= indice < len(self.itens):
                self._escolher(indice, bool(self.obter_cfg()["enviar_automaticamente"]))

    # ----- melhorar o texto com a IA: prévia perto do cursor -------------------
    def _tecla_melhoria(self, nome: str) -> bool | None:
        """True/False = decidiu (deixa passar / engole a tecla); None = não é com ela, segue o fluxo normal."""
        m = self.melhoria
        if m is None:
            return None
        if self.janela.foreground() != m["hwnd"]:        # trocou de janela: a prévia não vale mais
            self.cancelar_melhoria()
            return None
        if m.get("modo") == "resumo":                    # resumo é só para ler: Esc fecha; depois de pronto, qualquer tecla fecha
            if nome == "esc":
                self.bloquear.add(nome)
                self.cancelar_melhoria()
                return False
            if m["texto"] is not None:
                self.cancelar_melhoria()
            return None                                  # a tecla passa normalmente (Enter etc. nunca é engolido)
        if m.get("modo") == "reporte":                   # reporte: já copiado; Tab troca cópia/resumo; o resto fecha e passa
            if nome == "esc":
                self.bloquear.add(nome)
                self.cancelar_melhoria()
                return False
            if nome == "tab" and m["texto"] is not None:
                self.bloquear.add(nome)
                self.fila.put(("reporte_alternar", m["id"]))
                return False
            if m["texto"] is not None:
                self.cancelar_melhoria()
            return None
        if nome == "esc":
            self.bloquear.add(nome)
            self.cancelar_melhoria()
            return False
        if nome == "tab" and m.get("opcoes") and m.get("local"):    # a busca local não convenceu: pergunta ao Gemini
            self.bloquear.add(nome)
            m["opcoes"], m["local"], m["aceitar"] = None, False, False
            self.fila.put(("sugerir_gemini", m["id"]))
            return False
        if nome in ("up", "down") and m.get("opcoes") and len(m["opcoes"]) > 1:   # troca de sugestão
            m["indice"] = (m["indice"] + (-1 if nome == "up" else 1)) % len(m["opcoes"])
            self.bloquear.add(nome)
            self.fila.put(("sugestao_indice", m["indice"]))
            return False
        if nome == "enter":
            self.bloquear.add(nome)
            if m["texto"] is None and not m.get("opcoes"):   # a IA ainda não respondeu: cola assim que chegar
                m["aceitar"] = True
                self.fila.put(("melhoria_aguardando",))
            else:
                self._aceitar_melhoria()
            return False
        self.cancelar_melhoria()                         # qualquer outra tecla encerra a prévia (e passa normalmente)
        return None

    def iniciar_melhoria(self, hwnd: int, tudo: bool, modo: str = "melhorar") -> int:
        with self.lock:
            self._melhoria_seq += 1
            self.melhoria = {"id": self._melhoria_seq, "hwnd": hwnd, "tudo": tudo, "modo": modo,
                             "texto": None, "html": None, "aceitar": False, "opcoes": None, "indice": 0}
            return self._melhoria_seq

    def sugestao_pronta(self, ident: int, opcoes: list[dict[str, Any]], local: bool = False) -> str:
        """O painel avisa que as sugestões chegaram. Retorna "velha", "colado" ou "previa"."""
        with self.lock:
            m = self.melhoria
            if m is None or m["id"] != ident:
                return "velha"
            m["opcoes"], m["indice"], m["local"] = opcoes, 0, local
            if m["aceitar"]:
                self._aceitar_melhoria()
                return "colado"
            return "previa"

    def escolher_sugestao(self, indice: int) -> None:
        """Clique do mouse numa sugestão: só muda a opção marcada (o Enter cola)."""
        with self.lock:
            m = self.melhoria
            if m is not None and m.get("opcoes") and 0 <= indice < len(m["opcoes"]):
                m["indice"] = indice
                self.fila.put(("sugestao_indice", indice))

    def melhoria_pronta(self, ident: int, texto: str, html: str | None, direto: bool = False,
                        aprender: dict[str, str] | None = None) -> str:
        """O painel avisa que a IA respondeu. Retorna "velha" (ignorada), "colado" ou "previa"."""
        with self.lock:
            m = self.melhoria
            if m is None or m["id"] != ident:
                return "velha"
            m["texto"], m["html"], m["aprender"] = texto, html, aprender
            if direto or m["aceitar"]:
                self._aceitar_melhoria()
                return "colado"
            return "previa"

    def cancelar_melhoria(self, ident: int | None = None) -> None:
        with self.lock:
            if self.melhoria is not None and (ident is None or self.melhoria["id"] == ident):
                self.melhoria = None
                self.fila.put(("melhoria_fechar",))

    def _aceitar_melhoria(self) -> None:
        m, self.melhoria = self.melhoria, None
        self.fila.put(("melhoria_fechar",))
        if not m:
            return
        if m.get("opcoes"):                               # sugestão escolhida (cola onde o cursor estiver)
            op = m["opcoes"][m["indice"]]
            for a in op.get("usos") or []:               # conta o uso de cada resposta usada
                registrar_uso(a)
            if op.get("caso") is not None:               # caso real colado: sobe na lista da próxima vez
                registrar_uso(f"caso:{op['caso']}")
            elif op.get("rascunho"):                     # rascunho do Gemini que você aprovou: vira caso aprendido
                threading.Thread(target=aprender_caso, args=(op.get("pergunta", ""), op.get("bruto", ""), "rascunho"),
                                 daemon=True).start()
            self.colar_no_lugar(op["texto"], op["html"], m["hwnd"], False)
        elif m["texto"]:
            if m.get("aprender"):                        # texto melhorado (Ctrl+F10) que você aprovou
                threading.Thread(target=aprender_caso, args=(m["aprender"].get("pergunta", ""), m["aprender"].get("resposta", ""),
                                                             "melhorado"), daemon=True).start()
            self.colar_no_lugar(m["texto"], m["html"], m["hwnd"], m["tudo"])

    # ----- atalho: guardar o texto escrito no ticket como nova resposta -------
    def _combo_salvar(self, nome: str, cfg: dict, chave: str = "atalho_salvar") -> bool:
        partes = [x.strip() for x in str(cfg.get(chave, "")).lower().split("+") if x.strip()]
        if not partes or nome != partes[-1]:
            return False
        return all(self._pressionado(m) for m in partes[:-1])

    def acionar_pelo_menu(self, modo: str, dados: dict[str, str] | None = None) -> str:
        """Clique no menu do botão direito do Chrome: faz o mesmo que o atalho de teclado.
        Resumo, reporte e sugestão usam o texto que a própria extensão leu da página (sem Ctrl+C:
        logo depois do clique no menu o Chrome ainda não devolveu o teclado para a página, e a cópia falhava).
        Melhorar e guardar precisam colar/selecionar na caixa, então continuam pelo teclado."""
        dados = dados or {}
        pagina, selecao = dados.get("pagina", "").strip(), dados.get("selecao", "").strip()

        def _depois() -> None:
            time.sleep(0.35 if modo in ("resumo", "reporte", "sugerir") else 0.7)  # o menu do Chrome fecha de vez
            with self.lock:
                if self.injetando:
                    return
                hwnd = self.janela.foreground()
                if self.janela.eh_do_app(hwnd):
                    return
                self.cancelar()
                self.cancelar_melhoria()
                if modo == "resumo" and (selecao or pagina):
                    ident = self.iniciar_melhoria(hwnd, False, "resumo")
                    self.fila.put(("resumir_ticket", None, selecao or pagina, ident))
                elif modo == "reporte" and pagina:
                    ident = self.iniciar_melhoria(hwnd, False, "reporte")
                    self.fila.put(("reporte_ticket", None, pagina, ident, selecao or None))
                elif modo == "sugerir" and (selecao or pagina):
                    if not selecao:
                        self.fila.put(("aviso", "Selecione a mensagem do jogador (triplo clique) e use o menu de novo."))
                        return
                    ident = self.iniciar_melhoria(hwnd, False, "sugerir")
                    self.fila.put(("sugerir_mensagem", None, selecao, ident))
                else:                                      # sem texto da extensão (ou melhorar/guardar): pelo teclado
                    self._iniciar_captura_rascunho(modo)
        threading.Thread(target=_depois, daemon=True).start()
        return "ok"

    def _iniciar_captura_rascunho(self, modo: str = "salvar") -> None:
        self.injetando = True                              # antes de iniciar a thread!
        threading.Thread(target=self._executar_captura, args=(modo,), daemon=True).start()

    def _executar_captura(self, modo: str = "salvar") -> None:
        aviso = ""
        try:
            hwnd = self.janela.foreground()                # janela do ticket (para voltar a ela depois)
            pela_extensao = self._captura_pela_extensao(modo, hwnd)
            if pela_extensao is not None:                  # a extensão leu direto da página (sem Ctrl+C)
                aviso = pela_extensao
                return
            if not self._esperar_soltar_modificadores(3.0):
                aviso = "Solte as teclas do atalho (Ctrl/Shift/Alt) e tente de novo."
                return
            self._soltar_modificadores()
            antigo = self.clip_get()
            seq0 = self.clip_seq()
            self.kb.send("ctrl+c")                         # 1º tenta copiar o que estiver selecionado
            tudo = False
            if not self._esperar_clipboard(seq0, 0.3):    # nada selecionado: seleciona tudo e copia
                if modo == "sugerir":                      # aqui não: selecionar a página toda traria lixo
                    aviso = "Selecione a mensagem do jogador (triplo clique) e aperte o atalho de novo."
                    return
                tudo = True
                self.kb.send("ctrl+a")
                time.sleep(0.05)
                self.kb.send("ctrl+c")
                self._esperar_clipboard(seq0, 0.5)
            if self.clip_seq() == seq0:
                aviso = "Não consegui copiar o texto. Clique dentro da caixa de texto do ticket e tente de novo."
            elif modo == "resumo":
                ident = self.iniciar_melhoria(hwnd, False, "resumo")
                self.fila.put(("resumir_ticket", self.clip_get_html(), self.clip_get(), ident))
            elif modo == "reporte":
                selecao = None
                if not tudo:                               # havia seleção: ela vira a mensagem, mas o nº do ticket e o
                    selecao = self.clip_get()              # jogador só existem na página inteira, então copia ela também
                    seq1 = self.clip_seq()
                    self.kb.send("ctrl+a")
                    time.sleep(0.05)
                    self.kb.send("ctrl+c")
                    self._esperar_clipboard(seq1, 0.5)
                ident = self.iniciar_melhoria(hwnd, False, "reporte")
                self.fila.put(("reporte_ticket", self.clip_get_html(), self.clip_get(), ident, selecao))
            elif modo == "sugerir":
                ident = self.iniciar_melhoria(hwnd, False, "sugerir")
                self.fila.put(("sugerir_mensagem", self.clip_get_html(), self.clip_get(), ident))
            elif modo == "melhorar":
                ident = self.iniciar_melhoria(hwnd, tudo)
                self.fila.put(("melhorar_rascunho", self.clip_get_html(), self.clip_get(), hwnd, tudo, ident))
            else:
                self.fila.put(("salvar_rascunho", self.clip_get_html(), self.clip_get()))
            if tudo and modo != "melhorar":                # ao melhorar, a seleção fica para ser substituída
                self.kb.send("right")                      # solta a seleção sem apagar nada
            if antigo is not None:
                self.clip_set(antigo)                      # devolve o que você tinha copiado
        except Exception:
            registrar_erro("expansor/captura")
            aviso = "Erro ao copiar o texto (detalhes em erro_painel.log)."
        finally:
            if aviso:
                self.fila.put(("aviso", aviso))
            with self.lock:
                self.injetando = False
                self.bloquear.clear()

    def _captura_pela_extensao(self, modo: str, hwnd: int) -> str | None:
        """Lê a seleção/caixa de resposta/página pela extensão do Chrome. None = extensão indisponível ou a
        janela da frente não é a aba (usar o teclado); "" = feito; outro texto = aviso para mostrar."""
        r = PONTE.pedir("ler")
        if not r or not r.get("ok"):
            return None
        sel = str(r.get("selecao") or "")
        sel_html = (str(r.get("selecao_html") or "") or None) if sel.strip() else None
        sel = sel if sel.strip() else ""
        pagina = str(r.get("pagina") or "")
        if modo == "resumo":
            ident = self.iniciar_melhoria(hwnd, False, "resumo")
            self.fila.put(("resumir_ticket", None, sel or pagina, ident))
        elif modo == "reporte":
            ident = self.iniciar_melhoria(hwnd, False, "reporte")
            self.fila.put(("reporte_ticket", None, pagina, ident, sel or None))
        elif modo == "sugerir":
            if not sel:
                return "Selecione a mensagem do jogador (triplo clique) e aperte o atalho de novo."
            ident = self.iniciar_melhoria(hwnd, False, "sugerir")
            self.fila.put(("sugerir_mensagem", sel_html, sel, ident))
        else:                                              # melhorar / salvar: a seleção ou a caixa inteira
            if sel:
                html, texto, tudo = sel_html, sel, False
            elif r.get("editor") is not None:              # cursor na caixa de resposta, nada selecionado
                html, texto, tudo = str(r.get("editor_html") or "") or None, str(r.get("editor") or ""), True
            else:
                return "Clique dentro da caixa de resposta do ticket (ou selecione o texto) e tente de novo."
            if modo == "melhorar":
                ident = self.iniciar_melhoria(hwnd, tudo)
                self.fila.put(("melhorar_rascunho", html, texto, hwnd, tudo, ident))
            else:
                self.fila.put(("salvar_rascunho", html, texto))
        return ""

    def _colar_pela_extensao(self, texto: str, html: str | None, tudo: bool, apagar: str = "") -> bool:
        """Cola na caixa de resposta pela extensão (sem Ctrl+V). `apagar` = o ";abc" digitado antes do cursor.
        False = não deu (extensão desligada, outra janela na frente, campo diferente): use o teclado."""
        r = PONTE.pedir("colar", {"texto": texto, "html": html or "", "tudo": tudo, "apagar": apagar})
        if not r or not r.get("ok"):
            return False
        if self.obter_cfg().get("manter_no_clipboard", True):
            self.clip_set(texto, html=html)                # também fica no Ctrl+V, como no caminho do teclado
        return True

    def _esperar_clipboard(self, seq0: int, maximo: float) -> bool:
        """Espera o clipboard mudar (sai assim que mudar, em vez de dormir um tempo fixo)."""
        limite = time.time() + maximo
        while time.time() < limite:
            if self.clip_seq() != seq0:
                return True
            time.sleep(0.01)
        return self.clip_seq() != seq0

    # ----- ação: colar o texto melhorado por cima do rascunho selecionado ------
    def colar_no_lugar(self, texto: str, html: str | None, hwnd: int, tudo: bool) -> None:
        self.injetando = True                              # antes de iniciar a thread!
        threading.Thread(target=self._executar_colar_no_lugar, args=(texto, html, hwnd, tudo), daemon=True).start()

    def _executar_colar_no_lugar(self, texto: str, html: str | None, hwnd: int, tudo: bool) -> None:
        aviso = ""
        try:
            if self._colar_pela_extensao(texto, html, tudo):   # direto na página, sem teclas (passa pelo anti-cheat)
                return
            if hwnd and self.janela.foreground() != hwnd:  # a prévia não rouba o foco; só reativa se for preciso
                self.janela.ativar(hwnd)
                time.sleep(0.3)
            if hwnd and self.janela.foreground() != hwnd:
                self.clip_set(texto, html=html)            # não voltou ao ticket: deixa pronto para o Ctrl+V
                aviso = "Não consegui voltar ao ticket. O texto melhorado está copiado: clique no ticket e use Ctrl+V."
                return
            self._esperar_soltar_modificadores()
            self._soltar_modificadores()
            if tudo:                                       # o rascunho era o campo inteiro
                self.kb.send("ctrl+a")
                time.sleep(0.08)
            antigo = self.clip_get()
            if not self.clip_set(texto, html=html):
                raise RuntimeError("não consegui copiar o texto para a área de transferência")
            time.sleep(0.06)
            self.kb.send("ctrl+v")
            time.sleep(0.45)
            aviso = self._depois_de_colar(antigo)
        except Exception:
            registrar_erro("expansor/colar_no_lugar")
            aviso = "Erro ao colar o texto melhorado (detalhes em erro_painel.log)."
        finally:
            if aviso:
                self.fila.put(("aviso", aviso))
            with self.lock:
                self.injetando = False
                self.bloquear.clear()

    # ----- ação: apagar o ";abc", colar e enviar ------------------------------
    def _escolher(self, indice: int, enviar: bool) -> None:
        item = self.itens[indice]
        digitado = str(self.obter_cfg()["gatilho"]) + self.buffer
        apagar = len(digitado)
        self.injetando = True                              # antes de iniciar a thread!
        self.capturando, self.buffer, self.prev_alnum = False, "", False
        self._fechar_lista()
        threading.Thread(target=self._executar, args=(item, apagar, enviar, digitado), daemon=True).start()

    def _esperar_soltar_modificadores(self, maximo: float = 1.0) -> bool:
        """Espera você soltar Ctrl/Alt/Shift/Win. Retorna False se ainda estiverem pressionados."""
        limite = time.time() + maximo
        while time.time() < limite and self._pressionado("ctrl", "alt", "shift", "windows"):
            time.sleep(0.02)
        return not self._pressionado("ctrl", "alt", "shift", "windows")

    def _soltar_modificadores(self) -> None:
        """Garante que nenhum modificador "preso" contamine as teclas que o programa envia
        (ex.: Ctrl+Shift+C abre o DevTools; Ctrl+Shift+V cola sem formatação)."""
        soltar = getattr(self.kb, "release", None)
        if not soltar:
            return
        for tecla in ("shift", "alt", "windows", "ctrl"):
            try:
                soltar(tecla)
            except Exception:
                pass
        time.sleep(0.03)

    def _depois_de_colar(self, antigo: str | None) -> str:
        """Depois do Ctrl+V simulado: deixa o texto no clipboard (padrão) ou devolve o que você tinha copiado.
        Devolve um aviso se o jogo estiver aberto (o anti-cheat barra as teclas simuladas, então é preciso Ctrl+V na mão)."""
        cfg = self.obter_cfg()
        if not cfg.get("manter_no_clipboard", True):
            if antigo is not None:
                self.clip_set(antigo)
            return ""
        if jogo_aberto(str(cfg.get("processo_jogo") or "")):
            return "Jogo aberto: a colagem automática pode ter sido barrada. O texto está copiado, use Ctrl+V."
        return ""

    def _executar(self, item: dict[str, object], apagar: int, enviar: bool, digitado: str = "") -> None:
        cfg = self.obter_cfg()
        aviso = ""
        try:
            texto = formatar_resposta_final(item, str(cfg["fechamento"]))
            if digitado:                                   # 1º tenta pela extensão: apaga o ";abc" e cola na página
                html_ext = texto_para_html(texto, str(cfg.get("html_linha_vazia") or "<p></p>")) if cfg.get("colar_como_html") else None
                if self._colar_pela_extensao(texto_sem_marcacao(texto), html_ext, False, digitado):
                    registrar_uso(item.get("atalho", ""))  # não aperta Enter: na caixa do ticket ele só pula linha
                    return
            self._esperar_soltar_modificadores()
            self._soltar_modificadores()
            for _ in range(apagar):
                self.kb.send("backspace")
                time.sleep(0.004)
            time.sleep(0.03)
            antigo = self.clip_get()
            html = texto_para_html(texto, str(cfg.get("html_linha_vazia") or "<p></p>")) if cfg.get("colar_como_html") else None
            if not self.clip_set(texto_sem_marcacao(texto), html=html):
                raise RuntimeError("não consegui copiar o texto para a área de transferência")
            time.sleep(0.06)
            self.kb.send("ctrl+v")
            registrar_uso(item.get("atalho", ""))
            if enviar:
                time.sleep(int(cfg["atraso_envio_ms"]) / 1000.0)
                self.kb.send("ctrl+enter" if cfg["tecla_envio"] == "ctrl+enter" else "enter")
            time.sleep(0.45)
            aviso = self._depois_de_colar(antigo)
        except Exception:
            registrar_erro("expansor/executar")
        finally:
            if aviso:
                self.fila.put(("aviso", aviso))
            with self.lock:
                self.injetando = False
                self.bloquear.clear()
