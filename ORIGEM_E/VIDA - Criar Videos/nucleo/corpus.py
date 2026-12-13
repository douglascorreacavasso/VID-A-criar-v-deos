# -*- coding: utf-8 -*-
"""Corpus de vídeos de referência (PixVerse e outros) — Claude, 16/11/2026, infraestrutura.

Cada vídeo fica em <CORPUS>\\<id>\\ com: pedido.txt, ficha.json, resultado.mp4, ref_imagemN.*, ref_videoN.mp4.
estudar(id) mede o vídeo, lê o pedido, alinha os dois, tira a receita e grava tudo em <id>\\estudo\\.
"""
import json
import os

try:
    from . import composicao, medir, receita
except ImportError:
    import composicao
    import medir
    import receita

CORPUS = os.environ.get('VIDA_CORPUS', r'E:\PROJETOS NERAEL\10 - VID&A (videos)\CORPUS_PIXVERSE')


def _ler_json(p, padrao=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return padrao


def listar():
    out = []
    if not os.path.isdir(CORPUS):
        return out
    for nome in sorted(os.listdir(CORPUS)):
        d = os.path.join(CORPUS, nome)
        if not os.path.isdir(d) or nome.startswith('_') or not os.path.exists(os.path.join(d, 'resultado.mp4')):
            continue
        ficha = _ler_json(os.path.join(d, 'ficha.json'), {})
        est = _ler_json(os.path.join(d, 'estudo', 'resumo.json'), None)
        refs = sorted(f for f in os.listdir(d) if f.startswith('ref_'))
        out.append({'id': nome, 'titulo': ficha.get('titulo', nome), 'modelo': ficha.get('modelo', '?'), 'modo': ficha.get('modo', '?'),
                    'duracao': ficha.get('dur'), 'qualidade': ficha.get('qual'), 'proporcao': ficha.get('prop'), 'refs': refs,
                    'primeiro': next((f for f in os.listdir(d) if f.startswith('primeiro_quadro')), None), 'estudado': est is not None,
                    'resumo': est})
    return out


def pasta(id_):
    if not id_ or not all(ch.isalnum() or ch in '_-' for ch in id_) or len(id_) > 40:
        raise ValueError('id inválido')
    d = os.path.join(CORPUS, id_)
    if not os.path.isdir(d):
        raise ValueError('não existe no corpus')
    return d


def estudar(id_, progresso=None):
    d = pasta(id_)
    est = os.path.join(d, 'estudo')
    os.makedirs(est, exist_ok=True)
    pedido = ''
    if os.path.exists(os.path.join(d, 'pedido.txt')):
        with open(os.path.join(d, 'pedido.txt'), encoding='utf-8') as f:
            pedido = f.read()
    ficha = _ler_json(os.path.join(d, 'ficha.json'), {})
    comp = composicao.ler(pedido)
    m = medir.medir(os.path.join(d, 'resultado.mp4'), est, progresso=progresso)
    al = receita.alinhar(comp, m)
    rec = receita.receita(comp, m)
    for nome, obj in (('composicao.json', comp), ('alinhamento.json', al), ('receita.json', rec)):
        with open(os.path.join(est, nome), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    resumo = {'pedido_resumo': comp['resumo'], 'idioma': comp['idioma'], 'trechos': len(comp['trechos']),
              'referencias': {k: v['papel'] for k, v in comp['referencias'].items()},
              'medido': {'duracao_s': m['duracao_s'], 'proporcao': m['proporcao'], 'cortes': m['ritmo']['cortes'],
                         'trocas_escondidas_s': m['trocas_escondidas_s'], 'cameras': [c['camera'] for c in m['cenas']][:30],
                         'cena_media_s': m['ritmo']['cena_media_s'], 'som': bool(m['som'])},
              'nota_tempo': al['nota_tempo'], 'erro_medio_s': al['erro_medio_s'], 'pecas': len(rec)}
    with open(os.path.join(est, 'resumo.json'), 'w', encoding='utf-8') as f:
        json.dump(resumo, f, ensure_ascii=False, indent=1)
    return {'feed_id': id_, 'video': os.path.join(d, 'resultado.mp4'), 'comp': comp, 'medidas': m, 'alinhar': al, 'receita': rec,
            'ficha': ficha, 'resumo': resumo}


def carregar_estudo(id_):
    d = os.path.join(pasta(id_), 'estudo')
    return {k: _ler_json(os.path.join(d, k + '.json')) for k in ('composicao', 'alinhamento', 'receita', 'resumo', 'medidas')}


def fotos_de(id_):
    d = pasta(id_)
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.startswith('ref_imagem') and f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))]
