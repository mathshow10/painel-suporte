#!/usr/bin/env python3
"""Painel de Suporte: ponto de entrada. O código fica no pacote painel/.

Uso: python painel_suporte.py [atalho] [--listar] [--sem-expansor] [--minimizado]   (--help mostra tudo)
"""
from painel.cli import executar_com_seguranca

if __name__ == "__main__":
    executar_com_seguranca()
