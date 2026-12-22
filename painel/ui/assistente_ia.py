"""Funções com IA da janela principal: melhorar texto, resumir ticket, reportar bug e sugerir resposta."""
from __future__ import annotations

import re
import threading
import time
from typing import Any

from ..area_transferencia import copiar_para_clipboard
from ..casos import CASO_FORTE, buscar_casos, opcoes_de_casos
from ..configuracao import FECHAMENTO_OPCOES
from ..erros import registrar_erro
from ..gemini import melhorar_texto
from ..sugestoes import busca_local_confiante, com_registro_bug, sugerir_respostas
from ..texto import html_para_texto, remover_moldura_ticket, texto_para_html, texto_sem_marcacao
from ..ticket import extrair_reporte, montar_reporte, resumir_reporte, resumir_ticket
from .popups import PopupMelhoria, PopupSugestoes


class AssistenteIA:
    """Parte da Aplicacao: cada função mostra a caixinha, chama a IA em outra thread e devolve o resultado pela fila."""

    # ----- melhorar o texto selecionado no ticket com a IA --------------------
    def _popup_melhoria(self) -> PopupMelhoria:
        if self._pm is None:
            self._pm = PopupMelhoria(self.root)
        return self._pm

    def _avisar_que_vai_colar(self) -> None:
        """Enter antes de a IA responder: a resposta será colada assim que chegar."""
        if self._pm and self._pm.visivel:
            self._pm.lbl_dica.config(text="Vou colar assim que o Gemini responder…   ·   Esc = cancelar")

    def _fechar_previas(self) -> None:
        for popup in (self._pm, self._ps):
            if popup:
                popup.fechar()

    def _marcar_sugestao(self, indice: int) -> None:
        if self._ps and self._ps.visivel:
            self._ps.selecionar(indice)

    def _iniciar_melhoria(self, html: str | None, texto: str | None, hwnd: int, tudo: bool, ident: int) -> None:
        def desistir(aviso: str) -> None:
            if self.expansor:
                self.expansor.cancelar_melhoria(ident)
            self._avisar(aviso)

        if not str(self.cfg.get("gemini_api_key", "")).strip():
            return desistir("Falta a chave do Gemini: preencha gemini_api_key em config_painel.json.")
        conteudo = html_para_texto(html) if html else (texto or "")
        conteudo = remover_moldura_ticket(conteudo)
        if not conteudo.strip():
            return desistir("Não achei texto para melhorar. Escreva (ou selecione) o rascunho no ticket e tente de novo.")
        self._popup_melhoria().mostrar("Melhorando com o Gemini…", conteudo,
                                       "Enter = colar assim que ficar pronto   ·   Esc = cancelar")
        cfg, respostas = dict(self.cfg), list(self.respostas)

        def trabalho() -> None:
            novo, erro = "", ""
            try:
                novo = melhorar_texto(conteudo, respostas, cfg)
            except RuntimeError as e:
                erro = str(e)
            except Exception:
                registrar_erro("melhorar_texto")
                erro = "Erro inesperado ao melhorar o texto (detalhes em erro_painel.log)."
            self.fila.put(("melhoria_pronta", novo, erro, ident))

        threading.Thread(target=trabalho, daemon=True).start()

    def _iniciar_resumo(self, html: str | None, texto: str | None, ident: int) -> None:
        def desistir(aviso: str) -> None:
            if self.expansor:
                self.expansor.cancelar_melhoria(ident)
            self._avisar(aviso)

        if not str(self.cfg.get("gemini_api_key", "")).strip():
            return desistir("Falta a chave do Gemini: preencha gemini_api_key em config_painel.json.")
        ticket = (html_para_texto(html) if html else (texto or "")).strip()
        if len(ticket) < 20:
            return desistir("Não achei o texto do ticket. Selecione a conversa (ou clique na página do ticket) e tente de novo.")
        self._popup_melhoria().mostrar("Lendo o ticket…", "Resumindo em português simples…", "Esc = cancelar")
        cfg = dict(self.cfg)

        def trabalho() -> None:
            resumo, erro = "", ""
            try:
                resumo = resumir_ticket(ticket, cfg)
            except RuntimeError as e:
                erro = str(e)
            except Exception:
                registrar_erro("resumir_ticket")
                erro = "Erro inesperado ao resumir o ticket (detalhes em erro_painel.log)."
            self.fila.put(("resumo_pronto", resumo, erro, ident))

        threading.Thread(target=trabalho, daemon=True).start()

    def _mostrar_resumo(self, resumo: str, erro: str, ident: int) -> None:
        if not self.expansor:
            return
        if erro or not resumo.strip():
            self.expansor.cancelar_melhoria(ident)
            self._avisar(erro or "O Gemini devolveu um resumo vazio. Tente de novo.")
            return
        if self.expansor.melhoria_pronta(ident, resumo, None) == "previa":
            copiado = copiar_para_clipboard(resumo, self.root)      # já fica pronto para colar (Ctrl+V)
            self._popup_melhoria().mostrar(
                "Resumo do ticket" + ("  ·  ✔ copiado" if copiado else ""), resumo,
                "Resumo copiado: é só colar com Ctrl+V   ·   Esc ou qualquer tecla fecha" if copiado
                else "Não consegui copiar   ·   Esc ou qualquer tecla fecha")

    # ----- reporte de bug para o Discord (Ctrl+F7) ------------------------------
    def _iniciar_reporte(self, html: str | None, texto: str | None, ident: int,
                         selecao: str | None = None) -> None:
        bruto = (texto or "").strip() or (html_para_texto(html).replace("**", "") if html else "")
        dados = extrair_reporte(bruto)
        sel = (selecao or "").replace("\r\n", "\n").strip()
        if sel and "MENSAGEM ORIGINAL" not in sel.upper():   # trecho selecionado: ele é a mensagem do reporte
            dados["mensagem"] = re.sub(r"\n{3,}", "\n\n", sel)
        elif sel and not (dados["ticket"] or dados["jogador"]):
            dados = extrair_reporte(sel)
        if len(dados["mensagem"]) < 5:
            if self.expansor:
                self.expansor.cancelar_melhoria(ident)
            self._avisar("Não achei a mensagem do jogador. Clique na página do ticket (sem selecionar nada) e tente de novo.")
            return
        self._reporte = {"id": ident, "dados": dados, "ia": None, "versao": "copia"}
        self._exibir_reporte(ident)

    def _exibir_reporte(self, ident: int) -> None:
        r = self._reporte
        if not self.expansor or not r or r["id"] != ident:
            return
        ia = r["versao"] == "ia"
        texto = montar_reporte(r["dados"], r["ia"] if ia else r["dados"]["mensagem"])
        if self.expansor.melhoria_pronta(ident, texto, None) != "previa":
            return
        copiado = copiar_para_clipboard(texto, self.root)
        titulo = "Reporte de bug · " + ("resumido (Gemini)" if ia else "cópia do ticket") + ("  ·  ✔ copiado" if copiado else "")
        if r["dados"].get("titulo"):
            titulo += f"  ·  título: {r['dados']['titulo']}"
        falta = "" if r["dados"]["ticket"] and r["dados"]["jogador"] else "Confira Ticket/Jogador   ·   "
        self._popup_melhoria().mostrar(
            titulo, texto,
            falta + ("Copiado: cole com Ctrl+V" if copiado else "Não consegui copiar")
            + "   ·   Tab = " + ("cópia do ticket" if ia else "versão resumida") + "   ·   Esc ou outra tecla fecha")

    def _alternar_reporte(self, ident: int) -> None:
        r = self._reporte
        if not self.expansor or not r or r["id"] != ident:
            return
        if r["versao"] == "ia" or r["ia"]:
            r["versao"] = "copia" if r["versao"] == "ia" else "ia"
            return self._exibir_reporte(ident)
        if not str(self.cfg.get("gemini_api_key", "")).strip():
            return self._avisar("Falta a chave do Gemini: preencha gemini_api_key em config_painel.json.")
        if r.get("carregando"):
            return
        r["carregando"] = True
        self._popup_melhoria().mostrar("Reporte de bug · resumindo…", "Escrevendo com as suas palavras…",
                                       "A cópia do ticket continua no Ctrl+V   ·   Esc = fechar")
        cfg, mensagem = dict(self.cfg), r["dados"]["mensagem"]

        def trabalho() -> None:
            novo, erro = "", ""
            try:
                novo = resumir_reporte(mensagem, cfg)
            except RuntimeError as e:
                erro = str(e)
            except Exception:
                registrar_erro("resumir_reporte")
                erro = "Erro inesperado ao resumir o reporte (detalhes em erro_painel.log)."
            self.fila.put(("reporte_ia", ident, novo, erro))

        threading.Thread(target=trabalho, daemon=True).start()

    def _reporte_ia_pronto(self, ident: int, novo: str, erro: str) -> None:
        r = self._reporte
        if not r or r["id"] != ident:
            return
        r["carregando"] = False
        if erro or not novo.strip():
            self._avisar(erro or "O Gemini devolveu um texto vazio. A cópia do ticket continua no Ctrl+V.")
            return self._exibir_reporte(ident)
        r["ia"], r["versao"] = novo, "ia"
        self._exibir_reporte(ident)

    # ----- sugerir a resposta (Ctrl+F11) ---------------------------------------
    def _popup_sugestao(self) -> PopupSugestoes:
        if self._ps is None:
            self._ps = PopupSugestoes(self.root, lambda i: self.expansor.escolher_sugestao(i) if self.expansor else None)
        return self._ps

    def _iniciar_sugestao(self, html: str | None, texto: str | None, ident: int) -> None:
        def desistir(aviso: str) -> None:
            if self.expansor:
                self.expansor.cancelar_melhoria(ident)
            self._avisar(aviso)

        if not str(self.cfg.get("gemini_api_key", "")).strip():
            return desistir("Falta a chave do Gemini: preencha gemini_api_key em config_painel.json.")
        mensagem = (html_para_texto(html) if html else (texto or "")).strip()
        if not mensagem:
            return desistir("Não achei texto. Selecione a mensagem do jogador e tente de novo.")
        self._msg_sugestao = (ident, mensagem)
        self._msg_sugestao_t = time.time()
        if self.cfg.get("sugerir_local_primeiro", True):
            locais = busca_local_confiante(mensagem, list(self.respostas))
            casos = buscar_casos(mensagem, 3)
            if locais:                                       # certeza pela busca local: nenhuma chamada ao Gemini
                return self._mostrar_sugestao((locais + opcoes_de_casos(casos, 1, 0.35))[:4], "", ident, local=True)
            fortes = [c for c in casos if c["sim"] >= CASO_FORTE and (c["nota"] >= 4 or c["solucao"])]
            if fortes:                                       # caso real bem avaliado e bem parecido: também sem Gemini
                return self._mostrar_sugestao(opcoes_de_casos(fortes, 3, CASO_FORTE), "", ident, local=True)
        self._pedir_gemini_sugestao(ident, mensagem)

    def _pedir_gemini_sugestao(self, ident: int, mensagem: str) -> None:
        resumo = " ".join(mensagem.split())
        self._popup_melhoria().mostrar("Procurando a melhor resposta…", resumo[:420] + ("…" if len(resumo) > 420 else ""),
                                       "Clique na caixa de resposta e aperte Enter: cola assim que ficar pronto   ·   Esc = cancelar")
        cfg, respostas = dict(self.cfg), list(self.respostas)

        def trabalho() -> None:
            opcoes: list[dict[str, Any]] = []
            erro = ""
            try:
                opcoes = sugerir_respostas(mensagem, respostas, cfg)
            except RuntimeError as e:
                erro = str(e)
            except Exception:
                registrar_erro("sugerir_respostas")
                erro = "Erro inesperado ao sugerir a resposta (detalhes em erro_painel.log)."
            self.fila.put(("sugestao_pronta", opcoes, erro, ident))

        threading.Thread(target=trabalho, daemon=True).start()

    def _gemini_na_sugestao(self, ident: int) -> None:
        """Tab na lista da busca local: refaz a sugestão com o Gemini."""
        guardada = self._msg_sugestao
        if guardada and guardada[0] == ident and self.expansor and self.expansor.melhoria:
            if self._ps:
                self._ps.fechar()
            self._pedir_gemini_sugestao(ident, guardada[1])

    def _mostrar_sugestao(self, opcoes: list[dict[str, Any]], erro: str, ident: int, local: bool = False) -> None:
        if not self.expansor:
            return
        if erro or not opcoes:
            self.expansor.cancelar_melhoria(ident)
            self._avisar(erro or "Não consegui sugerir uma resposta. Tente de novo.")
            return
        fechamento = FECHAMENTO_OPCOES.get(str(self.cfg["fechamento"]), "")
        guardada = self._msg_sugestao
        if self.cfg.get("sugerir_registro_bug", True) and guardada and guardada[0] == ident:
            opcoes = com_registro_bug(opcoes, guardada[1], list(self.respostas))   # bug relatado: sempre pedir print/vídeo
        ops: list[dict[str, Any]] = []
        for o in opcoes:
            final = str(o["resposta"]).strip() + ("" if o.get("caso") else fechamento)   # resposta de caso real já vem fechada
            html = texto_para_html(final, str(self.cfg.get("html_linha_vazia") or "<p></p>")) if self.cfg["colar_como_html"] else None
            plano = texto_sem_marcacao(final)
            usos = list(o.get("usos") or ([o["atalho"]] if o.get("atalho") else []))
            if o.get("usos"):
                rotulo = "＋ " + " + ".join(f";{a}" for a in o["usos"])
            elif o.get("caso"):
                rotulo = str(o.get("rotulo") or "caso real")
            else:
                rotulo = f";{o['atalho']}" if o.get("atalho") else "✎ rascunho"
            guardada = self._msg_sugestao
            ops.append({"texto": plano, "html": html, "usos": usos, "caso": o.get("caso"), "bruto": str(o["resposta"]),
                        "rascunho": not o.get("atalho") and not o.get("usos") and o.get("caso") is None,
                        "pergunta": guardada[1] if guardada and guardada[0] == ident else "",
                        "rotulo": rotulo,
                        "titulo": str(o.get("titulo", "")), "preview": " ".join(plano.split())[:520]})
        resultado = self.expansor.sugestao_pronta(ident, ops, local=local)
        if resultado != "previa":
            return
        itens = [{"atalho": op["rotulo"], "titulo": op["titulo"], "preview": op["preview"]} for op in ops]
        self._popup_melhoria().fechar()
        if local:
            dica = "Clique na caixa de resposta e Enter cola  ·  ↑ ↓ troca  ·  Tab = perguntar ao Gemini  ·  Esc"
            topo = "Respostas sugeridas  ·  busca local, sem Gemini"
        else:
            dica = "Clique na caixa de resposta e aperte Enter para colar   ·   ↑ ↓ troca   ·   Esc = cancelar"
            topo = "Respostas sugeridas  ·  Gemini"
        self._popup_sugestao().mostrar("", itens, 0, dica, topo=topo, prefixo="")
        self._ps_desde = time.time()

    def _mostrar_melhoria(self, novo: str, erro: str, ident: int) -> None:
        if not self.expansor:
            return
        if erro or not novo.strip():
            self.expansor.cancelar_melhoria(ident)
            self._avisar(erro or "O Gemini devolveu um texto vazio. Tente de novo.")
            return
        final = novo.strip() + FECHAMENTO_OPCOES.get(str(self.cfg["fechamento"]), "")
        html = texto_para_html(final, str(self.cfg.get("html_linha_vazia") or "<p></p>")) if self.cfg["colar_como_html"] else None
        direto = not self.cfg.get("melhorar_previa", True)
        recente = self._msg_sugestao      # a mensagem do jogador, se você pediu sugestão há pouco
        pergunta = recente[1] if recente and time.time() - self._msg_sugestao_t < 1800 else ""
        resultado = self.expansor.melhoria_pronta(ident, texto_sem_marcacao(final), html, direto=direto,
                                                  aprender={"pergunta": pergunta, "resposta": novo.strip()})
        if resultado == "previa":
            self._popup_melhoria().mostrar("Texto melhorado", final,
                                           "Enter = colar no lugar do rascunho   ·   Esc = descartar   ·   Ctrl+Z desfaz depois")
