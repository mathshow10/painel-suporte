"""Consulta às wikis do jogo, para montar rascunhos quando não há resposta pronta.

São dois tipos: wikis MediaWiki, consultadas pela API, e a wiki do próprio jogo, baixada pelo sitemap e guardada no PC.
"""
from __future__ import annotations

import html as _html
import json
import os
import re
import threading
import time
from typing import Any, Callable

from . import ambiente
from .erros import registrar_erro
from .texto import PALAVRAS_COMUNS, remover_acentos

_CACHE_WIKI: dict[str, list[tuple[str, str, str]]] = {}


def _extrato_html(h: str, limite: int = 900) -> str:
    h = re.sub(r"(?is)<(script|style|table|aside|figure|sup)[^>]*>.*?</\1>", " ", h)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", h))
    t = re.sub(r"\[\d+\]", "", t)
    return re.sub(r"\s+", " ", t).strip()[:limite]


def buscar_wiki(termo: str, wikis: list[Any], paginas: int = 2, timeout: int = 8) -> list[tuple[str, str, str]]:
    """Busca o termo nas wikis (API MediaWiki, ex.: Fandom) e devolve [(wiki, título, resumo)]."""
    import urllib.parse
    import urllib.request
    termo = " ".join(termo.split())[:80]
    chave = remover_acentos(termo)
    if not chave or not wikis:
        return []
    if chave in _CACHE_WIKI:
        return _CACHE_WIKI[chave]

    def api(base: str, **params: Any) -> dict[str, Any]:
        params["format"] = "json"
        req = urllib.request.Request(base + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": "PainelSuporte/1.0 (atendimento; uso interno)"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    achados: list[tuple[str, str, str]] = []
    for w in wikis:
        if not isinstance(w, dict):
            continue
        base = str(w.get("api", "")).strip()
        nome = str(w.get("nome") or base)
        if not base.startswith("https://"):
            continue
        try:
            busca = api(base, action="query", list="search", srsearch=termo, srlimit=paginas)
            itens = busca.get("query", {}).get("search", [])[:paginas]

            def pagina(item: dict[str, Any], base: str = base) -> str:
                pag = api(base, action="parse", page=item["title"], prop="text", section=0,
                          redirects=1, disableeditsection=1)
                return _extrato_html(pag["parse"]["text"]["*"])

            if itens:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=len(itens)) as ex:   # páginas em paralelo
                    for item, resumo in zip(itens, ex.map(pagina, itens)):
                        if resumo:
                            achados.append((nome, str(item["title"]), resumo))
        except Exception:
            registrar_erro(f"buscar_wiki {nome}")
    _CACHE_WIKI[chave] = achados
    return achados


FORMATO_WIKI_JOGO = 3   # sobe quando muda a extração do texto (força baixar de novo)
_WIKI_JOGO: dict[str, Any] = {"indice": None}
_WIKI_JOGO_LOCK = threading.Lock()


def _baixar_texto(url: str, timeout: int = 30) -> str:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "PainelSuporte/1.0 (atendimento; uso interno)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def _texto_do_fluxo(h: str) -> str:
    """Páginas montadas no navegador: o texto vem no fluxo de dados do Next.js (self.__next_f.push)."""
    try:
        partes = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', h)
        fluxo = "".join(json.loads(x) for x in partes)
        i = fluxo.find('"h1",null')           # o título da página; antes dele só há menu
        if i > 0:
            fluxo = fluxo[i:]
        textos = [json.loads('"' + t + '"') for t in re.findall(r'"children":"((?:[^"\\]|\\.)*)"', fluxo)]
        return re.sub(r"\s+", " ", " ".join(t.strip() for t in textos if len(t.strip()) >= 2 and not t.startswith("$"))).strip()
    except Exception:
        return ""


def _texto_pagina_wiki(h: str) -> tuple[str, str]:
    """(título, texto) de uma página da wiki, sem o menu do site."""
    bruto = h
    m = re.search(r"<title>(.*?)</title>", h, re.S)
    titulo = _html.unescape(m.group(1)).split(" | ")[0].strip() if m else ""
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    i = h.find("flex min-w-0 max-w-9xl")      # contêiner do conteúdo (o menu lateral fica antes dele)
    achou_miolo = True
    if i >= 0:
        h = h[h.find(">", i) + 1:]
    else:
        j = h.find("<h1")
        achou_miolo = j > 0
        h = h[j:] if achou_miolo else h
    texto = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
    if len(texto) < 600 or not achou_miolo:
        alt = _texto_do_fluxo(bruto)
        if len(alt) > len(texto):
            texto = alt
    return titulo, texto


def ler_cache_wiki_jogo() -> dict[str, Any]:
    try:
        if os.path.exists(ambiente.ARQUIVO_WIKI_JOGO):
            with open(ambiente.ARQUIVO_WIKI_JOGO, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
    except Exception:
        registrar_erro("ler wiki_jogo_cache.json")
    return {}


def _salvar_cache_wiki_jogo(paginas: dict[str, Any]) -> None:
    tmp = ambiente.ARQUIVO_WIKI_JOGO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"atualizado": time.time(), "formato": FORMATO_WIKI_JOGO, "paginas": paginas}, f, ensure_ascii=False)
    os.replace(tmp, ambiente.ARQUIVO_WIKI_JOGO)
    with _WIKI_JOGO_LOCK:
        _WIKI_JOGO["indice"] = None   # recarrega na próxima busca


def atualizar_wiki_jogo(base_url: str, forcar: bool = False, progresso: Callable[[int, int], None] | None = None) -> int:
    """Guarda a wiki do jogo no PC (só páginas novas ou alteradas, 1 s entre uma e outra, como o robots.txt pede)."""
    from urllib.parse import urlparse
    base_url = base_url.strip().rstrip("/")
    u = urlparse(base_url)
    sitemap = _baixar_texto(f"{u.scheme}://{u.netloc}/sitemap.xml")
    paginas = {loc.strip(): (lm or "").strip()
               for loc, lm in re.findall(r"<url>\s*<loc>(.*?)</loc>(?:\s*<lastmod>(.*?)</lastmod>)?", sitemap, re.S)
               if loc.strip().startswith(base_url)}
    if not paginas:
        raise RuntimeError("Não achei páginas da wiki no sitemap.")
    antigo = ler_cache_wiki_jogo()
    forcar = forcar or antigo.get("formato") != FORMATO_WIKI_JOGO     # mudou a forma de extrair o texto: refaz tudo
    guardadas = {k: v for k, v in (antigo.get("paginas") or {}).items() if k in paginas}
    pendentes = [k for k, lm in paginas.items() if forcar or k not in guardadas or guardadas[k].get("lastmod") != lm]
    for n, url in enumerate(pendentes, 1):
        try:
            titulo, texto = _texto_pagina_wiki(_baixar_texto(url))
            if texto:
                guardadas[url] = {"titulo": titulo, "texto": texto[:8000], "lastmod": paginas[url]}
        except Exception:
            registrar_erro(f"atualizar_wiki_jogo {url}")
        if progresso:
            progresso(n, len(pendentes))
        if n % 20 == 0:
            _salvar_cache_wiki_jogo(guardadas)
        time.sleep(1.0)
    _salvar_cache_wiki_jogo(guardadas)
    return len(guardadas)


def _indice_wiki_jogo() -> list[dict[str, str]]:
    with _WIKI_JOGO_LOCK:
        if _WIKI_JOGO["indice"] is None:
            lista: list[dict[str, str]] = []
            for url, pg in (ler_cache_wiki_jogo().get("paginas") or {}).items():
                titulo, texto = str(pg.get("titulo", "")), str(pg.get("texto", ""))
                lista.append({"url": url, "titulo": titulo, "texto": texto,
                              "titulo_n": remover_acentos(titulo), "texto_n": remover_acentos(texto)})
            _WIKI_JOGO["indice"] = lista
        return _WIKI_JOGO["indice"]


def buscar_wiki_jogo(consulta: str, quantas: int = 3, tamanho: int = 1300) -> list[tuple[str, str, str]]:
    """Procura nas páginas guardadas da wiki do jogo e devolve [(wiki, título, trecho)]."""
    palavras = [w for w in dict.fromkeys(re.findall(r"[a-z0-9]{3,}", remover_acentos(consulta))) if w not in PALAVRAS_COMUNS]
    if not palavras:
        return []
    pontuadas = []
    for pg in _indice_wiki_jogo():
        pont, achou, pos = 0, 0, -1
        for w in palavras:
            c = pg["texto_n"].count(w)
            no_titulo = w in pg["titulo_n"]
            if c or no_titulo:
                achou += 1
                pont += (10 if no_titulo else 0) + min(c, 5)
                if pos < 0 and c:
                    pos = pg["texto_n"].find(w)
        if achou and (achou >= 2 or pont >= 10 or len(palavras) == 1):
            pontuadas.append((pont + achou * 3, pg, pos))
    def versao(titulo: str) -> int:             # "Season 05" -> 5, "Halloween 2026" -> 2026: empate = a mais recente primeiro
        m = re.search(r"(\d+)\s*$", titulo)
        return int(m.group(1)) if m else 0

    # páginas da mesma família ("Season 03", "Season 05"...): fica só a versão mais recente, para não misturar
    # fatos de temporadas diferentes (a não ser que a pergunta cite o número da outra)
    melhor_da_familia: dict[str, tuple[int, int]] = {}
    for pont, pg, _ in pontuadas:
        fam = re.sub(r"\s*\d+\s*$", "", pg["titulo"]).lower()
        v = versao(pg["titulo"])
        if fam not in melhor_da_familia or v > melhor_da_familia[fam][1]:
            melhor_da_familia[fam] = (pont, v)
    citados = set(re.findall(r"\d+", consulta))
    pontuadas = [(pont, pg, pos) for pont, pg, pos in pontuadas
                 if not re.search(r"\d+\s*$", pg["titulo"])
                 or versao(pg["titulo"]) == melhor_da_familia[re.sub(r"\s*\d+\s*$", "", pg["titulo"]).lower()][1]
                 or str(versao(pg["titulo"])) in citados or f"{versao(pg['titulo']):02d}" in citados]
    pontuadas.sort(key=lambda x: (-x[0], -versao(x[1]["titulo"])))
    saida = []
    for _, pg, pos in pontuadas[:quantas]:
        inicio = max(0, pos - 150) if pos >= 0 else 0
        saida.append(("Wiki do Jogo", pg["titulo"], pg["texto"][inicio:inicio + tamanho]))
    return saida
