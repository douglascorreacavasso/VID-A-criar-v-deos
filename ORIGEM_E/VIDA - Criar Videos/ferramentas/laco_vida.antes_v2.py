# -*- coding: utf-8 -*-
"""Laço automático do VID&A (Claude, 17/11/2026): para cada vídeo do corpus, refaz a réplica, a banca de 21 críticos julga
contra o vídeo do PixVerse (ALVO), e só fica o que sobe. Roda sozinho, sem Claude, pelo executor.

Uso: python laco_vida.py [--ciclos 40] [--horas 1.5] [--so ID] [--continuar]
- Cada execução dá uma volta: `--ciclos` por vídeo, um vídeo depois do outro. O executor chama de novo (rodar sempre).
- Parar com calma: criar laco_vida\\PARAR.txt.
- Estado por vídeo: E:\\PROJETOS NERAEL\\10 - VID&A (videos)\\laco_vida\\<id>\\ (estado.json, historico.jsonl, melhor.mp4).
- Grafo: cada ciclo vira episódio em E:\\NERAEL_GEP\\vida.gep.sqlite com origem simulacao_propria (nunca douglas_feedback).
"""
import json
import os
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from nucleo import corpus, criticos, grafo, laco, medir, motor  # noqa: E402

PASTA = r'E:\PROJETOS NERAEL\10 - VID&A (videos)\laco_vida'
PARAR = os.path.join(PASTA, 'PARAR.txt')
PERMITIDAS = [corpus.CORPUS, r'E:\PROJETOS NERAEL\10 - VID&A (videos)']

try:
    sys.path.insert(0, r'C:\Users\Douglas\Downloads\ARCH-NEURAL 3D-MNLS v3\FORJA\FABRICA_REGRAS_V1\DESTILACAO_PAGINADA_V1')
    import paginacao
    paginacao.limitar(os.getpid(), 3)
except Exception:
    pass

ESPACO = {
    'usar_manequim': ('bool',), 'usar_cenario': ('bool',),
    'limiar': ('inteiro', 10, 70), 'nucleo': ('inteiro', 1, 13), 'suav': ('inteiro', 0, 3),
    'escala': ('real', 0.6, 1.4), 'dx': ('real', -0.2, 0.2), 'dy': ('real', -0.2, 0.2), 'escala_figura': ('real', 0.4, 1.0),
    'transicao': ('escolha', ['corte', 'dissolver', 'cortina', 'flash', 'fade_preto', 'giro', 'deslizar', 'match_cut']),
    'trans_dur': ('real', 0.1, 1.2), 'camera': ('escolha', ['fixa', 'zoom_in', 'zoom_out', 'pan', 'tilt', 'na_mao', 'travelling', 'orbita']),
    'intensidade': ('real', 0.0, 1.0), 'brilho': ('real', -0.6, 0.6), 'contraste': ('real', -0.6, 0.6),
    'temperatura': ('real', -0.6, 0.6), 'saturacao': ('real', -0.8, 0.6), 'vinheta': ('real', 0.0, 0.8), 'deslocar': ('real', -0.6, 0.6),
}
BASE = {'usar_manequim': True, 'usar_cenario': True, 'limiar': 28, 'nucleo': 5, 'suav': 1, 'escala': 1.0, 'dx': 0.0, 'dy': 0.0,
        'escala_figura': 0.82, 'transicao': 'cortina', 'trans_dur': 0.5, 'camera': 'fixa', 'intensidade': 0.3, 'brilho': 0.0,
        'contraste': 0.0, 'temperatura': 0.0, 'saturacao': 0.0, 'vinheta': 0.0, 'deslocar': 0.0}


def preparar(id_):
    """lê o estudo do vídeo e devolve o que o gerador e a banca precisam."""
    d = corpus.pasta(id_)
    e = corpus.carregar_estudo(id_)
    med = json.load(open(os.path.join(d, 'estudo', 'medidas.json'), encoding='utf-8'))
    comp = e.get('composicao') or {}
    papel = {k: v.get('papel') for k, v in (comp.get('referencias') or {}).items()}
    fotos = corpus.fotos_de(id_)
    cenario = None
    figuras = []
    for i, f in enumerate(fotos, 1):
        if papel.get(f'@image{i}') == 'cenario' and cenario is None:
            cenario = f
        else:
            figuras.append(f)
    if not figuras:
        figuras = [os.path.join(d, x) for x in os.listdir(d) if x.startswith('primeiro_quadro')]
    eventos = sorted(set([c['inicio_s'] for c in med['cenas'][1:]] + med.get('trocas_escondidas_s', [])))
    ref_video = os.path.join(d, 'ref_video1.mp4')
    fonte_mov = ref_video if os.path.exists(ref_video) else os.path.join(d, 'resultado.mp4')
    L, A = (216, 384) if med['altura'] >= med['largura'] else (384, 216)
    return {'id': id_, 'alvo': os.path.join(d, 'resultado.mp4'), 'dur': med['duracao_s'], 'eventos': eventos, 'figuras': figuras,
            'cenario': cenario, 'fonte_mov': fonte_mov, 'mov_do_alvo': fonte_mov.endswith('resultado.mp4'), 'L': L, 'A': A,
            'som_alvo': bool(med.get('som'))}


def plano_de(p, prep):
    cortes = [0.0] + [max(0.2, min(prep['dur'] - 0.2, t + p['deslocar'])) for t in prep['eventos'][:30]] + [prep['dur']]
    cortes = sorted(set(round(x, 2) for x in cortes))
    cenas = []
    for i, (a, b) in enumerate(zip(cortes, cortes[1:])):
        if b - a < 0.2:
            continue
        c = {'imagem': prep['figuras'][i % len(prep['figuras'])], 'duracao': round(b - a, 2), 'camera': p['camera'], 'intensidade': p['intensidade'],
             'transicao': 'corte' if not cenas else p['transicao'], 'trans_dur': p['trans_dur'], 'escala_figura': p['escala_figura'],
             'cor': {k: p[k] for k in ('brilho', 'contraste', 'temperatura', 'saturacao', 'vinheta') if abs(p[k]) > 0.01}}
        if p['usar_cenario'] and prep['cenario']:
            c['cenario'] = prep['cenario']
        if p['usar_manequim']:
            c['manequim'] = {'video': prep['fonte_mov'], 't0': a, 'limiar': p['limiar'], 'nucleo': p['nucleo'], 'suav': p['suav'],
                             'escala': p['escala'], 'dx': p['dx'], 'dy': p['dy']}
        cenas.append(c)
    return {'formato': {'largura': prep['L'], 'altura': prep['A'], 'fps': 12}, 'cenas': cenas or [{'imagem': prep['figuras'][0], 'duracao': prep['dur']}],
            'som': {'sfx': ['whoosh', 'clique'] if prep['som_alvo'] else []}, 'qualidade': 'previa'}


def main():
    a = sys.argv
    ciclos = int(a[a.index('--ciclos') + 1]) if '--ciclos' in a else 40
    horas = float(a[a.index('--horas') + 1]) if '--horas' in a else None
    so = a[a.index('--so') + 1] if '--so' in a else None
    os.makedirs(PASTA, exist_ok=True)
    g = grafo.Grafo()
    banca = criticos.banca_video()
    itens = [i['id'] for i in corpus.listar() if i['estudado'] and (not so or i['id'] == so)]
    fim = time.time() + horas * 3600 if horas else None
    resumo = []
    for id_ in itens:
        if os.path.exists(PARAR) or (fim and time.time() > fim):
            break
        prep = preparar(id_)
        alvo = criticos.ler_video(prep['alvo'])
        ctx = {'trocas_alvo_s': prep['eventos'][:30], 'som_alvo': prep['som_alvo']}

        def gerar(p, saida, prep=prep):
            motor.renderizar(plano_de(p, prep), saida, PERMITIDAS)
            return saida

        def julgar(art, alvo=alvo, ctx=ctx):
            s = criticos.ler_video(art)
            return banca.julgar(s, alvo, dict(ctx, som_saida=bool(ctx['som_alvo'])))

        def registrar(p, j, subiu, id_=id_, prep=prep):
            if not g.ok:
                return
            plano = plano_de(p, prep)
            ep = g.registrar_criacao(f'laço {id_}: manequim={p["usar_manequim"]} {p["camera"]}/{p["transicao"]}', None, plano, origem='simulacao_propria')
            g.avaliar(ep, j['nota'], (j['criticas'][0]['critica'] if j.get('criticas') else '')[:300],
                      [c['critico'] for c in j.get('criticas', [])[:2] if c['nota'] < 0.4], origem='simulacao_propria')

        lc = laco.Laco(gerar, julgar, ESPACO, os.path.join(PASTA, id_), base=BASE, aoregistrar=registrar)
        antes = lc.estado['melhor']['nota'] if lc.estado['melhor'] else None
        lc.rodar(ciclos=ciclos, horas=None, parar_se=PARAR, log=lambda m, id_=id_: print(id_, m, flush=True))
        m = lc.estado['melhor'] or {}
        resumo.append({'id': id_, 'antes': antes, 'agora': m.get('nota'), 'ciclos_total': lc.estado['ciclos'],
                       'pior': (m.get('criticas') or [{}])[0], 'movimento_do_alvo': prep['mov_do_alvo']})
        laco._gravar(os.path.join(PASTA, 'RESUMO.json'), {'atualizado': time.strftime('%Y-%m-%d %H:%M:%S'), 'itens': resumo})
    print('VOLTA COMPLETA', json.dumps(resumo, ensure_ascii=False)[:2000], flush=True)
    if g.ok:
        g.fechar()
        time.sleep(0.5)


if __name__ == '__main__':
    main()
