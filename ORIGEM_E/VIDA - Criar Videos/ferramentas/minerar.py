# -*- coding: utf-8 -*-
"""Roda o minerador de regras, fórmulas e receitas do VID&A e grava no grafo + resumo (Claude, 18/11/2026).
É chamado no fim de cada volta do laço e do lote do Animar 3D; também pode rodar sozinho."""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import minerador  # noqa: E402

DESTINO = r'C:\Users\Douglas\Downloads\RELATORIOS_SAIDA_CLAUDE_douglas.cavasso\16NOV_vida_criar_videos\CONHECIMENTO_MINERADO.md'


def main():
    itens = minerador.minerar()
    novos, atualizados = minerador.gravar(itens)
    minerador.relatorio(itens, DESTINO)
    print(f'minerados {len(itens)} (regras {sum(i["tipo"] == "regra" for i in itens)}, fórmulas {sum(i["tipo"] == "padrao" for i in itens)}, '
          f'receitas {sum(i["tipo"] == "receita" for i in itens)}); novos {novos}, atualizados {atualizados}', flush=True)
    return itens


if __name__ == '__main__':
    main()
