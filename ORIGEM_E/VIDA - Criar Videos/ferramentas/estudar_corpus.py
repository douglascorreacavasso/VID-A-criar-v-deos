# -*- coding: utf-8 -*-
"""Estuda o corpus inteiro e grava no grafo do VID&A (Claude, 16/11/2026). Um vídeo por vez, num processo só.
Uso: python estudar_corpus.py   (pode parar e rodar de novo: refaz só o que falta, a não ser com --tudo)"""
import json
import os
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import corpus, grafo  # noqa: E402

try:
    sys.path.insert(0, r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\FABRICA_REGRAS_V1\DESTILACAO_PAGINADA_V1')
    import paginacao
    paginacao.limitar(os.getpid(), 3)          # teto rígido de 3 GB de RAM residente para este processo
except Exception as ex:
    print('aviso: sem teto de RAM:', ex)


def main():
    tudo = '--tudo' in sys.argv
    g = grafo.Grafo()
    print('grafo:', g.caminho, 'ok' if g.ok else g.erro, flush=True)
    feitos, t0 = [], time.time()
    for item in corpus.listar():
        if item['estudado'] and not tudo:
            continue
        t = time.time()
        try:
            r = corpus.estudar(item['id'])
            rec = g.aprender_corpus(r) if g.ok else None
            feitos.append({'id': item['id'], 'titulo': item['titulo'], 'segundos': round(time.time() - t, 1), 'no_grafo': rec, **r['resumo']})
            print(json.dumps(feitos[-1], ensure_ascii=False)[:600], flush=True)
        except Exception as ex:
            print(json.dumps({'id': item['id'], 'erro': repr(ex)[:300]}, ensure_ascii=False), flush=True)
    print(f'FIM: {len(feitos)} estudados em {time.time() - t0:.0f} s', flush=True)
    if g.ok:
        print(json.dumps({k: v for k, v in g.resumo().items() if k in ('nos', 'arestas', 'episodios', 'camadas')}, ensure_ascii=False))
        g.fechar()
        time.sleep(1)


if __name__ == '__main__':
    main()
