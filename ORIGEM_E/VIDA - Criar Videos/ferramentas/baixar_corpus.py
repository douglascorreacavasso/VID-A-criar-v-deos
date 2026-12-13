# -*- coding: utf-8 -*-
"""Baixa o corpus público do PixVerse para o VID&A aprender (Claude, 16/11/2026, infraestrutura).

Lê fichas_meta.json (fichas do feed já sem dados pessoais), busca o pedido completo na página pública de cada vídeo,
e baixa: o vídeo final, o primeiro quadro, as fotos de referência e os vídeos de movimento de referência.
Músicas de referência NÃO são baixadas (só ficam anotadas): o VID&A não reproduz música de terceiros.

Um arquivo por vez, com pausa entre pedidos; o que já existe não baixa de novo (pode parar e continuar).
Tudo fica em E:\\PROJETOS NERAEL\\10 - VID&A (videos)\\CORPUS_PIXVERSE\\<feed_id>\\.
Uso: python baixar_corpus.py
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request

PASTA = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE'
BASE = 'https://media.pixverse.ai/'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36', 'Accept-Language': 'pt-BR'}
LIMITE = 120 * 1024 * 1024   # nenhum arquivo acima de 120 MB


def url(u):
    return BASE + u[2:] if u.startswith('M/') else u


def baixar(u, destino):
    if os.path.exists(destino) and os.path.getsize(destino) > 0:
        return 'ja_tinha'
    req = urllib.request.Request(url(u), headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        tam = int(r.headers.get('Content-Length') or 0)
        if tam > LIMITE:
            return 'grande_demais'
        tmp = destino + '.parte'
        lido = 0
        with open(tmp, 'wb') as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                lido += len(b)
                if lido > LIMITE:
                    f.close(); os.remove(tmp); return 'grande_demais'
                f.write(b)
    os.replace(tmp, destino)
    time.sleep(0.6)
    return 'ok'


def pedido_publico(feed_id):
    """o texto do pedido que a página pública mostra (mediaSeo.description)."""
    req = urllib.request.Request(f'https://app.pixverse.ai/feed/{feed_id}', headers=UA)
    h = urllib.request.urlopen(req, timeout=40).read().decode('utf-8', 'replace')
    m = re.search(r'mediaSeo:\$R\[\d+\]=\{title:"((?:[^"\\]|\\.)*)",description:"((?:[^"\\]|\\.)*)"', h)
    if not m:
        return '', ''
    dec = lambda s: json.loads('"' + s + '"')
    titulo, desc = dec(m.group(1)), dec(m.group(2))
    if desc.startswith(titulo + '. '):
        desc = desc[len(titulo) + 2:]
    return titulo, desc


def ext_de(u):
    e = os.path.splitext(u.split('?')[0])[1].lower()
    return e if e in ('.png', '.jpg', '.jpeg', '.webp', '.mp4') else '.bin'


def main():
    meta = json.load(open(os.path.join(PASTA, 'fichas_meta.json'), encoding='utf-8'))
    relatorio = []
    for f in meta['fichas']:
        fid = f['feed_id']
        d = os.path.join(PASTA, fid)
        os.makedirs(d, exist_ok=True)
        linha = {'feed_id': fid, 'titulo': f['titulo']}
        try:
            arq_p = os.path.join(d, 'pedido.txt')
            if not os.path.exists(arq_p):
                _, p = pedido_publico(fid)
                open(arq_p, 'w', encoding='utf-8').write(p)
                time.sleep(0.8)
            linha['pedido_chars'] = len(open(arq_p, encoding='utf-8').read())
            linha['video'] = baixar(f['video'], os.path.join(d, 'resultado.mp4'))
            if f.get('primeiro'):
                linha['primeiro'] = baixar(f['primeiro'], os.path.join(d, 'primeiro_quadro' + ext_de(f['primeiro'])))
            for i, u in enumerate(f.get('fotos', []), 1):
                linha[f'foto{i}'] = baixar(u, os.path.join(d, f'ref_imagem{i}' + ext_de(u)))
            for i, u in enumerate([v for v in f.get('videos_ref', []) if v.startswith('M/')], 1):
                linha[f'video_ref{i}'] = baixar(u, os.path.join(d, f'ref_video{i}.mp4'))
            json.dump(f, open(os.path.join(d, 'ficha.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception as e:
            linha['erro'] = f'{type(e).__name__}: {e}'[:200]
        relatorio.append(linha)
        print(json.dumps(linha, ensure_ascii=False), flush=True)
    json.dump(relatorio, open(os.path.join(PASTA, 'download_relatorio.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tot = 0
    for raiz, _, arqs in os.walk(PASTA):
        tot += sum(os.path.getsize(os.path.join(raiz, a)) for a in arqs)
    print(f'FIM: {len(relatorio)} fichas, {tot/1e6:.1f} MB no corpus')


if __name__ == '__main__':
    sys.exit(main())
