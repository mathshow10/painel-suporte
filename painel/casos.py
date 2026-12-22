"""Casos parecidos: acha tickets já respondidos pela semelhança das palavras raras (idf), sem usar IA.

O arquivo de tickets traz pergunta, respostas e nota do jogador. Respostas de 4 e 5 estrelas e as marcadas como solução
pesam mais, e as de 1 e 2 estrelas nunca viram modelo.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any

from . import ambiente
from .erros import registrar_erro
from .privacidade import mascarar_texto
from .texto import PALAVRAS_COMUNS, remover_acentos, so_palavras
from .usos import usos_de

CASO_FORTE = 0.45        # similaridade mínima para mostrar casos reais sem chamar o Gemini

_APRENDIDOS_LOCK = threading.Lock()


def _mtime(caminho: str) -> float | None:
    try:
        return os.path.getmtime(caminho)
    except OSError:
        return None


def _ler_aprendidos() -> list[dict[str, Any]]:
    try:
        if os.path.exists(ambiente.ARQUIVO_APRENDIDOS):
            with open(ambiente.ARQUIVO_APRENDIDOS, encoding="utf-8") as f:
                dados = json.load(f)
            if isinstance(dados, list):
                return [x for x in dados if isinstance(x, dict)]
    except Exception:
        registrar_erro("ler casos_aprendidos_painel.json")
    return []


def aprender_caso(pergunta: str, resposta: str, origem: str = "rascunho") -> bool:
    """Guarda uma resposta que você aprovou (rascunho colado ou texto melhorado) para aparecer nas próximas buscas.
    Mascara e-mail/IP/números; ignora repetidas e textos curtos. Nunca derruba o programa."""
    try:
        resposta = mascarar_texto(resposta.strip())
        pergunta = mascarar_texto(pergunta.strip())[:900]
        if len(resposta) < 120:
            return False
        chave = so_palavras(resposta)[:90]
        with _APRENDIDOS_LOCK:
            lista = _ler_aprendidos()
            if any(so_palavras(next((str(t) for e, t in (x.get("m") or []) if e), ""))[:90] == chave for x in lista):
                return False                                   # já aprendida
            n = max([int(str(x.get("id"))[1:]) for x in lista if re.fullmatch(r"L\d+", str(x.get("id", "")))] + [0]) + 1
            titulo = ((pergunta or resposta).split("\n")[0]).strip()[:60]
            lista.append({"id": f"L{n}", "t": titulo, "c": "aprendida", "f": time.strftime("%Y-%m-%d %H:%M"), "n": 0,
                          "s": 1, "aprendida": True, "origem": origem, "m": [[0, pergunta], [1, resposta]]})
            tmp = ambiente.ARQUIVO_APRENDIDOS + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(lista, f, ensure_ascii=False, indent=1)
            os.replace(tmp, ambiente.ARQUIVO_APRENDIDOS)
        return True
    except Exception:
        registrar_erro("aprender_caso")
        return False


_CASOS: dict[str, Any] = {"mtime": None, "lista": [], "idf": {}}
_CASOS_LOCK = threading.Lock()
_MARCADORES_CASO = re.compile(r"\[(?:JOGADOR|EMAIL|NUMERO|IP)\]")
_ENCERRAMENTO_CASO = re.compile(r"(?i)^(ficamos felizes|que bom|fico feliz|agradecemos por entrar em contato|ticket (encerrado|finalizado))")

_STOP_CASO = set("""bom boa dia tarde noite ola oi equipe pessoal suporte staff gostaria queria quero saber favor
obrigado obrigada abraco ticket mensagem ajuda ajudar preciso problema duvida pergunta tudo bem aqui ainda
muito pois entao assim vcs voces vez vezes algum alguma alguem fazer fiz feito tenho tinha estou esta estao
personagem char item itens volta jogo game servidor server posso pode consigo consegui tem ter como qual
quando porque conta jogador player agora hoje ontem dias horas pra para
nao que com por uma meu minha mas mais ele ela foi estava sem dos das nos nem sei ser ate mesmo mesma tipo coisa algo nada
fica fui vai vou faz era seu sua seus suas esse essa esses essas isso aquele onde cada nova novo nesse nessa dar dei
anexo anexos http https www png jpeg jpg whatsapp image imgur replie replies mostrando segue atencao agradeco poderia
poderiam gentileza acredito entao tambem ainda apos desde sobre durante entre depois antes todos todas tudo todo toda
sao foram sera seria existe conseguindo conseguir tentei tentando tentar acabei normal normalmente aparece aparecendo
2026 2025 solicitacao verificar verifiquei""".split())

_SINONIMOS_CASO = {"bp": "pass", "passe": "pass", "hackeado": "hacked", "hackearam": "hacked",
                   "roubaram": "hacked", "invadiram": "hacked", "invadida": "hacked", "estorno": "reembolso",
                   "devolucao": "reembolso", "ressarcimento": "reembolso", "ressarcir": "reembolso"}

# Assuntos-chave do jogo: quando a mensagem e o caso falam do MESMO assunto, o caso ganha um bônus na busca
# (mesmo que as outras palavras sejam diferentes). Frases em minúsculas e sem acento; o plural é aceito.
TERMOS_CHAVE = [
    "conta", "senha", "email", "autenticador", "2fa", "hacked", "pagamento", "pix", "reembolso", "estorno", "loja", "item",
    "compra", "entrega", "evento", "recompensa", "passe", "batalha", "lag", "queda", "servidor", "morte", "ban", "denuncia",
    "chat", "pet", "client", "launcher", "tela preta", "antivirus", "manutencao", "sugestao", "mercado", "guild", "personagem",
]
_RE_TERMOS_CHAVE = [(t, re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"s?(?![a-z0-9])")) for t in TERMOS_CHAVE]


def termos_chave_de(texto: str) -> frozenset:
    """Assuntos-chave (TERMOS_CHAVE) citados no texto."""
    base = " ".join(re.sub(r"[^a-z0-9]+", " ", remover_acentos(texto)).split())
    return frozenset(t for t, rx in _RE_TERMOS_CHAVE if rx.search(base))


def _tokens_caso(texto: str) -> list[str]:
    """Palavras que importam para comparar casos (sem saudações, plural simplificado; sinônimos)."""
    saida = []
    for w in re.findall(r"[a-z0-9]{2,}", remover_acentos(texto)):
        w = _SINONIMOS_CASO.get(w, w)
        if len(w) < 3 or w in PALAVRAS_COMUNS or w in _STOP_CASO:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        saida.append(_SINONIMOS_CASO.get(w, w))
    return saida


def carregar_casos() -> list[dict[str, Any]]:
    """Lê tickets_coletados.json (recarrega sozinho se o arquivo mudar) e devolve os casos úteis."""
    import math
    mtime = (_mtime(ambiente.ARQUIVO_CASOS), _mtime(ambiente.ARQUIVO_APRENDIDOS))
    if mtime == (None, None):
        return []
    with _CASOS_LOCK:
        if _CASOS["mtime"] == mtime:
            return _CASOS["lista"]
        casos: list[dict[str, Any]] = []
        try:
            itens: list[Any] = []
            if mtime[0] is not None:
                with open(ambiente.ARQUIVO_CASOS, encoding="utf-8") as f:
                    dados = json.load(f)
                itens += list(dados.values() if isinstance(dados, dict) else dados)
            itens += _ler_aprendidos()
            for r in itens:
                msgs = r.get("m") or []
                nota = int(r.get("n") or 0)
                if 0 < nota <= 2:
                    continue                                   # mal avaliado: não serve de modelo
                jogador = next((str(t) for e, t in msgs if not e and str(t).strip()), "")
                equipe = [(i, str(t)) for i, (e, t) in enumerate(msgs)
                          if e and len(str(t).strip()) >= 120 and not _ENCERRAMENTO_CASO.match(str(t).strip())]
                if not equipe:
                    continue
                if not jogador and r.get("aprendida"):         # texto que você escreveu sem a pergunta: acha-se pelo assunto
                    jogador = equipe[-1][1][:600]
                if not jogador:
                    continue
                sol = int(r.get("s", -1) if r.get("s") is not None else -1)
                escolhida = next((t for i, t in equipe if i == sol), "")
                if not escolhida:                              # a última resposta de verdade (não o "ficamos felizes...")
                    escolhida = next((t for i, t in reversed(equipe) if len(t) >= 200), max((t for _, t in equipe), key=len))
                escolhida = re.sub(r'\s*\n\s*["“”][^\n]*["“”]\s*$', "", escolhida)       # comentário do jogador na avaliação
                peso = {5: 3.0, 4: 2.2, 3: 1.0}.get(nota, 1.0) + (0.6 if sol >= 0 else 0.0)
                if r.get("aprendida"):
                    peso = 3.0                                 # resposta que você mesmo aprovou e colou
                titulo = str(r.get("t", ""))
                tokens = {t: 1 for t in _tokens_caso(jogador[:1500])}
                for t in _tokens_caso(titulo):
                    tokens[t] = 2                              # palavras do título pesam mais
                casos.append({"id": r.get("id"), "titulo": titulo, "categoria": str(r.get("c", "")), "nota": nota,
                              "solucao": sol >= 0, "peso": peso, "pergunta": jogador, "resposta": escolhida.strip(),
                              "aprendida": bool(r.get("aprendida")), "tf": tokens,
                              "kw": termos_chave_de(f"{titulo} {jogador[:1500]}"),     # assuntos que o jogador citou
                              "kwr": termos_chave_de(escolhida[:1500])})               # assuntos que a resposta cita
        except Exception:
            registrar_erro("ler tickets_coletados.json")
            return []
        df: dict[str, int] = {}
        for c in casos:
            for t in c["tf"]:
                df[t] = df.get(t, 0) + 1
        n = len(casos)
        idf = {t: math.log((n + 1) / (v + 0.5)) + 1.0 for t, v in df.items()}
        for c in casos:
            c["norma"] = math.sqrt(sum((v * idf[t]) ** 2 for t, v in c["tf"].items())) or 1.0
        _CASOS.update({"mtime": mtime, "lista": casos, "idf": idf})
        return casos


def buscar_casos(mensagem: str, quantos: int = 3, minimo: float = 0.15) -> list[dict[str, Any]]:
    """Casos reais mais parecidos com a mensagem (similaridade por palavras raras, com bônus para nota alta)."""
    import math
    casos = carregar_casos()
    palavras = set(_tokens_caso(mensagem))
    if not casos or not palavras:
        return []
    idf = _CASOS["idf"]
    qn = math.sqrt(sum(idf.get(t, 1.0) ** 2 for t in palavras)) or 1.0
    kw_q = termos_chave_de(mensagem)
    achados: list[tuple[float, dict[str, Any]]] = []
    for c in casos:
        comuns = [t for t in palavras if t in c["tf"]]
        kw = kw_q & c["kw"]                                    # mesmo assunto-chave (loja, passe, evento...)
        kwr = kw_q & c["kwr"]
        if not comuns and not kw:
            continue
        if not kw and len(palavras) >= 3 and len(comuns) < 2 and max(idf.get(t, 1.0) for t in comuns) < 3.2:
            continue                                           # uma única palavra comum e fraca não é "parecido"
        dot = sum(c["tf"][t] * idf.get(t, 1.0) ** 2 for t in comuns)
        cobre = sum(idf.get(t, 1.0) ** 2 for t in comuns) / (qn * qn)                      # quanto da pergunta o caso cobre
        sim = 0.6 * cobre + 0.4 * (dot / (qn * c["norma"])) + min(0.2, 0.08 * len(kw)) + min(0.06, 0.03 * len(kwr))   # + cosseno + bônus do assunto
        sim *= min(1.0, (len(palavras) + 1) / 4)               # mensagem de 1–2 palavras úteis: pouca certeza
        if sim >= minimo:
            usos = 1.0 + min(0.25, 0.05 * usos_de(f"caso:{c['id']}"))      # casos que você já colou sobem na lista
            achados.append((sim * (0.6 + 0.4 * min(c["peso"], 3.6) / 3.6) * usos, dict(c, sim=sim)))
    achados.sort(key=lambda x: -x[0])
    saida: list[dict[str, Any]] = []
    vistos: set = set()
    for _, c in achados:
        chave = c["resposta"][:90]
        if chave in vistos:
            continue                                           # várias respostas iguais (ex.: modelo de recusa): uma só
        vistos.add(chave)
        saida.append(c)
        if len(saida) >= quantos:
            break
    return saida


def opcoes_de_casos(casos: list[dict[str, Any]], maximo: int = 2, minimo_sim: float = 0.3) -> list[dict[str, Any]]:
    """Casos como opções do popup (a resposta que já foi dada, com a nota do jogador no título)."""
    opcoes = []
    for c in casos:
        bom = c["nota"] >= 4 or c["solucao"]
        if c["sim"] < (minimo_sim if bom else max(minimo_sim, 0.6)):    # sem nota boa, só se for MUITO parecido
            continue
        estrelas = f"★{c['nota']}" if c["nota"] else "sem nota"
        if c["solucao"] and not c["nota"]:
            estrelas = "solução"
        if c.get("aprendida"):
            estrelas = "✎ aprendida"
        aviso = "  ·  edite os [ ]" if _MARCADORES_CASO.search(c["resposta"]) else ""
        opcoes.append({"atalho": "", "caso": c["id"], "pergunta_caso": c["pergunta"],
                       "rotulo": estrelas if c.get("aprendida") else f"{estrelas} #{c['id']}",
                       "titulo": f"Caso parecido · {c['titulo'][:55]}{aviso}", "resposta": c["resposta"]})
        if len(opcoes) >= maximo:
            break
    return opcoes
