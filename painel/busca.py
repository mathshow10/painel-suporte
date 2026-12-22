"""Busca no acervo: a completa, da janela do painel, e a rápida, por atalho, do expansor."""
from __future__ import annotations

from .configuracao import FECHAMENTO_OPCOES
from .texto import remover_acentos, texto_sem_marcacao
from .usos import usos_de


def filtrar_respostas(
    respostas: list[dict[str, object]], termo: str, categoria: str = "Todas"
) -> list[dict[str, object]]:
    """Busca completa (painel): procura em atalho, palavras-chave, título e texto."""
    termo_norm = remover_acentos(termo)
    termos = [t for t in termo_norm.split() if t]
    achadas = []
    for item in respostas:
        if categoria != "Todas" and item.get("categoria") != categoria:
            continue
        if not termos:
            achadas.append((100, item))
            continue
        atalho = remover_acentos(str(item.get("atalho", "")))
        titulo = remover_acentos(str(item.get("titulo", "")))
        cat = remover_acentos(str(item.get("categoria", "")))
        corpo = remover_acentos(texto_sem_marcacao(str(item.get("resposta", ""))))
        kws = [remover_acentos(k) for k in item.get("palavras_chave", [])]  # type: ignore
        completo = f"{atalho} {' '.join(kws)} {titulo} {cat} {corpo}"
        if not all(t in completo for t in termos):
            continue
        score = 0
        if termo_norm == atalho:
            score += 1000
        elif atalho.startswith(termo_norm):
            score += 600
        if any(termo_norm == kw for kw in kws):
            score += 500
        elif any(kw.startswith(termo_norm) for kw in kws):
            score += 300
        if termo_norm in titulo:
            score += 150
        if termo_norm in corpo:
            score += 50
        achadas.append((score, item))
    # empate de pontuação: a mais usada vem primeiro, depois ordem alfabética
    achadas.sort(key=lambda x: (-x[0], -usos_de(x[1].get("atalho", "")), str(x[1].get("atalho", ""))))
    return [i for _, i in achadas]


def buscar_atalhos(
    respostas: list[dict[str, object]], prefixo: str, limite: int = 8
) -> list[dict[str, object]]:
    """Busca do expansor: foca no atalho/palavras-chave (não no corpo, p/ não gerar ruído)."""
    q = remover_acentos(prefixo)
    if not q:
        return []
    achadas = []
    for item in respostas:
        atalho = remover_acentos(str(item.get("atalho", "")))
        titulo = remover_acentos(str(item.get("titulo", "")))
        kws = [remover_acentos(k) for k in item.get("palavras_chave", [])]  # type: ignore
        score = 0
        if atalho == q:
            score = 1000
        elif atalho.startswith(q):
            score = 800
        elif any(kw.startswith(q) for kw in kws):
            score = 500
        elif q in atalho:
            score = 300
        elif any(q in kw for kw in kws):
            score = 200
        elif q in titulo:
            score = 100
        if score:
            achadas.append((score, atalho, item))
    # empate de pontuação (ex.: ;mor casa com várias): a mais usada vem primeiro
    achadas.sort(key=lambda x: (-x[0], -usos_de(x[2].get("atalho", "")), x[1]))
    return [i for _, _, i in achadas[:limite]]


def formatar_resposta_final(item: dict[str, object], modo_fechamento: str = "padrao") -> str:
    base = str(item.get("resposta", "")).strip()
    return base + FECHAMENTO_OPCOES.get(modo_fechamento, FECHAMENTO_OPCOES["padrao"])
