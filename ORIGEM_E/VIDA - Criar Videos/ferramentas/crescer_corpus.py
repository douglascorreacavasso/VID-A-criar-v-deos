# -*- coding: utf-8 -*-
"""Faz o corpus do PixVerse CRESCER sozinho (Claude, 18/11/2026; pedido do doug: usar o repertório público do site,
sem login, como base de mimetismo, e tirar regras, fórmulas e receitas de cada vídeo).

A cada rodada: lê a página inicial pública (lista de vídeos do feed), pega até --max vídeos novos, baixa de cada um a
página pública (título + pedido completo + vídeo final + primeiro quadro), mede e estuda (corpus.estudar), grava no
grafo e no fim roda o minerador. Sem login e sem dado pessoal (a página pública não traz autor).
Limite: as fotos de referência só aparecem no detalhe que o navegador carrega; aqui entram pedido e resultado.
Uso: python crescer_corpus.py [--max 15]"""
import json
import os
import re
import sys
import time
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import corpus, grafo  # noqa: E402

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36', 'Accept-Language': 'pt-BR'}
LIMITE = 80 * 1024 * 1024
LOG = os.path.join(corpus.CORPUS, 'crescer_log.jsonl')


def pagina(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read().decode('utf-8', 'replace')


def baixar(url, destino):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        if int(r.headers.get('Content-Length') or 0) > LIMITE:
            return False
        tmp, lido = destino + '.parte', 0
        with open(tmp, 'wb') as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                lido += len(b)
                if lido > LIMITE:
                    f.close()
                    os.remove(tmp)
                    return False
                f.write(b)
    os.replace(tmp, destino)
    return True


def ficha_publica(fid):
    h = pagina(f'https://app.pixverse.ai/feed/{fid}')
    k = h.find('mediaSeo:')
    if k < 0:
        return None
    bloco = h[k:k + 60000]
    dec = lambda s: json.loads('"' + s + '"')

    def campo(nome):
        m = re.search(nome + r':"((?:[^"\\]|\\.)*)"', bloco)
        return dec(m.group(1)) if m else ''
    titulo, desc, img, vid, tipo = campo('title'), campo('description'), campo('image'), campo('contentUrl'), campo('mediaKind')
    if desc.startswith(titulo + '. '):
        desc = desc[len(titulo) + 2:]
    return {'titulo': titulo, 'pedido': desc, 'imagem': img, 'video': vid, 'tipo': tipo}


def main():
    a = sys.argv
    maxn = int(a[a.index('--max') + 1]) if '--max' in a else 15
    h = pagina('https://app.pixverse.ai/')
    ids = list(dict.fromkeys(re.findall(r'feed/(\d{12,18})', h) + re.findall(r'feed_id[\\"\s:]+(\d{12,18})', h)))
    novos = [i for i in ids if not os.path.isdir(os.path.join(corpus.CORPUS, i))][:maxn]
    print(f'{len(ids)} vídeos na página inicial; {len(novos)} novos nesta rodada', flush=True)
    g = grafo.Grafo()
    feitos = []
    for fid in novos:
        t0 = time.time()
        linha = {'feed_id': fid, 'quando': time.strftime('%Y-%m-%d %H:%M:%S')}
        try:
            fp = ficha_publica(fid)
            if not fp or fp['tipo'] != 'video':
                linha['pulado'] = 'não é vídeo ou página sem ficha'
                raise StopIteration
            d = os.path.join(corpus.CORPUS, fid)
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, 'pedido.txt'), 'w', encoding='utf-8').write(fp['pedido'])
            if not baixar(fp['video'], os.path.join(d, 'resultado.mp4')):
                linha['pulado'] = 'vídeo grande demais'
                raise StopIteration
            if fp['imagem']:
                try:
                    baixar(fp['imagem'], os.path.join(d, 'primeiro_quadro' + os.path.splitext(fp['imagem'].split('?')[0])[1][:5]))
                except Exception:
                    pass
            ficha = {'feed_id': fid, 'titulo': fp['titulo'], 'modelo': '(página pública não diz)', 'modo': '(página pública não diz)',
                     'video': fp['video'], 'primeiro': fp['imagem'], 'origem': 'página pública do feed do PixVerse, sem login',
                     'coletado': time.strftime('%Y-%m-%d %H:%M')}
            json.dump(ficha, open(os.path.join(d, 'ficha.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            r = corpus.estudar(fid)
            if g.ok:
                g.aprender_corpus(r)
            linha.update(titulo=fp['titulo'], pedido_chars=len(fp['pedido']), segundos=round(time.time() - t0, 1), **{k: r['resumo'].get(k) for k in ('trechos', 'nota_tempo', 'pecas')})
            feitos.append(fid)
        except StopIteration:
            pass
        except Exception as ex:
            linha['erro'] = f'{type(ex).__name__}: {ex}'[:200]
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(linha, ensure_ascii=False) + '\n')
        print(json.dumps(linha, ensure_ascii=False)[:300], flush=True)
        time.sleep(1.5)
    if g.ok:
        g.fechar()
        time.sleep(0.5)
    try:
        from minerar import main as minerar_main
        minerar_main()
    except Exception as ex:
        print('minerador falhou:', repr(ex)[:200], flush=True)
    print(f'FIM da rodada: {len(feitos)} vídeos novos no corpus ({len(corpus.listar())} no total)', flush=True)


if __name__ == '__main__':
    main()
