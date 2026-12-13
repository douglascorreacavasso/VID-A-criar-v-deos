# -*- coding: utf-8 -*-
"""Lote do Animar 3D (Claude, 18/11/2026): um vídeo criativo para cada imagem do desafio (43 + 201 MAIS DIFICIL),
objetos se mexendo em 3D com profundidade e o estilo da própria imagem. Retoma de onde parou (pula o que já existe).
Saída: E:\\PROJETOS NERAEL\\10 - VID&A (videos)\\animar3d\\{c43,d201}\\NNN.mp4 + NNN.json; ao fim gera a galeria e FIM.txt.
Uso: python animar_lote.py [--so c43|d201] [--max N]"""
import json
import os
import sys
import time
import traceback

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import animar3d, grafo  # noqa: E402

try:
    sys.path.insert(0, r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\FABRICA_REGRAS_V1\DESTILACAO_PAGINADA_V1')
    import paginacao
    paginacao.limitar(os.getpid(), 3)
except Exception:
    pass

DESAFIO = r'C:\Users\Douglas\Downloads\DESAFIO IMAGENS'
SAIDA = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\animar3d'
EXT = ('.png', '.jpg', '.jpeg', '.webp', '.avif', '.bmp')
GRUPOS = [('c43', DESAFIO), ('d201', os.path.join(DESAFIO, 'MAIS DIFICIL'))]
PARAR = os.path.join(SAIDA, 'PARAR.txt')


def lista(pasta):
    return sorted(f for f in os.listdir(pasta) if f.lower().endswith(EXT) and os.path.isfile(os.path.join(pasta, f)))


def main():
    a = sys.argv
    so = a[a.index('--so') + 1] if '--so' in a else None
    maxn = int(a[a.index('--max') + 1]) if '--max' in a else None
    g = grafo.Grafo()
    feitos = 0
    for grupo, pasta in GRUPOS:
        if so and grupo != so:
            continue
        dest = os.path.join(SAIDA, grupo)
        os.makedirs(dest, exist_ok=True)
        usados = []
        for i, nome in enumerate(lista(pasta), 1):
            if os.path.exists(PARAR) or (maxn and feitos >= maxn):
                print('parei', flush=True)
                return
            num = f'{i:03d}'
            mp4, js = os.path.join(dest, num + '.mp4'), os.path.join(dest, num + '.json')
            if os.path.exists(js):
                try:
                    usados.append(json.load(open(js, encoding='utf-8')).get('roteiro'))
                except Exception:
                    pass
                continue
            t = time.time()
            ficha = {'numero': i, 'grupo': grupo, 'original': os.path.join(pasta, nome), 'nome': nome,
                     'origem': 'programa VID&A, Animar 3D (fora do Nerael; sem modelo de fora)'}
            try:
                info = animar3d.video(os.path.join(pasta, nome), mp4, None, segundos=6.0, fps=24, lado=640, indice=i, ja_usados=usados)
                ficha.update(info, arquivo=mp4, explicacao=animar3d.NOMES.get(info['roteiro'], ''), segundos_para_fazer=round(time.time() - t, 1))
                usados.append(info['roteiro'])
                if g.ok:
                    try:
                        ep = g.registrar_criacao(f'animar 3D {grupo}/{num}: {info["roteiro"]} ({info["modo"]}, {info["objetos"]} objetos)', mp4,
                                                 {'cenas': [{'camera': 'orbita' if info['roteiro'] == 'orbita' else 'fixa', 'transicao': 'corte'}], 'som': {}})
                        ficha['episodio_gep'] = ep
                    except Exception as ex:
                        ficha['aviso_grafo'] = repr(ex)[:200]
            except Exception as ex:
                ficha['erro'] = f'{type(ex).__name__}: {ex}'[:300]
                traceback.print_exc()
            json.dump(ficha, open(js, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            feitos += 1
            print(json.dumps({k: ficha.get(k) for k in ('grupo', 'numero', 'roteiro', 'modo', 'objetos', 'segundos_para_fazer', 'erro')}, ensure_ascii=False), flush=True)
    from galeria_animar import gerar
    gerar()
    open(os.path.join(SAIDA, 'FIM.txt'), 'w', encoding='utf-8').write(time.strftime('%Y-%m-%d %H:%M:%S'))
    try:                                  # regra do doug (18/11): toda atividade vira regras, fórmulas e receitas no grafo
        from minerar import main as minerar_main
        minerar_main()
    except Exception as ex:
        print('minerador falhou:', repr(ex)[:200], flush=True)
    print('FIM', flush=True)
    if g.ok:
        g.fechar()
        time.sleep(0.5)


if __name__ == '__main__':
    main()
