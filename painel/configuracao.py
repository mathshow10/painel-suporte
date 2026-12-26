"""Configuração do usuário (dados/config_painel.json): valores padrão, leitura e gravação."""
from __future__ import annotations

import json
import os
from typing import Any

from . import ambiente
from .erros import registrar_erro

FECHAMENTO_OPCOES = {
    "padrao": "\n\nPodemos ajudar em algo mais?",
    "alternativo": "\n\nAjudamos em algo mais?",
    "nenhum": "",
}
FECHAMENTO_ROTULOS = [
    ("padrao", "Podemos ajudar em algo mais?"),
    ("alternativo", "Ajudamos em algo mais?"),
    ("nenhum", "Sem frase final (Ticket em andamento)"),
]

CONFIG_PADRAO: dict[str, Any] = {
    "expansor_ativo": True,          # liga/desliga o expansor global
    "gatilho": ";",                  # tecla que abre as sugestões
    "min_caracteres": 1,             # letras depois do ; para abrir a lista
    "max_sugestoes": 8,
    "enviar_automaticamente": True,  # Enter na lista = colar + enviar
    "tecla_envio": "enter",          # "enter" ou "ctrl+enter"
    "atraso_envio_ms": 300,          # espera entre colar e enviar
    "timeout_popup_s": 15,           # fecha a lista sozinha se ficar parada
    "fechamento": "padrao",          # padrao | alternativo | nenhum
    "fechar_para_bandeja": True,     # o X da janela manda para a bandeja (em vez de sair)
    "atalho_salvar": "ctrl+f9",  # guarda o texto escrito no ticket como nova resposta ("" desliga)
    "aviso_bandeja": False,          # já mostrou o aviso "continuo na bandeja"?
    "colar_como_html": True,         # cola também em HTML (parágrafos e linhas em branco do ticket)
    "html_linha_vazia": "<p></p>",   # como a linha em branco é representada (alternativa: "<p><br></p>")
    # depois de colar, o texto fica no clipboard (não volta o que estava antes): com o jogo aberto o anti-cheat barra
    # o Ctrl+V simulado, e assim basta você apertar Ctrl+V na mão
    "manter_no_clipboard": True,
    "processo_jogo": "",            # se esse processo estiver aberto, avisa para colar com Ctrl+V ("" desliga o aviso)
    "gemini_api_key": "",            # chave gratuita de aistudio.google.com (fica só neste arquivo)
    # tenta na ordem; na camada gratuita cada modelo tem a própria cota diária, então ter vários evita ficar sem
    "gemini_modelos": ["gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.1-flash-lite", "gemini-3.5-flash-lite",
                       "gemini-flash-lite-latest"],
    "atalho_melhorar": "ctrl+f10",   # melhora o texto selecionado no ticket com a IA ("" desliga)
    "melhorar_previa": True,         # mostra a versão melhorada perto do cursor (Enter cola, Esc descarta)
    "atalho_sugerir": "ctrl+f11",    # lê a mensagem do jogador selecionada e sugere a resposta certa ("" desliga)
    "atalho_resumo": "ctrl+f8",      # resume o ticket em português simples (selecione a conversa ou deixe sem seleção)
    "atalho_reporte": "ctrl+f7",     # monta o reporte de bug do Discord (Ticket / Jogador / mensagem) e copia
    "sugerir_registro_bug": True,    # Ctrl+F11: mensagem que parece bug ganha a opção ;pedirprint (pedir print/vídeo)
    "sugerir_local_primeiro": True,  # Ctrl+F11: se a busca local tem certeza, mostra sem gastar o Gemini (Tab = perguntar a ele)
    "popup_opacidade": 0.92,         # transparência das caixinhas (1.0 = opaca; 0.6 = bem transparente)
    "sugerir_wiki": True,            # sem resposta pronta que sirva, consulta as wikis abaixo para montar um rascunho
    "wiki_jogo_url": "",   # URL de uma wiki Next.js/sitemap do seu jogo (guardada no PC e consultada primeiro); "" desliga
    "wiki_jogo_dias": 7,          # de quantos em quantos dias confere se a wiki mudou (em segundo plano)
    "wikis": [],  # wikis MediaWiki (ex.: {"nome": "Wiki X", "api": "https://exemplo.fandom.com/api.php"})
    "gemini_raciocinio": "minimal",  # "minimal" = ~1,5 s (sem "pensar" muito); "" = padrão do modelo (~9 s)
    "cartao_no_ticket": True,        # cartão com a sugestão e o resumo dentro da página do ticket (extensão do Chrome)
    "cartao_resumo_min_mensagens": 5,   # o botão "Resumir" do cartão aparece a partir de tantas mensagens
    "sugestao_automatica": False,    # True = a IA prepara a sugestão sozinha quando você fica com um ticket aberto
    "sugestao_automatica_espera_s": 60,   # só depois de tantos segundos (se você responder antes, não gasta nada)
    "sugestao_automatica_max_hora": 20,   # limite por hora, para proteger a cota
    "menu_porta": 47391,             # menu do botão direito no Chrome (extensao_chrome/) fala com o programa nesta porta; 0 desliga
}


def carregar_config() -> dict[str, Any]:
    cfg = dict(CONFIG_PADRAO)
    try:
        if os.path.exists(ambiente.ARQUIVO_CONFIG):
            with open(ambiente.ARQUIVO_CONFIG, encoding="utf-8") as f:
                dados = json.load(f)
            if isinstance(dados, dict):
                for k, padrao in CONFIG_PADRAO.items():
                    if k in dados and type(dados[k]) is type(padrao):
                        cfg[k] = dados[k]
            if cfg.get("atalho_salvar") == "ctrl+shift+f9":  # padrão antigo: com Shift abria o DevTools do navegador
                cfg["atalho_salvar"] = CONFIG_PADRAO["atalho_salvar"]
    except Exception:
        registrar_erro("carregar_config")
    return cfg


def salvar_config(cfg: dict[str, Any]) -> None:
    try:
        with open(ambiente.ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        registrar_erro("salvar_config")
