# -*- coding: utf-8 -*-
"""COR PELA RECEITA MEDIDA (Claude, 26/11/2026, infraestrutura; sem modelo).

Por quê: depois do som, os críticos mais baixos nas réplicas dos 24 vídeos eram paleta (0,35) e cor CIEDE2000 (0,39).
O laço procurava brilho, contraste, temperatura e saturação às cegas.
O que faz: mede no vídeo do site, em cada cena, a média e o desvio de cada canal no espaço Lab (6 números por cena), e
puxa cada quadro da réplica para essa receita (transferência de cor de Reinhard). É a receita da luz e da cor da cena,
como o estudo já mede cortes e o som; nenhum pixel do site vai para a réplica.
"""
import json
import os

import cv2
import numpy as np


def _quadros(caminho, tempos, lado=256):
    cap = cv2.VideoCapture(caminho)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    out = []
    for t in tempos:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, q = cap.read()
        if ok:
            h, w = q.shape[:2]
            e = lado / max(h, w)
            out.append(cv2.resize(q, (max(8, int(w * e)), max(8, int(h * e))), interpolation=cv2.INTER_AREA))
    cap.release()
    return out


def estat(img):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    return lab.mean(axis=0), lab.std(axis=0) + 1e-3


def medir(alvo, limites, por_cena=7):
    cenas = []
    for t0, t1 in zip(limites, limites[1:]):
        dur = t1 - t0
        if dur <= 0.05:
            continue
        qs = _quadros(alvo, [t0 + dur * (0.1 + 0.8 * i / max(1, por_cena - 1)) for i in range(por_cena)])
        if not qs:
            continue
        lab = np.concatenate([cv2.cvtColor(q, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32) for q in qs])
        claro = lab[lab[:, 0] > 10]                 # (26/11) faixas pretas e fade não entram na receita da luz
        if len(claro) > len(lab) * 0.2:
            lab = claro
        cenas.append({'t0': round(t0, 3), 't1': round(t1, 3), 'media': [round(float(v), 2) for v in lab.mean(axis=0)],
                      'desvio': [round(float(v), 2) for v in lab.std(axis=0) + 1e-3]})
    return cenas


def do_alvo(pasta_video, limites):
    arq = os.path.join(pasta_video, 'estudo', 'cor_receita.json')
    chave = [round(x, 3) for x in limites]
    if os.path.exists(arq):
        try:
            d = json.load(open(arq, encoding='utf-8'))
            if d.get('limites') == chave and d.get('versao') == 2:
                return d['cenas']
        except Exception:
            pass
    cenas = medir(os.path.join(pasta_video, 'resultado.mp4'), limites)
    with open(arq, 'w', encoding='utf-8') as f:
        json.dump({'feito_por': 'nucleo/cor_receita.py (Claude, 26/11)', 'versao': 2, 'limites': chave, 'cenas': cenas}, f, ensure_ascii=False)
    return cenas


def media_do_video(cenas):
    """uma receita só para o vídeo todo (média ponderada pela duração): uma cor diferente por cena criava cortes e
    trocas a mais na réplica (teste 26/11: tempo das trocas 0,75 -> 0,25 num vídeo)."""
    if not cenas:
        return None
    w = np.array([max(0.05, c['t1'] - c['t0']) for c in cenas])
    m = (np.array([c['media'] for c in cenas]) * w[:, None]).sum(axis=0) / w.sum()
    s = (np.array([c['desvio'] for c in cenas]) * w[:, None]).sum(axis=0) / w.sum()
    return {'media': [round(float(v), 2) for v in m], 'desvio': [round(float(v), 2) for v in s]}


def estat_cena(q):
    """média e desvio Lab de um quadro de referência da cena (sem os pretos), para o mapa ficar FIXO na cena inteira:
    medir quadro a quadro fazia a luz piscar (teste 26/11: cortes 1 -> 0,56, identidade 1 -> 0,66, borda preta 0,99 -> 0,14)."""
    lab = cv2.cvtColor(q, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    claro = lab[lab[:, 0] > 10]
    if len(claro) > len(lab) * 0.2:
        lab = claro
    return lab.mean(axis=0), lab.std(axis=0) + 1e-3


def aplicar(q, alvo, forca=1.0, fonte=None):
    """puxa o quadro BGR para a média e o desvio Lab da cena alvo (forca 0 = nada, 1 = inteiro).
    fonte = (média, desvio) fixos da cena (estat_cena); sem ela, mede o próprio quadro."""
    if not alvo or forca <= 0:
        return q
    lab = cv2.cvtColor(q, cv2.COLOR_BGR2LAB).astype(np.float32)
    m, s = fonte if fonte is not None else (lab.reshape(-1, 3).mean(axis=0), lab.reshape(-1, 3).std(axis=0) + 1e-3)
    mt, st = np.asarray(alvo['media'], np.float32), np.asarray(alvo['desvio'], np.float32)
    # o desvio não pode explodir em quadro quase liso (fade, preto)
    # (26/11) ganho curto: esticar o contraste 2,5x deixava o quadro serrilhado (nitidez 1 -> 0,48 no teste)
    ganho = np.clip(st / s, 0.75, 1.35)
    novo = (lab - m) * ganho + mt
    novo = lab * (1 - forca) + novo * forca
    preto = lab[..., 0:1] <= 10                      # o que é preto continua preto (bordas, fade)
    novo = np.where(preto, lab, novo)
    return cv2.cvtColor(np.clip(novo, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
