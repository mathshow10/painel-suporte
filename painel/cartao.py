"""Cartão dentro da página do ticket: sugestão pronta, outra versão e resumo da conversa.

A extensão lê o ticket no sistema de tickets e manda para cá; este módulo decide o que mostrar. Consultar não gasta IA:
só gastam a sugestão automática (desligada por padrão) e os botões do cartão. Nada é enviado ao jogador: "Colar" só põe
o texto na caixa de resposta.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from .configuracao import FECHAMENTO_OPCOES
from .erros import registrar_erro
from .sugestoes import busca_local_confiante, com_registro_bug, responder_conversa, sugerir_respostas
from .texto import html_para_texto, remover_moldura_ticket, texto_para_html, texto_sem_marcacao
from .ticket import resumir_ticket
from .usos import registrar_uso

MODOS_CARTAO = ("cartao", "cartao_gerar", "cartao_resumo", "cartao_usado")
STATUS_EM_ABERTO = {"aberto", "pendente"}
PAUSA_DEPOIS_DE_ERRO_S = 300     # a sugestão automática só tenta de novo depois disso
LACUNA_S = 45                    # sem sinal da página por mais que isso = saiu do ticket: a espera recomeça
MAX_TICKETS = 40                 # tickets lembrados (só na memória)
MAX_CONVERSA = 9000              # letras da conversa que vão para a IA
MAX_MENSAGEM = 2000              # e de cada mensagem


def ler_ticket(texto: str) -> dict[str, Any] | None:
    """Confere e limpa o ticket que a extensão mandou. None = não dá para usar (formato inesperado ou sem mensagens)."""
    try:
        bruto = json.loads(texto)
        mensagens = []
        for m in bruto["mensagens"]:
            equipe = bool(m["equipe"])
            corpo = html_para_texto(str(m["html"])).replace("\xa0", " ")
            corpo = remover_moldura_ticket(corpo) if equipe else corpo
            if m.get("anexos"):
                corpo += f"\n(anexos: {int(m['anexos'])})"
            mensagens.append({"equipe": equipe, "interna": bool(m.get("interna")), "data": str(m.get("data", "")),
                              "texto": corpo.replace("**", "").strip()})
        ticket = {"id": str(bruto["id"]), "titulo": str(bruto.get("titulo", "")), "mensagens": mensagens,
                  "status": str(bruto.get("status", "")).strip().lower()}
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return ticket if mensagens and ticket["id"] else None


def _bloco(m: dict[str, Any], quem: str) -> str:
    return f"[{quem}, {m['data']}]\n{m['texto'][:MAX_MENSAGEM] or '(sem texto)'}"


def montar_conversa(ticket: dict[str, Any]) -> dict[str, Any]:
    """O que a sugestão usa: `conversa` (texto para a IA), `busca` (o que procurar no acervo: a 1ª mensagem + o que o
    jogador disse depois da última resposta), `respostas` (quantas vieram depois da 1ª) e `equipe_por_ultimo`.

    Nota interna fica de fora: o jogador não a vê, e a sugestão poderia contar o que há nela."""
    msgs = [m for m in ticket["mensagens"] if not m["interna"]]
    if not msgs:
        return {"conversa": "", "busca": "", "respostas": 0, "equipe_por_ultimo": True}
    blocos = [_bloco(m, "SUPORTE" if m["equipe"] else "JOGADOR") for m in msgs]
    finais: list[str] = []
    resta = MAX_CONVERSA - len(blocos[0])
    for bloco in reversed(blocos[1:]):                # conversa enorme: a 1ª mensagem + as mais recentes que couberem
        if finais and len(bloco) > resta:
            break
        finais.insert(0, bloco)
        resta -= len(bloco)
    if len(finais) < len(blocos) - 1:
        finais.insert(0, "[... mensagens do meio cortadas ...]")
    recentes: list[str] = []
    for m in reversed(msgs[1:]):
        if m["equipe"]:
            break
        recentes.insert(0, m["texto"])
    return {"conversa": "\n\n".join([blocos[0], *finais]), "busca": "\n".join([msgs[0]["texto"][:1500], *recentes])[:3000],
            "respostas": len(msgs) - 1, "equipe_por_ultimo": msgs[-1]["equipe"]}


def texto_para_resumo(ticket: dict[str, Any]) -> str:
    """A conversa inteira, com as notas internas marcadas: só a equipe lê o resumo."""
    def quem(m: dict[str, Any]) -> str:
        return "NOTA INTERNA DA EQUIPE" if m["interna"] else "SUPORTE" if m["equipe"] else "JOGADOR"
    return "\n\n".join([f"Título: {ticket['titulo']}", *(_bloco(m, quem(m)) for m in ticket["mensagens"])])


def montar_colagem(opcao: dict[str, Any], cfg: dict[str, Any]) -> tuple[str, str]:
    """(texto simples, HTML) de uma sugestão, com a frase final. Resposta de caso real já vem fechada."""
    fechamento = "" if opcao.get("caso") is not None else FECHAMENTO_OPCOES.get(str(cfg.get("fechamento")), "")
    final = str(opcao.get("resposta", "")).strip() + fechamento
    html = texto_para_html(final, str(cfg.get("html_linha_vazia") or "<p></p>")) if cfg.get("colar_como_html", True) else ""
    return texto_sem_marcacao(final), html


class CartaoDoTicket:
    """Guarda, só na memória, a sugestão e o resumo de cada ticket. As chamadas chegam pelas threads do servidor local."""

    def __init__(self, obter_cfg: Callable[[], dict[str, Any]], obter_respostas: Callable[[], list]) -> None:
        self.obter_cfg, self.obter_respostas = obter_cfg, obter_respostas
        self._lock = threading.Lock()
        self._tickets: dict[str, dict[str, Any]] = {}
        self._usos_da_ia: list[float] = []            # sugestões automáticas da última hora (limite por hora)

    def atender(self, modo: str, dados: dict[str, str]) -> dict[str, Any]:
        """`modo`: consultar ("cartao"), gerar ou pedir outra versão, resumir, ou avisar que uma sugestão foi colada."""
        cfg = dict(self.obter_cfg())
        ticket = ler_ticket(dados.get("ticket", ""))
        if not cfg.get("cartao_no_ticket", True) or not ticket or ticket["status"] not in STATUS_EM_ABERTO:
            return {"mostrar": False}
        n, lido = len(ticket["mensagens"]), montar_conversa(ticket)
        tem_chave = bool(str(cfg.get("gemini_api_key", "")).strip())
        falta = 0
        with self._lock:
            reg = self._registro(ticket["id"], lido["respostas"])   # nota interna nova não muda a sugestão
            if modo == "cartao":
                falta = self._sugestao_automatica(reg, lido, cfg, tem_chave)
            elif modo == "cartao_gerar" and tem_chave and not reg["sugerindo"]:
                self._comecar_sugestao(reg, lido, cfg)
            elif modo == "cartao_resumo" and tem_chave and not self._resumo_serve(reg, n):
                reg["resumo"] = {"estado": "fazendo", "texto": "", "n": n}
                self._em_outra_thread(self._resumir, reg, texto_para_resumo(ticket), n, cfg)
            usada = self._opcao_usada(reg, dados.get("selecao", ""), cfg) if modo == "cartao_usado" else None
            estado = self._estado(reg, lido, n, falta, cfg)
        if usada:
            for atalho in usada.get("usos") or [usada.get("atalho") or f"caso:{usada.get('caso')}"]:
                registrar_uso(atalho)
        if not tem_chave and not estado["opcoes"]:
            estado["aviso"] = "Sem a chave do Gemini (gemini_api_key), só aparecem respostas do acervo."
        return estado

    # ----- daqui para baixo, sempre com o lock (menos o que roda em outra thread) -----
    def _registro(self, ticket: str, respostas: int) -> dict[str, Any]:
        agora = time.time()
        reg = self._tickets.get(ticket)
        if reg is None:
            reg = self._tickets[ticket] = {"respostas": respostas, "opcoes": [], "sugerindo": False, "erro": "", "erro_t": 0.0,
                                           "procurou": False, "resumo": None, "desde": agora, "visto": agora}
        if reg["respostas"] != respostas:                             # chegou mensagem nova: a sugestão antiga não serve mais
            reg.update(respostas=respostas, opcoes=[], erro="", erro_t=0.0, procurou=False)
        if agora - reg["visto"] > LACUNA_S:
            reg["desde"] = agora
        reg["visto"] = agora
        parados = sorted((k for k, r in self._tickets.items() if not r["sugerindo"]), key=lambda k: self._tickets[k]["visto"])
        for antigo in parados[:max(0, len(self._tickets) - MAX_TICKETS)]:
            del self._tickets[antigo]
        return reg

    def _sugestao_automatica(self, reg: dict[str, Any], lido: dict[str, Any], cfg: dict[str, Any], tem_chave: bool) -> int:
        """Prepara a sugestão sozinha, se for o caso. Devolve quantos segundos faltam (0 = nada marcado)."""
        if reg["opcoes"] or reg["sugerindo"] or lido["equipe_por_ultimo"]:
            return 0
        if not reg["procurou"] and not lido["respostas"]:   # a busca local vem antes da IA e não gasta nada
            reg["procurou"] = True
            respostas = self.obter_respostas()
            locais = busca_local_confiante(lido["busca"], respostas)
            if locais:
                reg["opcoes"] = self._com_pedido_de_print(locais, lido, respostas, cfg)
                return 0
        agora = time.time()
        if not cfg.get("sugestao_automatica", False) or not tem_chave or agora - reg["erro_t"] < PAUSA_DEPOIS_DE_ERRO_S:
            return 0
        self._usos_da_ia = [t for t in self._usos_da_ia if agora - t < 3600]
        if len(self._usos_da_ia) >= int(cfg.get("sugestao_automatica_max_hora", 20)):
            return 0
        falta = int(cfg.get("sugestao_automatica_espera_s", 60)) - int(agora - reg["desde"])
        if falta > 0:
            return falta                              # se você responder antes disso, nada é gasto
        self._usos_da_ia.append(agora)
        self._comecar_sugestao(reg, lido, cfg)
        return 0

    def _comecar_sugestao(self, reg: dict[str, Any], lido: dict[str, Any], cfg: dict[str, Any]) -> None:
        reg["sugerindo"] = True
        self._em_outra_thread(self._sugerir, reg, lido, list(reg["opcoes"]), cfg)

    @staticmethod
    def _em_outra_thread(funcao: Callable[..., None], *args: Any) -> None:
        threading.Thread(target=funcao, args=args, daemon=True).start()

    @staticmethod
    def _resumo_serve(reg: dict[str, Any], n: int) -> bool:
        r = reg["resumo"]
        return bool(r) and (r["estado"] == "fazendo" or (r["estado"] == "pronto" and r["n"] == n))

    @staticmethod
    def _com_pedido_de_print(opcoes: list, lido: dict[str, Any], respostas: list, cfg: dict[str, Any]) -> list:
        return com_registro_bug(opcoes, lido["busca"], respostas) if cfg.get("sugerir_registro_bug", True) else opcoes

    @staticmethod
    def _opcao_usada(reg: dict[str, Any], texto: str, cfg: dict[str, Any]) -> dict[str, Any] | None:
        """A opção colada, achada pelo texto (a posição muda quando chega outra versão)."""
        opcao = next((o for o in reg["opcoes"] if montar_colagem(o, cfg)[0] == texto), None)
        return opcao if opcao and (opcao.get("usos") or opcao.get("atalho") or opcao.get("caso") is not None) else None

    @staticmethod
    def _estado(reg: dict[str, Any], lido: dict[str, Any], n: int, falta: int, cfg: dict[str, Any]) -> dict[str, Any]:
        opcoes = []
        for o in reg["opcoes"]:
            texto, html = montar_colagem(o, cfg)
            opcoes.append({"titulo": str(o.get("titulo", "")), "texto": texto, "html": html})
        aviso = reg["erro"]
        if not aviso and not opcoes and lido["equipe_por_ultimo"]:
            aviso = "A última mensagem é da equipe. Se quiser responder mesmo assim, use Gerar agora."
        resumo = reg["resumo"]
        return {
            "mostrar": True, "opcoes": opcoes, "mensagens": n, "falta": falta, "aviso": aviso,
            "estado": ("preparando" if reg["sugerindo"] else "pronta" if opcoes else "erro" if reg["erro"]
                       else "aguardando" if falta else "parada"),
            "pode_resumir": n >= int(cfg.get("cartao_resumo_min_mensagens", 5)),
            "resumo": {"estado": resumo["estado"], "texto": resumo["texto"], "antigo": resumo["n"] != n} if resumo else None,
        }

    # ----- em outra thread -----------------------------------------------------
    def _sugerir(self, reg: dict[str, Any], lido: dict[str, Any], anteriores: list, cfg: dict[str, Any]) -> None:
        novas: list[dict[str, Any]] = []
        erro = ""
        try:
            respostas = list(self.obter_respostas())
            if lido["respostas"] or anteriores:       # conversa em andamento, ou "outra versão": a IA escreve uma resposta
                novas = responder_conversa(lido["conversa"], lido["busca"], respostas, cfg)
            else:
                novas = self._com_pedido_de_print(sugerir_respostas(lido["busca"], respostas, cfg), lido, respostas, cfg)
        except RuntimeError as e:
            erro = str(e) or "O Gemini não respondeu."
        except Exception:
            registrar_erro("sugestao do cartao")
            erro = "Erro inesperado ao preparar a sugestão (detalhes em erro_painel.log)."
        with self._lock:
            reg["sugerindo"] = False
            if reg["respostas"] == lido["respostas"]:                         # chegou mensagem nova enquanto a IA escrevia: descarta
                reg.update(erro=erro, erro_t=time.time() if erro else 0.0, opcoes=(novas + anteriores)[:6])

    def _resumir(self, reg: dict[str, Any], conversa: str, n: int, cfg: dict[str, Any]) -> None:
        estado, texto = "pronto", ""
        try:
            texto = resumir_ticket(conversa, cfg)
            if not texto:
                estado, texto = "erro", "O Gemini devolveu um resumo vazio. Tente de novo."
        except RuntimeError as e:
            estado, texto = "erro", str(e) or "O Gemini não respondeu."
        except Exception:
            registrar_erro("resumo do cartao")
            estado, texto = "erro", "Erro inesperado ao resumir (detalhes em erro_painel.log)."
        with self._lock:
            reg["resumo"] = {"estado": estado, "texto": texto, "n": n}
