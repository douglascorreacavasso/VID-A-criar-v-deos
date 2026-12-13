# -*- coding: utf-8 -*-
"""Medidor de vídeo do VID&A (Claude, 16/11/2026, infraestrutura). Só matemática, nenhum modelo.

Lê o vídeo em fluxo (um quadro por vez, nunca o vídeo inteiro na RAM) numa cópia pequena (256 px) e mede:
- cortes (diferença entre quadros vizinhos acima do limite, ponto de partida 27 na escala 0-255, como o PySceneDetect) e dissolvências;
- câmera de cada cena pelo fluxo óptico denso (Farneback): parada, aproximar, afastar, panorâmica, inclinar, girar, na mão;
- paleta de cada cena (5 cores), brilho, saturação, ritmo (período e mudança de regime pelos detectores do MCR-META);
- desenhos por segundo (quadros repetidos) e o envelope do som (energia a cada 50 ms, batidas).
Devolve um dicionário; quem chama decide onde gravar.
"""
import json
import math
import os
import subprocess
import wave

import cv2
import numpy as np

try:
    from . import pecas
except ImportError:          # rodando solto
    import pecas

LARG = 256
LIMITE_CORTE = 27.0


def _ffmpeg():
    return os.environ.get('VIDA_FFMPEG', 'ffmpeg')


def _hex(c):
    return '#%02x%02x%02x' % tuple(int(max(0, min(255, v))) for v in c[::-1])


def paleta(img_bgr, k=5):
    px = img_bgr.reshape(-1, 3).astype(np.float32)
    if len(px) > 4000:
        px = px[np.linspace(0, len(px) - 1, 4000).astype(int)]
    k = max(1, min(k, len(px)))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    cv2.setRNGSeed(7)
    _, rot, centros = cv2.kmeans(px, k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    cont = np.bincount(rot.ravel(), minlength=k)
    ordem = np.argsort(-cont)
    return [{'cor': _hex(centros[i]), 'parte': round(float(cont[i] / cont.sum()), 3)} for i in ordem]


def movimento(fluxos):
    """lista de (tx, ty, escala, rot, residuo) por par de quadros -> nome da câmera + números."""
    if not fluxos:
        return {'camera': 'desconhecida'}
    a = np.array(fluxos, dtype=np.float64)
    tx, ty, esc, rot, res = (np.median(a[:, i]) for i in range(5))
    jit = float(np.std(a[:, 0]) + np.std(a[:, 1]))
    nums = {'pan_px': round(float(tx), 3), 'tilt_px': round(float(ty), 3), 'zoom_por_quadro': round(float(esc - 1), 5),
            'giro_graus': round(float(math.degrees(rot)), 4), 'tremor': round(jit, 3), 'movimento_objeto': round(float(res), 3)}
    nomes = []
    if abs(esc - 1) > 0.0015:
        nomes.append('zoom_in' if esc > 1 else 'zoom_out')
    if abs(tx) > 0.35:
        nomes.append('pan')
    if abs(ty) > 0.35:
        nomes.append('tilt')
    if abs(math.degrees(rot)) > 0.08:
        nomes.append('orbita')
    if jit > 1.2 and not nomes:
        nomes.append('na_mao')
    if not nomes:
        nomes.append('fixa')
    nums['camera'] = nomes[0]
    nums['cameras'] = nomes
    return nums


def _fluxo(a, b):
    f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 2, 13, 2, 5, 1.1, 0)
    h, w = a.shape
    ys, xs = np.mgrid[4:h - 4:6, 4:w - 4:6]
    pts = np.stack([xs.ravel(), ys.ravel()], 1).astype(np.float32)
    d = f[ys.ravel(), xs.ravel()]
    M, inl = cv2.estimateAffinePartial2D(pts, pts + d, method=cv2.RANSAC, ransacReprojThreshold=1.5)
    if M is None:
        return None
    esc = math.hypot(M[0, 0], M[1, 0])
    rot = math.atan2(M[1, 0], M[0, 0])
    prev = pts @ M[:, :2].T + M[:, 2]
    res = float(np.median(np.linalg.norm(pts + d - prev, axis=1)))
    return (float(M[0, 2] + (esc - 1) * 0), float(M[1, 2]), esc, rot, res)


def som(caminho, pasta_tmp):
    """envelope de energia a cada 50 ms (mono 8 kHz pelo ffmpeg). Sem som -> None."""
    wav = os.path.join(pasta_tmp, '_som_medir.wav')
    try:
        subprocess.run([_ffmpeg(), '-v', 'error', '-y', '-i', caminho, '-vn', '-ac', '1', '-ar', '8000', '-t', '600', wav],
                       check=True, timeout=180, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        with wave.open(wav, 'rb') as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    except Exception:
        return None
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass
    if len(x) < 800:
        return None
    jan = 400
    n = len(x) // jan
    rms = np.sqrt((x[:n * jan].reshape(n, jan) ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)
    sub = np.maximum(0, np.diff(rms, prepend=rms[0]))
    lim = sub.mean() + 2 * sub.std()
    batidas = [round(i * 0.05, 2) for i in range(1, n - 1) if sub[i] > lim and sub[i] >= sub[i - 1] and sub[i] >= sub[i + 1]]
    per = []
    if pecas.sinais is not None and n > 60:
        try:
            per = pecas.sinais.period_candidates(rms, max_period=40)[:2]
        except Exception:
            per = []
    bpm = None
    if per:
        bpm = round(60 / (per[0]['period'] * 0.05), 1)
    return {'duracao_s': round(n * 0.05, 2), 'db_medio': round(float(db.mean()), 1), 'silencio_parte': round(float((db < -45).mean()), 3),
            'batidas': batidas[:400], 'n_batidas': len(batidas), 'periodo_mcr': per, 'bpm_mcr': bpm,
            'envelope': [round(float(v), 4) for v in rms[::2][:1200]]}


def medir(caminho, pasta_saida=None, max_seg=600, limite=LIMITE_CORTE, miniaturas=True, progresso=None):
    cap = cv2.VideoCapture(caminho)
    if not cap.isOpened():
        raise ValueError('não consegui abrir o vídeo')
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    if not (1 <= fps <= 240):
        fps = 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if W <= 0 or H <= 0:
        raise ValueError('vídeo sem tamanho')
    esc = LARG / max(W, H)
    w, h = max(16, int(W * esc)) // 2 * 2, max(16, int(H * esc)) // 2 * 2
    passo_fluxo = max(1, int(round(fps / 12)))       # fluxo ~12 vezes por segundo basta para a câmera
    dif, luz, sat, matiz, repetidos = [], [], [], [], 0
    fluxos_q = []
    ant = antc = antp = None
    quadros_cena = []                                 # (indice, imagem pequena) só do 1º quadro de cada cena candidata
    meio = max(2, int(round(fps / 2)))
    anel = []                                         # últimos ~0,5 s em 32x32: acha troca escondida (cortina, transformação)
    dif_longa = []
    anel_h, dif_cor = [], []                          # histograma de cor do centro: troca de roupa/objeto com câmera parada
    i = 0
    maxq = int(max_seg * fps)
    while i < maxq:
        ok, q = cap.read()
        if not ok:
            break
        p = cv2.resize(q, (w, h), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(p, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(p, cv2.COLOR_BGR2HSV)
        luz.append(float(g.mean()))
        mini = cv2.resize(g[h // 5:h - h // 5, w // 5:w - w // 5], (32, 32), interpolation=cv2.INTER_AREA).astype(np.int16)
        dif_longa.append(float(np.abs(mini - anel[0]).mean()) if len(anel) >= meio else 0.0)
        anel.append(mini)
        if len(anel) > meio:
            anel.pop(0)
        c = hsv[h // 5:h - h // 5, w // 5:w - w // 5]
        hist = cv2.calcHist([c], [0, 1], None, [12, 4], [0, 180, 0, 256])
        cv2.normalize(hist, hist, 1, 0, cv2.NORM_L1)
        dif_cor.append(float(cv2.compareHist(hist, anel_h[0], cv2.HISTCMP_BHATTACHARYYA)) if len(anel_h) >= meio else 0.0)
        anel_h.append(hist)
        if len(anel_h) > meio:
            anel_h.pop(0)
        sat.append(float(hsv[..., 1].mean()))
        matiz.append(float(np.median(hsv[..., 0])))
        if ant is None:
            dif.append(0.0)
            quadros_cena.append((0, p))
        else:
            # cinza + cor: duas cenas com o mesmo brilho e cores diferentes também são corte (o cinza sozinho não via)
            d = max(float(np.abs(g.astype(np.int16) - ant.astype(np.int16)).mean()),
                    float(np.abs(p.astype(np.int16) - antp.astype(np.int16)).mean()) * 0.9)
            dif.append(d)
            if d < 0.15:
                repetidos += 1
            if d > limite:
                quadros_cena.append((i, p))
        if i % passo_fluxo == 0:
            if antc is not None:
                fluxos_q.append((i, _fluxo(antc, g)))
            antc = g
        ant, antp = g, p
        i += 1
        if progresso and i % 60 == 0:
            progresso(i / max(1, min(total or maxq, maxq)))
    cap.release()
    n = len(dif)
    if n < 2:
        raise ValueError('vídeo vazio ou curto demais')
    d = np.array(dif)
    # cortes: pico acima do limite e acima do vizinho; dissolver: subida longa e moderada
    # limite robusto: mediana + 8 x desvio absoluto mediano. Com o desvio padrão, os próprios cortes fortes subiam o limite
    # e escondiam os cortes mais fracos (estresse 16/11: 2 de 5 cortes achados).
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med)))
    lim = max(limite, med + 8 * mad) if n > 20 else limite
    def isolado(k):
        # corte de verdade é um pico sozinho; câmera girando rápido dá vários quadros seguidos de diferença alta
        viz = [d[j] for j in range(max(1, k - 3), min(n, k + 4)) if j != k]
        return not viz or d[k] >= 2.2 * (sorted(viz)[len(viz) // 2] + 1.0)
    cortes = [k for k in range(1, n) if d[k] > lim and d[k] >= d[k - 1] and (k + 1 >= n or d[k] >= d[k + 1]) and isolado(k)]
    filtrados = []
    for k in cortes:
        if not filtrados or k - filtrados[-1] >= max(3, int(fps * 0.25)):
            filtrados.append(k)
    cortes = filtrados
    suav = np.convolve(d, np.ones(7) / 7, mode='same')
    dissolv = []
    k = 1
    while k < n:
        if 4 < suav[k] < lim and all(abs(k - c) > 6 for c in cortes):
            j = k
            while j < n and suav[j] > 4 and suav[j] < lim:
                j += 1
            if j - k >= max(6, int(fps * 0.3)):
                dissolv.append({'inicio_s': round(k / fps, 2), 'fim_s': round(j / fps, 2)})
            k = j + 1
        else:
            k += 1
    # trocas escondidas: a imagem muda muito em meio segundo sem um corte (lâmina passando, transformação, troca de roupa)
    dl1, dl2 = np.array(dif_longa), np.array(dif_cor)
    dl = dl1 / max(1e-6, float(np.percentile(dl1, 95))) + dl2 / max(1e-6, float(np.percentile(dl2, 95)))
    jan = max(3, meio // 2)
    dl = np.convolve(dl, np.ones(jan) / jan, mode='same')
    trocas = []
    if n > 3 * meio:
        lim_t = max(0.9, float(np.median(dl) + 1.2 * np.std(dl)))
        cands = [k for k in range(meio, n - 1) if dl[k] > lim_t and dl[k] >= dl[k - 1] and dl[k] >= dl[k + 1]
                 and all(abs(k - c) > meio for c in cortes)]
        for k in sorted(cands, key=lambda k: -dl[k]):            # o pico mais forte primeiro; vizinhos a menos de 1 s caem
            if all(abs(k - t) > 2 * meio for t in trocas):
                trocas.append(k)
        trocas.sort()
    limites = [0] + cortes + [n]
    cenas = []
    imgs = dict(quadros_cena)
    for a, b in zip(limites[:-1], limites[1:]):
        if b - a < 1:
            continue
        fl = [fx for (qi, fx) in fluxos_q if a < qi < b and fx is not None]
        mov = movimento(fl)
        img = imgs.get(a)
        cena = {'inicio_s': round(a / fps, 2), 'fim_s': round(b / fps, 2), 'duracao_s': round((b - a) / fps, 2),
                'luz': round(float(np.mean(luz[a:b])), 1), 'saturacao': round(float(np.mean(sat[a:b])), 1),
                'matiz': round(float(np.median(matiz[a:b])), 1), 'corte_forca': round(float(d[a]), 1) if a else 0.0, **mov}
        if img is not None:
            cena['paleta'] = paleta(img)
            if miniaturas and pasta_saida:
                nome = f'cena_{len(cenas) + 1:02d}.jpg'
                cv2.imwrite(os.path.join(pasta_saida, nome), img, [cv2.IMWRITE_JPEG_QUALITY, 82])
                cena['miniatura'] = nome
        cenas.append(cena)
    duracoes = [c['duracao_s'] for c in cenas]
    ritmo = {'cortes': len(cortes), 'cena_media_s': round(float(np.mean(duracoes)), 2) if duracoes else 0,
             'cena_min_s': min(duracoes) if duracoes else 0, 'cena_max_s': max(duracoes) if duracoes else 0}
    if pecas.sinais is not None:
        try:
            l = np.array(luz)
            ritmo['periodo_luz_mcr'] = pecas.sinais.period_candidates(l, max_period=min(64, max(8, n // 8)))[:2]
            ritmo['mudanca_regime_mcr'] = pecas.sinais.changepoint_candidate(l)
            ritmo['tendencia_luz_mcr'] = pecas.sinais.trend_candidate(l)
        except Exception as ex:
            ritmo['mcr_erro'] = repr(ex)[:120]
    s = som(caminho, pasta_saida or os.path.dirname(os.path.abspath(caminho)))
    medidas = {
        'arquivo': os.path.basename(caminho), 'largura': W, 'altura': H, 'fps': round(fps, 3), 'quadros': n,
        'duracao_s': round(n / fps, 2), 'proporcao': _prop(W, H), 'limite_corte': round(lim, 1),
        'desenhos_por_segundo': round(fps * (1 - repetidos / max(1, n - 1)), 2), 'cenas': cenas, 'dissolver': dissolv[:40],
        'trocas_escondidas_s': [round(k / fps, 2) for k in trocas[:60]],
        'ritmo': ritmo, 'som': s, 'luz_serie': [round(v, 1) for v in luz[::max(1, n // 400)]],
        'dif_serie': [round(v, 1) for v in dif[::max(1, n // 400)]],
    }
    if pasta_saida:
        with open(os.path.join(pasta_saida, 'medidas.json'), 'w', encoding='utf-8') as f:
            json.dump(medidas, f, ensure_ascii=False, indent=1)
    return medidas


def _prop(w, h):
    r = w / h
    for nome, v in (('9:16', 9 / 16), ('16:9', 16 / 9), ('1:1', 1), ('4:3', 4 / 3), ('3:4', 3 / 4), ('21:9', 21 / 9)):
        if abs(r - v) < 0.04:
            return nome
    return f'{w}:{h}'
