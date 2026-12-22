"""Linha de comando e início do programa."""
from __future__ import annotations

import sys

from . import ambiente
from .acervo import carregar_respostas
from .ajuda import AJUDA
from .area_transferencia import copiar_para_clipboard
from .busca import filtrar_respostas, formatar_resposta_final
from .configuracao import carregar_config
from .erros import mostrar_mensagem_so, registrar_erro
from .relatorios import abrir_lista_atalhos
from .sistema import importar_keyboard, instancia_unica, relancar_sem_console
from .texto import texto_para_html, texto_sem_marcacao
from .ui.janela import Aplicacao
from .wiki import atualizar_wiki_jogo


def executar_cli(args: list[str]) -> int:
    respostas = carregar_respostas()
    if "--listar" in args or "-l" in args:
        print(f"\nTotal de respostas cadastradas: {len(respostas)}\n")
        print(f"{'ATALHO':<22} | {'CATEGORIA':<26} | TÍTULO")
        print("-" * 98)
        for r in respostas:
            print(f";{str(r['atalho']):<21} | {str(r['categoria']):<26} | {r['titulo']}")
        return 0
    termo = " ".join(a for a in args if not a.startswith("-")).strip()
    achadas = filtrar_respostas(respostas, termo)
    if not achadas:
        print(f"Nenhuma resposta encontrada para: '{termo}'")
        return 1
    melhor = achadas[0]
    texto = formatar_resposta_final(melhor, "nenhum" if "--sem-final" in args else "padrao")
    cfg = carregar_config()
    html = texto_para_html(texto, str(cfg.get("html_linha_vazia") or "<p></p>")) if cfg["colar_como_html"] else None
    copiou = copiar_para_clipboard(texto_sem_marcacao(texto), html=html)
    print(f"=== [{melhor['atalho']}] {melhor['titulo']} ({melhor['categoria']}) ===\n")
    print(texto_sem_marcacao(texto))
    if copiou:
        print("\n[OK] Copiado para a área de transferência (Ctrl+V)!")
    return 0


def diagnostico_teclas() -> int:
    """Mostra o nome que o programa enxerga para cada tecla (útil p/ achar o ';')."""
    kb = importar_keyboard()
    print("Aperte teclas (inclusive o ;). Esc para sair.\n")
    kb.hook(lambda e: print(f"{e.event_type:5}  nome={e.name!r:12} scan_code={e.scan_code}"))
    kb.wait("esc")
    return 0


def principal() -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(errors="replace")  # type: ignore
        except Exception:
            pass
    ambiente.organizar_pastas()
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(AJUDA)
        return 0
    if "--teclas" in args:
        return diagnostico_teclas()
    if "--lista" in args:
        print("Lista de atalhos criada em:", abrir_lista_atalhos(carregar_respostas(), carregar_config()))
        return 0
    if "--atualizar-wiki" in args:
        url = str(carregar_config().get("wiki_jogo_url", "")).strip()
        if not url:
            print("wiki_jogo_url está vazio no config_painel.json.")
            return 1
        n = atualizar_wiki_jogo(url, forcar="--forcar" in args,
                                   progresso=lambda a, b: print(f"\r  página {a} de {b}", end="", flush=True))
        print(f"\nPronto: {n} páginas guardadas em {ambiente.ARQUIVO_WIKI_JOGO}")
        return 0
    if [a for a in args if not a.startswith("-")] or "--listar" in args or "-l" in args:
        return executar_cli(args)
    if relancar_sem_console(args):  # reabre sem a janela preta e este processo termina
        return 0
    if not instancia_unica():
        mostrar_mensagem_so("Painel de Suporte", "O programa já está aberto (veja a barra de tarefas).", erro=False)
        return 0
    Aplicacao(usar_expansor="--sem-expansor" not in args, minimizado="--minimizado" in args).executar()
    return 0


def executar_com_seguranca() -> None:
    """Qualquer erro vira uma mensagem na tela + log, em vez de a janela sumir."""
    try:
        sys.exit(principal())
    except SystemExit:
        raise
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(0)
    except BaseException as e:
        registrar_erro("falha fatal")
        mostrar_mensagem_so(
            "Painel de Suporte — erro",
            f"O programa encontrou um problema e não pôde continuar:\n\n{type(e).__name__}: {e}\n\n"
            f"Os detalhes foram gravados em:\n{ambiente.ARQUIVO_LOG}",
        )
        sys.exit(1)
