# -*- coding: utf-8 -*-
"""MCR-META 3.1 dentro do pacote (Fase 1, 15/11/2026). Cópia fiel de FORJA/FABRICA_REGRAS_V1/MOTORES_MCR_V28/motores_v28_1/mcr_melhorias.py
(Claude, 11/11/2026); só o import mudou para relativo. O arquivo da FORJA continua lá, intocado.


1. periodo_v31: o detector antigo só olhava a série sem tendência linear. Série com passeio aleatório + ciclo (tipo 2 no estresse)
   escapava. Agora testa também a série diferenciada, e um ciclo só vale se aparecer no treino E no trecho de prova (mesmo
   protocolo do original: o trecho de prova nunca escolhe o período).
2. correlacao_gpu32: a versão CUDA original usava float64, que numa GeForce roda ~1/32 da velocidade. Aqui a GPU usa float32 com
   centragem por janela (erro < 1e-4 na correlação, conferido no estresse) e o CPU continua em float64.
3. (item 3 do 3.1, ligação aos motores MFO/MRE/MRC, não estava no arquivo e não entra aqui) liga os três motores (MFO/MRE/MRC) ao MCR — um achado de relação ou de série vira pedido de fórmula/regra/receita.
"""
from __future__ import annotations

import numpy as np

from .signals import detrend, valid_corr


def _candidatos(x, max_period, lim_tr, lim_ho):
    n = len(x)
    out = []
    cut = int(n * .6)
    train, test = x[:cut], x[cut:]
    for k in range(2, min(max_period, n // 6) + 1):
        if len(train) <= 3 * k or len(test) <= 3 * k:
            continue
        rt = valid_corr(train[:-k], train[k:])
        rv = valid_corr(test[:-k], test[k:])

        def pico(v, p, r):
            esq = valid_corr(v[:-(p - 1)], v[p - 1:]) if p >= 2 else -1.0
            dir_ = valid_corr(v[:-(p + 1)], v[p + 1:]) if len(v) > p + 6 else -1.0
            return r > esq + .012 and r > dir_ + .012
        if rt >= lim_tr and rv >= lim_ho and pico(train, k, rt) and pico(test, k, rv):
            out.append({'period': k, 'train_corr': round(rt, 4), 'holdout_corr': round(rv, 4), 'score': round(min(rt, rv), 4)})
    return sorted(out, key=lambda y: -y['score'])


def _ac(v, k):
    return valid_corr(v[:-k], v[k:]) if 1 <= k and len(v) > k + 6 else None


def _contraste(v, k):
    """ciclo de período k: correlação ALTA nos lags k, 2k, 3k e BAIXA nos meios-períodos (k/2, 3k/2, 5k/2).
    Ruído, tendência e passeio aleatório não têm esse vai-e-volta, então o contraste fica perto de zero."""
    cheios = [_ac(v, m * k) for m in (1, 2, 3) if len(v) > m * k * 1.5 + 6]
    meios = [_ac(v, int(m * k + k / 2)) for m in (0, 1, 2) if len(v) > m * k + k / 2 + 6 and int(m * k + k / 2) >= 1]
    cheios = [r for r in cheios if r is not None]
    meios = [r for r in meios if r is not None]
    return (float(np.mean(cheios)) if cheios else -1.0) - (float(np.mean(meios)) if meios else 0.0)


def _candidatos_v31(x, max_period, lim):
    n = len(x)
    cut = int(n * .6)
    treino, prova = x[:cut], x[cut:]
    out = []
    for k in range(3, min(max_period, n // 6) + 1):
        if len(treino) <= 3 * k or len(prova) <= 3 * k:
            continue
        st, sv = _contraste(treino, k), _contraste(prova, k)
        if st >= lim and sv >= lim * 0.85:  # tem que aparecer no treino E no trecho de prova
            out.append({'period': k, 'train_contraste': round(st, 4), 'holdout_contraste': round(sv, 4), 'score': round(min(st, sv), 4)})
    out.sort(key=lambda d: -d['score'])
    if out:  # múltiplos do período (2k, 3k) também pontuam: entre os quase empatados fica o menor
        topo = out[0]['score']
        melhor = min((d for d in out if d['score'] >= topo * 0.9), key=lambda d: d['period'])
        out = [melhor] + [d for d in out if d is not melhor]
    return out


def periodo_v31(x, max_period=32, lim=0.6):
    """V3.1 (ajustado só nas sementes 0-399; o estresse oficial usa 10000-19999). Período mínimo 3."""
    x = np.asarray(x, dtype=float)
    c = _candidatos_v31(detrend(x), max_period, lim)
    for d in c:
        d['transformacao'] = 'sem_tendencia'
    if c or len(x) < 40:
        return c
    dx = np.diff(x)  # passeio aleatório + ciclo: a diferença tira o passeio e mantém o ciclo
    c = _candidatos_v31(dx - dx.mean(), max_period, lim * 0.8)
    for d in c:
        d['transformacao'] = 'diferenca'
    return c


def correlacao_gpu32(x, pattern, chunk=65536):
    """correlação de Pearson por janela na GPU em float32; devolve None se não houver CUDA."""
    try:
        import torch
    except ImportError:
        return None
    if not torch.cuda.is_available():
        return None
    x = np.asarray(x, dtype=np.float64)
    p = np.asarray(pattern, dtype=np.float64)
    n = len(x) - len(p) + 1
    if n <= 0:
        return np.array([])
    if len(p) < 2 or np.std(p) < 1e-12:
        return np.zeros(n)
    mu, sd = x.mean(), x.std() or 1.0
    xs = (x - mu) / sd  # normaliza antes de ir para float32 (evita perda de precisão em séries de valor alto)
    pp = torch.as_tensor(p - p.mean(), device='cuda', dtype=torch.float32)
    pp = pp / torch.linalg.vector_norm(pp).clamp_min(1e-12)
    out = []
    for off in range(0, n, chunk):
        seg = torch.as_tensor(xs[off:min(n, off + chunk) + len(p) - 1], device='cuda', dtype=torch.float32)
        w = seg.unfold(0, len(p), 1)
        cen = w - w.mean(dim=1, keepdim=True)
        nrm = torch.linalg.vector_norm(cen, dim=1)
        corr = (cen @ pp) / nrm.clamp_min(1e-6)
        corr = torch.where(nrm < 1e-5, torch.zeros_like(corr), corr)
        out.append(corr.clamp(-1, 1).cpu().numpy().astype(np.float64))
    return np.concatenate(out)
