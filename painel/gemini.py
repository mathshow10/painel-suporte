"""Chamadas à API do Google Gemini e melhoria de rascunhos (Ctrl+F10).

Na camada gratuita cada modelo tem a própria cota. Quando um deles devolve 429, 404 ou 5xx, fica em pausa por um tempo e
o próximo da lista é usado.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from .configuracao import CONFIG_PADRAO
from .privacidade import anonimizar
from .texto import PALAVRAS_COMUNS, remover_acentos, remover_moldura_ticket, texto_sem_marcacao
from .usos import usos_de

REGRAS_IA = """Você é revisor de respostas do suporte do jogo online (MMO). Você recebe um RASCUNHO escrito pelo atendente e devolve a versão melhorada, no mesmo estilo das respostas oficiais da equipe (os EXEMPLOS).

REGRAS:
1. Mantenha o idioma do rascunho (normalmente português do Brasil). Tom humanizado, educado e empático, claro e objetivo, sem parecer robótico e sem textos longos.
2. Estrutura: empatia/contexto, depois explicação, depois orientação do que o jogador deve fazer.
3. Parágrafos curtos separados por UMA linha em branco. Sem tópicos nem listas, exceto em passo a passo (1., 2., 3. um embaixo do outro).
4. NÃO comece com "Olá" e NÃO coloque assinatura (o sistema do ticket já insere). NÃO termine com "Podemos ajudar em algo mais?" ou parecido (o programa adiciona).
5. Use **negrito** (dois asteriscos) em 1 a 4 trechos-chave: fato ou decisão central, termos importantes, nomes de botões/arquivos e prazos. Nunca na frase final.
6. NÃO invente fatos, prazos, valores ou políticas. Use só o que está no rascunho: não acrescente protocolos, números, links, e-mails, prazos nem passos que o rascunho não mencione. Os EXEMPLOS servem apenas de referência de tom e estrutura: não copie informações deles que o rascunho não contenha.
7. Preserve exatamente marcadores como [EMAIL_1] e [NUMERO_2], links e nomes próprios.
8. Corrija português e digitação sem mudar o sentido. Se o rascunho já estiver bom, mexa o mínimo.

Devolva APENAS o texto final, sem comentários, sem aspas e sem bloco de código."""


def escolher_exemplos(respostas: list[dict[str, object]], rascunho: str, quantos: int = 2) -> list[dict[str, object]]:
    """Acha no acervo as respostas mais parecidas com o rascunho (para a IA copiar o estilo)."""
    palavras = {p for p in re.findall(r"[a-z0-9]{4,}", remover_acentos(rascunho)) if p not in PALAVRAS_COMUNS}
    pontuadas = []
    for it in respostas:
        kws = " ".join(remover_acentos(str(k)) for k in it.get("palavras_chave", []))  # type: ignore
        base = remover_acentos(f"{it.get('atalho', '')} {it.get('titulo', '')} {kws}")
        corpo = set(re.findall(r"[a-z0-9]{4,}", remover_acentos(texto_sem_marcacao(str(it.get("resposta", ""))))))
        pont = sum(3 for p in palavras if p in base) + sum(1 for p in palavras if p in corpo)
        pontuadas.append((pont, usos_de(it.get("atalho", "")), it))
    pontuadas.sort(key=lambda x: (-x[0], -x[1]))
    return [it for _, _, it in pontuadas[:quantos]]


def montar_prompt_ia(rascunho: str, exemplos: list[dict[str, object]]) -> str:
    ex = "\n\n".join(f"--- EXEMPLO {i} ---\n{str(e.get('resposta', '')).strip()[:1000]}"
                     for i, e in enumerate(exemplos, 1))
    return f"EXEMPLOS DE RESPOSTAS OFICIAIS (só estilo e estrutura):\n\n{ex}\n\nRASCUNHO:\n<<<\n{rascunho.strip()}\n>>>"


def limpar_saida_ia(texto: str) -> str:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    blocos = re.findall(r"```[^\n]*\n(.*?)```", texto, re.S)
    texto = max(blocos, key=len) if blocos else texto.replace("```", "")
    return remover_moldura_ticket(texto)


_MODELOS_PAUSADOS: dict[str, float] = {}   # modelo -> até quando pular (cota esgotada, aposentado, instável)


def chamar_gemini(prompt: str, cfg: dict[str, Any], timeout: int = 12, sistema: str | None = None,
                  json_saida: bool = False) -> str:
    """Chama o Gemini; se todos os modelos estiverem sobrecarregados (503 é comum), tenta mais uma rodada."""
    try:
        return _chamar_gemini_uma_vez(prompt, cfg, timeout, sistema, json_saida)
    except RuntimeError as e:
        if not str(e).startswith("Não consegui falar"):
            raise                                  # chave recusada etc.: repetir não adianta
        time.sleep(1.5)
        return _chamar_gemini_uma_vez(prompt, cfg, timeout, sistema, json_saida)


def _chamar_gemini_uma_vez(prompt: str, cfg: dict[str, Any], timeout: int = 20, sistema: str | None = None,
                           json_saida: bool = False) -> str:
    """Chama a API do Gemini (tenta os modelos da lista, na ordem). Erros viram RuntimeError em português."""
    import urllib.error
    import urllib.request
    chave = str(cfg.get("gemini_api_key", "")).strip()
    if not chave:
        raise RuntimeError("Falta a chave do Gemini: preencha gemini_api_key em config_painel.json.")
    modelos = [m for m in cfg.get("gemini_modelos", []) if isinstance(m, str) and m.strip()]
    modelos = modelos or list(CONFIG_PADRAO["gemini_modelos"])
    nivel = str(cfg.get("gemini_raciocinio", "minimal")).strip()

    def montar(com_raciocinio: bool) -> bytes:
        gen: dict[str, Any] = {"temperature": 0.4}
        if json_saida:
            gen["responseMimeType"] = "application/json"
        if com_raciocinio and nivel:
            gen["thinkingConfig"] = {"thinkingLevel": nivel}   # raciocínio mínimo = resposta bem mais rápida
        return json.dumps({
            "systemInstruction": {"parts": [{"text": sistema or REGRAS_IA}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen,
        }).encode("utf-8")

    ultimo = "sem resposta"
    codigos: list[int] = []
    agora = time.time()
    livres = [m for m in modelos if _MODELOS_PAUSADOS.get(m, 0) <= agora]   # pula quem acabou de dar cota/404/erro
    for modelo in (livres or modelos):
        dados = None
        for com in ((True, False) if nivel else (False,)):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modelo.strip()}:generateContent",
                data=montar(com), headers={"Content-Type": "application/json", "x-goog-api-key": chave})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    dados = json.loads(r.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detalhe = ""
                try:
                    detalhe = str(json.loads(e.read().decode("utf-8")).get("error", {}).get("message", ""))
                except Exception:
                    pass
                if e.code in (401, 403) or (e.code == 400 and "api key" in detalhe.lower()):
                    raise RuntimeError("O Gemini recusou a chave (inválida ou sem permissão). Confira gemini_api_key.") from None
                ultimo = f"{modelo}: erro {e.code}"
                if e.code == 400 and com:
                    continue                      # esse modelo não aceita o nível de raciocínio: tenta sem ele
                codigos.append(e.code)
                # 429 = cota gratuita desse modelo acabou (30 min); 404 = modelo aposentado (1 dia); 5xx = instável (1 min)
                _MODELOS_PAUSADOS[modelo] = time.time() + {429: 1800, 404: 86400}.get(e.code, 60)
                break
            except Exception as e:  # sem internet, tempo esgotado...
                ultimo = f"{modelo}: {type(e).__name__}"
                codigos.append(0)
                _MODELOS_PAUSADOS[modelo] = time.time() + 60
                break
        if dados is None:
            continue
        try:
            partes = dados["candidates"][0]["content"]["parts"]
            texto = "".join(p.get("text", "") for p in partes).strip()
        except Exception:
            texto = ""
        if texto:
            return texto
        ultimo = f"{modelo}: resposta vazia ou bloqueada"
    if codigos and all(c == 429 for c in codigos):
        raise RuntimeError("A cota gratuita do Gemini acabou por agora (limite por minuto ou diário). Tente mais tarde "
                           "ou acrescente outros modelos em gemini_modelos no config.")
    raise RuntimeError(f"Não consegui falar com o Gemini ({ultimo}). Tente de novo em instantes.")


def melhorar_texto(rascunho: str, respostas: list[dict[str, object]], cfg: dict[str, Any]) -> str:
    limpo, mapa = anonimizar(rascunho)
    bruto = chamar_gemini(montar_prompt_ia(limpo, escolher_exemplos(respostas, limpo)), cfg)
    for marca, original in mapa.items():
        bruto = bruto.replace(marca, original)
    return limpar_saida_ia(bruto)
