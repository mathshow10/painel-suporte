"""Sistema operacional e caminhos usados pelo programa.

Os outros módulos leem os caminhos como ``ambiente.ARQUIVO_X``, e não com ``from .ambiente import``, para os testes
poderem apontar tudo para uma pasta temporária.
"""
from __future__ import annotations

import os
import sys

IS_WIN = sys.platform.startswith("win")

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # pasta do projeto (a de cima de painel/)
SCRIPT = os.path.join(APP_DIR, "painel_suporte.py")
ARQUIVO_ICONE_PNG = os.path.join(APP_DIR, "extensao_chrome", "icone128.png")   # logo usado na bandeja e na janela
ARQUIVO_CASOS = os.path.join(APP_DIR, "tickets_exemplo.json")   # no uso real: tickets coletados do seu sistema

# dados/: o que o programa lê e grava sozinho
PASTA_DADOS = os.path.join(APP_DIR, "dados")
PASTA_BACKUPS = os.path.join(PASTA_DADOS, "backups")            # uma cópia por dia, em AAAA-MM-DD/
ARQUIVO_CUSTOM = os.path.join(PASTA_DADOS, "respostas_custom_painel.json")
ARQUIVO_CONFIG = os.path.join(PASTA_DADOS, "config_painel.json")
ARQUIVO_LOG = os.path.join(PASTA_DADOS, "erro_painel.log")
ARQUIVO_USOS = os.path.join(PASTA_DADOS, "usos_painel.json")
ARQUIVO_WIKI_JOGO = os.path.join(PASTA_DADOS, "wiki_jogo_cache.json")
ARQUIVO_APRENDIDOS = os.path.join(PASTA_DADOS, "casos_aprendidos_painel.json")   # respostas que você aprovou e colou

# relatorios/: arquivos gerados para você ler
PASTA_RELATORIOS = os.path.join(APP_DIR, "relatorios")
ARQUIVO_LISTA = os.path.join(PASTA_RELATORIOS, "lista_atalhos.html")
ARQUIVO_SEM_RESULTADO = os.path.join(PASTA_RELATORIOS, "buscas_sem_resultado.csv")


def organizar_pastas() -> None:
    """Cria dados/ e relatorios/ e move para lá arquivos que ainda estejam soltos na pasta principal
    (ex.: depois de restaurar um backup antigo). Não sobrescreve nada que já exista na subpasta."""
    destinos = {
        PASTA_DADOS: ("respostas_custom_painel.json", "config_painel.json", "erro_painel.log", "usos_painel.json",
                      "wiki_jogo_cache.json", "casos_aprendidos_painel.json"),
        PASTA_RELATORIOS: ("lista_atalhos.html", "buscas_sem_resultado.csv"),
    }
    for pasta, nomes in destinos.items():
        try:
            os.makedirs(pasta, exist_ok=True)
        except OSError:
            continue
        for nome in nomes:
            antigo, novo = os.path.join(APP_DIR, nome), os.path.join(pasta, nome)
            try:
                if os.path.isfile(antigo) and not os.path.exists(novo):
                    os.replace(antigo, novo)
            except OSError:
                pass
